"""
replication_sync.py - SV2 (Pham Minh Tuan) - Nhom 02 / Chu de 03
API-based Atomic Replication Sync Worker:
1. Ghi sync_history = RUNNING
2. Fetch ca 2 REST API nguon (:5001, :5002) vao RAM (timeout 3s)
3. Neu bat ky nguon nao loi -> KHONG cham bang ban sao, ghi FAILED (giu snapshot cu)
4. Chi khi ca 2 nguon 200 OK -> 1 transaction upsert ca 2 bang -> COMMIT -> ghi SUCCESS
"""
import argparse
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # .../03_SourceCode
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

load_dotenv(BASE_DIR / ".env")

from services.db_config import get_connection

ACADEMIC_URL = f"http://127.0.0.1:{os.getenv('ACADEMIC_PORT', '5001')}"
FINANCE_URL = f"http://127.0.0.1:{os.getenv('FINANCE_PORT', '5002')}"
SYNC_INTERVAL_SECONDS = int(os.getenv("SYNC_INTERVAL_SECONDS", "60"))
TIMEOUT_SECONDS = 3
TS_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"

LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

logger = logging.getLogger("replication-sync-worker")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _fmt = logging.Formatter("%(message)s")
    for _handler in (
        logging.StreamHandler(),
        logging.FileHandler(LOG_DIR / "replication_sync.log", encoding="utf-8"),
    ):
        _handler.setFormatter(_fmt)
        logger.addHandler(_handler)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime(TS_FORMAT)


def format_dt_iso(dt) -> str | None:
    if dt is None:
        return None
    return dt.strftime(TS_FORMAT)


def parse_iso_utc(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1]
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.strftime("%Y-%m-%d %H:%M:%S.%f")
        except ValueError:
            continue
    raise ValueError(f"Timestamp khong dung dinh dang ISO-8601 UTC: {value}")


def fetch_source_list(service_name: str, url: str, required_fields: tuple[str, ...]) -> list[dict]:
    """Goi REST API nguon voi timeout 3s va kiem tra cau truc payload JSON."""
    try:
        resp = requests.get(url, timeout=TIMEOUT_SECONDS)
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
        raise RuntimeError(f"{service_name} khong phan hoi ({type(exc).__name__})") from exc
    except requests.exceptions.RequestException as exc:
        raise RuntimeError(f"{service_name} loi ket noi ({exc})") from exc

    if resp.status_code != 200:
        raise RuntimeError(f"{service_name} tra ve HTTP {resp.status_code}")

    try:
        payload = resp.json()
    except ValueError as exc:
        raise RuntimeError(f"{service_name} tra ve JSON khong hop le") from exc

    rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise RuntimeError(f"{service_name} thieu truong 'data' dang danh sach")

    for idx, item in enumerate(rows):
        if not isinstance(item, dict) or not all(k in item for k in required_fields):
            raise RuntimeError(f"{service_name} ban ghi #{idx} thieu truong bat buoc")

    return rows


def _prepare_academic_tuples(rows: list[dict], replicated_at) -> list[tuple]:
    return [
        (
            r["student_id"],
            r["full_name"],
            r["class_code"],
            r["major"],
            r["academic_status"],
            float(r["gpa"]),
            parse_iso_utc(r.get("updated_at_utc")),
            replicated_at,
        )
        for r in rows
    ]


def _prepare_finance_tuples(rows: list[dict], replicated_at) -> list[tuple]:
    return [
        (
            r["student_id"],
            r["semester"],
            float(r["tuition_fee"]),
            float(r["paid_amount"]),
            r["payment_status"],
            parse_iso_utc(r.get("updated_at_utc")),
            replicated_at,
        )
        for r in rows
    ]


def _mark_sync_failed(conn, sync_id: int, error_message: str):
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE sync_history
            SET finished_at = UTC_TIMESTAMP(6),
                status = 'FAILED',
                error_message = %s
            WHERE sync_id = %s
            """,
            (error_message[:2000], sync_id),
        )
    conn.commit()


def _fetch_sync_timestamps(conn, sync_id: int) -> tuple[str | None, str | None]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT started_at, finished_at FROM sync_history WHERE sync_id = %s",
            (sync_id,),
        )
        row = cur.fetchone()
    if not row:
        return None, None
    return format_dt_iso(row["started_at"]), format_dt_iso(row["finished_at"])


def run_sync(mode: str = "AUTO_SCHEDULED") -> dict:
    """Thuc thi 1 phien dong bo nguyen tu (Fetch-All-First -> Atomic Upsert)."""
    if mode not in ("AUTO_SCHEDULED", "MANUAL_TRIGGER"):
        raise ValueError(f"sync_mode khong hop le: {mode}")

    t_perf_start = time.perf_counter()
    conn = get_connection("reporting")
    lock_acquired = False
    sync_id = None

    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK('reporting_db_sync_lock', 5) AS got_lock")
            lock_acquired = bool(cur.fetchone()["got_lock"])
            if not lock_acquired:
                raise RuntimeError("Dang co phien dong bo khac chay dong thoi")

            # Buoc 1: Ghi RUNNING ngay khi bat dau phien sync
            cur.execute(
                """
                INSERT INTO sync_history (sync_mode, started_at, status)
                VALUES (%s, UTC_TIMESTAMP(6), 'RUNNING')
                """,
                (mode,),
            )
            sync_id = cur.lastrowid
        conn.commit()

        # Buoc 2: Fetch-All-First qua REST API nguon vao RAM
        try:
            academic_rows = fetch_source_list(
                "academic-service",
                f"{ACADEMIC_URL}/api/academic/students",
                ("student_id", "full_name", "class_code", "major", "academic_status", "gpa"),
            )
            finance_rows = fetch_source_list(
                "finance-service",
                f"{FINANCE_URL}/api/finance/tuition",
                ("student_id", "semester", "tuition_fee", "paid_amount", "payment_status"),
            )
        except Exception as fetch_err:
            # Buoc 3: Loi nguon -> KHONG cham bang ban sao, ghi FAILED
            err_msg = str(fetch_err)
            _mark_sync_failed(conn, sync_id, err_msg)
            started_iso, finished_iso = _fetch_sync_timestamps(conn, sync_id)
            duration_ms = round((time.perf_counter() - t_perf_start) * 1000, 2)
            logger.error(
                f"{finished_iso or utc_now_iso()} | replication-sync-worker | {mode} | "
                f"FAILED | sync_id={sync_id} | {duration_ms}ms | {err_msg}"
            )
            return {
                "sync_id": sync_id,
                "sync_mode": mode,
                "status": "FAILED",
                "started_at_utc": started_iso,
                "finished_at_utc": finished_iso,
                "rows_academic": 0,
                "rows_finance": 0,
                "error_message": err_msg,
                "duration_ms": duration_ms,
            }

        # Buoc 4: Ca 2 nguon thanh cong -> 1 transaction upsert ca 2 bang ban sao
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT UTC_TIMESTAMP(6) AS ts")
                replicated_at = cur.fetchone()["ts"]

                acad_tuples = _prepare_academic_tuples(academic_rows, replicated_at)
                fin_tuples = _prepare_finance_tuples(finance_rows, replicated_at)

                if acad_tuples:
                    cur.executemany(
                        """
                        INSERT INTO rep_academic_students
                            (student_id, full_name, class_code, major, academic_status, gpa, source_updated_at, replicated_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            full_name = VALUES(full_name),
                            class_code = VALUES(class_code),
                            major = VALUES(major),
                            academic_status = VALUES(academic_status),
                            gpa = VALUES(gpa),
                            source_updated_at = VALUES(source_updated_at),
                            replicated_at = VALUES(replicated_at)
                        """,
                        acad_tuples,
                    )

                if fin_tuples:
                    cur.executemany(
                        """
                        INSERT INTO rep_finance_tuition
                            (student_id, semester, tuition_fee, paid_amount, payment_status, source_updated_at, replicated_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            tuition_fee = VALUES(tuition_fee),
                            paid_amount = VALUES(paid_amount),
                            payment_status = VALUES(payment_status),
                            source_updated_at = VALUES(source_updated_at),
                            replicated_at = VALUES(replicated_at)
                        """,
                        fin_tuples,
                    )
            conn.commit()

            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE sync_history
                    SET finished_at = UTC_TIMESTAMP(6),
                        rows_academic = %s,
                        rows_finance = %s,
                        status = 'SUCCESS',
                        error_message = NULL
                    WHERE sync_id = %s
                    """,
                    (len(acad_tuples), len(fin_tuples), sync_id),
                )
            conn.commit()

            started_iso, finished_iso = _fetch_sync_timestamps(conn, sync_id)
            duration_ms = round((time.perf_counter() - t_perf_start) * 1000, 2)
            logger.info(
                f"{finished_iso or utc_now_iso()} | replication-sync-worker | {mode} | "
                f"SUCCESS | sync_id={sync_id} | acad={len(acad_tuples)} fin={len(fin_tuples)} | "
                f"started={started_iso} finished={finished_iso} | {duration_ms}ms"
            )
            return {
                "sync_id": sync_id,
                "sync_mode": mode,
                "status": "SUCCESS",
                "started_at_utc": started_iso,
                "finished_at_utc": finished_iso,
                "rows_academic": len(acad_tuples),
                "rows_finance": len(fin_tuples),
                "error_message": None,
                "duration_ms": duration_ms,
            }
        except Exception as db_err:
            conn.rollback()
            err_msg = f"Loi DB khi upsert reporting_db: {db_err}"
            _mark_sync_failed(conn, sync_id, err_msg)
            started_iso, finished_iso = _fetch_sync_timestamps(conn, sync_id)
            duration_ms = round((time.perf_counter() - t_perf_start) * 1000, 2)
            logger.error(
                f"{finished_iso or utc_now_iso()} | replication-sync-worker | {mode} | "
                f"FAILED | sync_id={sync_id} | {duration_ms}ms | {err_msg}"
            )
            return {
                "sync_id": sync_id,
                "sync_mode": mode,
                "status": "FAILED",
                "started_at_utc": started_iso,
                "finished_at_utc": finished_iso,
                "rows_academic": 0,
                "rows_finance": 0,
                "error_message": err_msg,
                "duration_ms": duration_ms,
            }
    finally:
        if lock_acquired:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK('reporting_db_sync_lock')")
                conn.commit()
            except Exception:
                pass
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Data Replication Sync Worker (API-based Atomic Sync)")
    parser.add_argument("--interval", type=int, default=SYNC_INTERVAL_SECONDS, help="Chu ky dong bo (giay)")
    parser.add_argument("--once", action="store_true", help="Chay dung 1 luot roi thoat")
    args = parser.parse_args()

    logger.info(
        f"{utc_now_iso()} | replication-sync-worker | START | interval={args.interval}s | once={args.once}"
    )

    if args.once:
        result = run_sync(mode="AUTO_SCHEDULED")
        sys.exit(0 if result["status"] == "SUCCESS" else 1)

    try:
        while True:
            cycle_start = time.monotonic()
            run_sync(mode="AUTO_SCHEDULED")
            elapsed = time.monotonic() - cycle_start
            sleep_for = max(1.0, args.interval - elapsed)
            time.sleep(sleep_for)
    except KeyboardInterrupt:
        logger.info(f"{utc_now_iso()} | replication-sync-worker | STOP | Dung theo Ctrl+C")


if __name__ == "__main__":
    main()
