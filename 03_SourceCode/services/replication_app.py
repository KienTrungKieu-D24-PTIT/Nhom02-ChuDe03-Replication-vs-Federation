"""
replication_app.py - SV2 (Pham Minh Tuan) - Nhom 02 / Chu de 03
Data Replication Query & Control Service (port 5004).

Moi truy van doc bao cao CHi doc cuc bo tu reporting_db,
KHONG goi truc tiep sang academic-service (:5001) hay finance-service (:5002).
"""
import logging
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, request

BASE_DIR = Path(__file__).resolve().parent.parent  # .../03_SourceCode
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

load_dotenv(BASE_DIR / ".env")

from services.db_config import get_connection
from services.replication_sync import run_sync

REPLICATION_PORT = int(os.getenv("REPLICATION_PORT", "5004"))
SYNC_INTERVAL_SECONDS = int(os.getenv("SYNC_INTERVAL_SECONDS", "60"))

STUDENT_ID_RE = re.compile(r"^SV\d{4}$")
SEMESTER_RE = re.compile(r"^\d{4}-[123]$")
TS_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"

LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

logger = logging.getLogger("replication-service")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _fmt = logging.Formatter("%(message)s")
    for _handler in (
        logging.StreamHandler(),
        logging.FileHandler(LOG_DIR / "replication_service.log", encoding="utf-8"),
    ):
        _handler.setFormatter(_fmt)
        logger.addHandler(_handler)

app = Flask(__name__)
app.json.ensure_ascii = False
app.json.sort_keys = False


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime(TS_FORMAT)


def format_dt(dt) -> str | None:
    if dt is None:
        return None
    return dt.strftime(TS_FORMAT)


def write_log(endpoint: str, status: int, start_t: float) -> float:
    duration_ms = round((time.perf_counter() - start_t) * 1000, 2)
    logger.info(f"{utc_now_iso()} | replication-service | {endpoint} | {status} | {duration_ms}ms")
    return duration_ms


def error_response(status: int, error_code: str, message: str, endpoint: str, start_t: float):
    write_log(endpoint, status, start_t)
    return jsonify({"error_code": error_code, "message": message}), status


@app.get("/api/replication/health")
def health():
    start_t = time.perf_counter()
    payload = {
        "service": "replication-service",
        "status": "ok",
        "time_utc": utc_now_iso(),
    }
    write_log("/api/replication/health", 200, start_t)
    return jsonify(payload), 200


@app.get("/api/replication/student-report/<student_id>")
def student_report(student_id: str):
    start_t = time.perf_counter()
    endpoint = f"/api/replication/student-report/{student_id}"
    semester = request.args.get("semester", "")

    if not STUDENT_ID_RE.match(student_id) or not SEMESTER_RE.match(semester):
        return error_response(
            400,
            "INVALID_INPUT",
            "student_id phải khớp SVxxxx và semester phải khớp YYYY-N (ví dụ: 2026-1)",
            endpoint,
            start_t,
        )

    conn = get_connection("reporting")
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    a.student_id,
                    a.full_name,
                    a.class_code,
                    a.major,
                    a.academic_status,
                    a.gpa,
                    f.semester,
                    f.tuition_fee,
                    f.paid_amount,
                    f.payment_status,
                    f.source_updated_at AS finance_updated_at,
                    f.replicated_at AS row_replicated_at
                FROM rep_academic_students a
                JOIN rep_finance_tuition f
                    ON a.student_id = f.student_id
                WHERE a.student_id = %s AND f.semester = %s
                """,
                (student_id, semester),
            )
            row = cur.fetchone()

            if not row:
                return error_response(
                    404,
                    "NOT_FOUND",
                    f"Không tìm thấy dữ liệu bản sao cho {student_id} tại học kỳ {semester}",
                    endpoint,
                    start_t,
                )

            cur.execute(
                """
                SELECT
                    UTC_TIMESTAMP(6) AS queried_at,
                    (
                        SELECT finished_at
                        FROM sync_history
                        WHERE status = 'SUCCESS' AND finished_at IS NOT NULL
                        ORDER BY sync_id DESC
                        LIMIT 1
                    ) AS last_synced_at
                """
            )
            meta = cur.fetchone()

        queried_at = meta["queried_at"]
        last_synced_at = meta["last_synced_at"] or row["row_replicated_at"]
        if last_synced_at is not None:
            data_age_seconds = round(max(0.0, (queried_at - last_synced_at).total_seconds()), 2)
        else:
            data_age_seconds = None

        is_stale_warning = bool(
            data_age_seconds is not None and data_age_seconds > SYNC_INTERVAL_SECONDS
        )
        duration_ms = write_log(endpoint, 200, start_t)

        payload = {
            "integration_mode": "DATA_REPLICATION",
            "note": "Served locally from reporting_db replica without querying source services",
            "queried_at_utc": format_dt(queried_at),
            "last_synced_at_utc": format_dt(last_synced_at),
            "data_age_seconds": data_age_seconds,
            "is_stale_warning": is_stale_warning,
            "duration_ms": duration_ms,
            "data": {
                "student_id": row["student_id"],
                "full_name": row["full_name"],
                "class_code": row["class_code"],
                "major": row["major"],
                "academic_status": row["academic_status"],
                "gpa": float(row["gpa"]),
                "semester": row["semester"],
                "tuition_fee": float(row["tuition_fee"]),
                "paid_amount": float(row["paid_amount"]),
                "payment_status": row["payment_status"],
                "finance_updated_at_utc": format_dt(row["finance_updated_at"]),
            },
        }
        return jsonify(payload), 200
    finally:
        conn.close()


@app.post("/api/replication/sync/trigger")
def trigger_sync():
    start_t = time.perf_counter()
    endpoint = "/api/replication/sync/trigger"
    result = run_sync(mode="MANUAL_TRIGGER")

    if result["status"] == "SUCCESS":
        write_log(endpoint, 200, start_t)
        return jsonify({"integration_mode": "DATA_REPLICATION", **result}), 200

    write_log(endpoint, 503, start_t)
    return (
        jsonify(
            {
                "integration_mode": "DATA_REPLICATION",
                "error_code": "SYNC_FAILED",
                "message": result.get("error_message") or "Đồng bộ thất bại do nguồn không khả dụng.",
                **result,
            }
        ),
        503,
    )


@app.get("/api/replication/sync/status")
def sync_status():
    start_t = time.perf_counter()
    endpoint = "/api/replication/sync/status"
    raw_limit = request.args.get("limit", "10")
    try:
        limit = max(1, min(100, int(raw_limit)))
    except ValueError:
        return error_response(
            400,
            "INVALID_INPUT",
            "Tham số limit phải là số nguyên từ 1 đến 100",
            endpoint,
            start_t,
        )

    conn = get_connection("reporting")
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    sync_id, sync_mode, started_at, finished_at,
                    rows_academic, rows_finance, status, error_message
                FROM sync_history
                ORDER BY sync_id DESC
                LIMIT %s
                """,
                (limit,),
            )
            rows = cur.fetchall()

        data = [
            {
                "sync_id": r["sync_id"],
                "sync_mode": r["sync_mode"],
                "started_at_utc": format_dt(r["started_at"]),
                "finished_at_utc": format_dt(r["finished_at"]),
                "rows_academic": r["rows_academic"],
                "rows_finance": r["rows_finance"],
                "status": r["status"],
                "error_message": r["error_message"],
            }
            for r in rows
        ]
        write_log(endpoint, 200, start_t)
        return jsonify({"service": "replication-service", "count": len(data), "data": data}), 200
    finally:
        conn.close()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=REPLICATION_PORT, debug=False)
