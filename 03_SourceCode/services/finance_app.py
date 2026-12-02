import logging
import os
import re
import time
from datetime import datetime, timezone
from flask import Flask, jsonify, request
from dotenv import load_dotenv
from db_config import get_connection

load_dotenv()

app = Flask(__name__)
app.json.ensure_ascii = False
STUDENT_ID_RE = re.compile(r"^SV\d{4}$")
SEMESTER_RE = re.compile(r"^\d{4}-[123]$")

os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    handlers=[logging.FileHandler("logs/finance_service.log", encoding="utf-8"), logging.StreamHandler()],
    level=logging.INFO,
    format="%(message)s",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def format_dt(dt) -> str | None:
    if dt is None:
        return None
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def compute_status(tuition_fee: float, paid_amount: float) -> str:
    if paid_amount <= 0:
        return "UNPAID"
    if paid_amount < tuition_fee:
        return "PARTIAL"
    return "PAID"


def write_log(endpoint: str, status: int, start_t: float):
    duration_ms = round((time.perf_counter() - start_t) * 1000, 2)
    logging.info(f"{utc_now_iso()} | finance-service | {endpoint} | {status} | {duration_ms}ms")


@app.get("/api/finance/health")
def health():
    start_t = time.perf_counter()
    payload = {"status": "ok", "service": "finance-service", "time_utc": utc_now_iso()}
    write_log("/api/finance/health", 200, start_t)
    return jsonify(payload), 200


@app.get("/api/finance/tuition")
def list_tuition():
    start_t = time.perf_counter()
    semester = request.args.get("semester")
    updated_after = request.args.get("updated_after")

    if semester and not SEMESTER_RE.match(semester):
        write_log("/api/finance/tuition", 400, start_t)
        return jsonify({
            "error_code": "INVALID_INPUT",
            "message": "semester phải khớp định dạng YYYY-N (ví dụ: 2026-1)",
        }), 400

    clauses = []
    params = []
    if semester:
        clauses.append("semester = %s")
        params.append(semester)
    if updated_after:
        clauses.append("updated_at >= %s")
        params.append(updated_after.replace("T", " ").replace("Z", ""))

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    conn = get_connection("finance")
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT student_id, semester, tuition_fee, paid_amount, payment_status, updated_at
                FROM tuition_records
                {where_sql}
                ORDER BY student_id, semester
                """,
                tuple(params),
            )
            rows = cur.fetchall()

        data = [
            {
                "student_id": r["student_id"],
                "semester": r["semester"],
                "tuition_fee": float(r["tuition_fee"]),
                "paid_amount": float(r["paid_amount"]),
                "payment_status": r["payment_status"],
                "updated_at_utc": format_dt(r["updated_at"]),
            }
            for r in rows
        ]
        write_log("/api/finance/tuition", 200, start_t)
        return jsonify({"service": "finance-service", "count": len(data), "data": data}), 200
    finally:
        conn.close()


@app.get("/api/finance/tuition/<student_id>")
def get_tuition(student_id: str):
    start_t = time.perf_counter()
    semester = request.args.get("semester", "")

    if not STUDENT_ID_RE.match(student_id) or not SEMESTER_RE.match(semester):
        write_log(f"/api/finance/tuition/{student_id}", 400, start_t)
        return jsonify({
            "error_code": "INVALID_INPUT",
            "message": "student_id phải khớp SVxxxx và bắt buộc có ?semester=YYYY-N (ví dụ: 2026-1)",
        }), 400

    conn = get_connection("finance")
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT student_id, semester, tuition_fee, paid_amount, payment_status, updated_at
                FROM tuition_records
                WHERE student_id = %s AND semester = %s
                """,
                (student_id, semester),
            )
            row = cur.fetchone()

        if not row:
            write_log(f"/api/finance/tuition/{student_id}", 404, start_t)
            return jsonify({
                "error_code": "NOT_FOUND",
                "message": f"Không tìm thấy dữ liệu học phí cho {student_id} tại học kỳ {semester}",
            }), 404

        payload = {
            "student_id": row["student_id"],
            "semester": row["semester"],
            "tuition_fee": float(row["tuition_fee"]),
            "paid_amount": float(row["paid_amount"]),
            "payment_status": row["payment_status"],
            "updated_at_utc": format_dt(row["updated_at"]),
        }
        write_log(f"/api/finance/tuition/{student_id}", 200, start_t)
        return jsonify(payload), 200
    finally:
        conn.close()


@app.put("/api/finance/tuition/<student_id>")
def update_tuition(student_id: str):
    start_t = time.perf_counter()
    body = request.get_json(silent=True) or {}
    semester = str(body.get("semester", ""))
    raw_fee = body.get("tuition_fee")
    note = str(body.get("note", "Cap nhat hoc phi thuc nghiem KT2"))[:255]

    try:
        new_fee = float(raw_fee)
    except (TypeError, ValueError):
        new_fee = -1.0

    if not STUDENT_ID_RE.match(student_id) or not SEMESTER_RE.match(semester) or new_fee <= 0:
        write_log(f"PUT /api/finance/tuition/{student_id}", 400, start_t)
        return jsonify({
            "error_code": "INVALID_INPUT",
            "message": "Yêu cầu student_id (SVxxxx), semester (YYYY-N) và tuition_fee > 0",
        }), 400

    conn = get_connection("finance")
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT tuition_fee, paid_amount, payment_status
                FROM tuition_records
                WHERE student_id = %s AND semester = %s
                FOR UPDATE
                """,
                (student_id, semester),
            )
            current = cur.fetchone()

            if not current:
                conn.rollback()
                write_log(f"PUT /api/finance/tuition/{student_id}", 404, start_t)
                return jsonify({
                    "error_code": "NOT_FOUND",
                    "message": f"Không tìm thấy bản ghi học phí cho {student_id} tại học kỳ {semester}",
                }), 404

            old_fee = float(current["tuition_fee"])
            paid_amount = float(current["paid_amount"])
            old_status = current["payment_status"]
            new_status = compute_status(new_fee, paid_amount)

            cur.execute("SELECT UTC_TIMESTAMP(6) AS ts")
            t_update = cur.fetchone()["ts"]

            cur.execute(
                """
                UPDATE tuition_records
                SET tuition_fee = %s, payment_status = %s, updated_at = %s
                WHERE student_id = %s AND semester = %s
                """,
                (new_fee, new_status, t_update, student_id, semester),
            )

            cur.execute(
                """
                INSERT INTO finance_audit_log
                    (student_id, semester, old_fee, new_fee, old_status, new_status, changed_at, note)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (student_id, semester, old_fee, new_fee, old_status, new_status, t_update, note),
            )

        conn.commit()
        write_log(f"PUT /api/finance/tuition/{student_id}", 200, start_t)
        return jsonify({
            "student_id": student_id,
            "semester": semester,
            "old_fee": old_fee,
            "tuition_fee": new_fee,
            "paid_amount": paid_amount,
            "old_status": old_status,
            "payment_status": new_status,
            "t_update_utc": format_dt(t_update),
        }), 200
    except Exception as exc:
        conn.rollback()
        write_log(f"PUT /api/finance/tuition/{student_id}", 500, start_t)
        return jsonify({"error_code": "INTERNAL_ERROR", "message": str(exc)}), 500
    finally:
        conn.close()


if __name__ == "__main__":
    port = int(os.getenv("FINANCE_PORT", "5002"))
    app.run(host="127.0.0.1", port=port, debug=False)

