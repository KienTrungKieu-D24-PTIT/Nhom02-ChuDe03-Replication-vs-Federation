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

os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    handlers=[logging.FileHandler("logs/academic_service.log", encoding="utf-8"), logging.StreamHandler()],
    level=logging.INFO,
    format="%(message)s",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def format_dt(dt) -> str | None:
    if dt is None:
        return None
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def write_log(endpoint: str, status: int, start_t: float):
    duration_ms = round((time.perf_counter() - start_t) * 1000, 2)
    logging.info(f"{utc_now_iso()} | academic-service | {endpoint} | {status} | {duration_ms}ms")


@app.get("/api/academic/health")
def health():
    start_t = time.perf_counter()
    payload = {"status": "ok", "service": "academic-service", "time_utc": utc_now_iso()}
    write_log("/api/academic/health", 200, start_t)
    return jsonify(payload), 200


@app.get("/api/academic/students")
def list_students():
    start_t = time.perf_counter()
    updated_after = request.args.get("updated_after")
    conn = get_connection("academic")
    try:
        with conn.cursor() as cur:
            if updated_after:
                cur.execute(
                    """
                    SELECT student_id, full_name, class_code, major, academic_status, gpa, updated_at
                    FROM students
                    WHERE updated_at >= %s
                    ORDER BY student_id
                    """,
                    (updated_after.replace("T", " ").replace("Z", ""),),
                )
            else:
                cur.execute(
                    """
                    SELECT student_id, full_name, class_code, major, academic_status, gpa, updated_at
                    FROM students
                    ORDER BY student_id
                    """
                )
            rows = cur.fetchall()

        data = [
            {
                "student_id": r["student_id"],
                "full_name": r["full_name"],
                "class_code": r["class_code"],
                "major": r["major"],
                "academic_status": r["academic_status"],
                "gpa": float(r["gpa"]),
                "updated_at_utc": format_dt(r["updated_at"]),
            }
            for r in rows
        ]
        write_log("/api/academic/students", 200, start_t)
        return jsonify({"service": "academic-service", "count": len(data), "data": data}), 200
    finally:
        conn.close()


@app.get("/api/academic/students/<student_id>")
def get_student(student_id: str):
    start_t = time.perf_counter()
    if not STUDENT_ID_RE.match(student_id):
        write_log(f"/api/academic/students/{student_id}", 400, start_t)
        return jsonify({
            "error_code": "INVALID_INPUT",
            "message": "student_id phải khớp định dạng SVxxxx (ví dụ: SV0001)",
        }), 400

    conn = get_connection("academic")
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT student_id, full_name, class_code, major, academic_status, gpa, updated_at
                FROM students
                WHERE student_id = %s
                """,
                (student_id,),
            )
            row = cur.fetchone()

        if not row:
            write_log(f"/api/academic/students/{student_id}", 404, start_t)
            return jsonify({
                "error_code": "NOT_FOUND",
                "message": f"Không tìm thấy hồ sơ sinh viên {student_id}",
            }), 404

        payload = {
            "student_id": row["student_id"],
            "full_name": row["full_name"],
            "class_code": row["class_code"],
            "major": row["major"],
            "academic_status": row["academic_status"],
            "gpa": float(row["gpa"]),
            "updated_at_utc": format_dt(row["updated_at"]),
        }
        write_log(f"/api/academic/students/{student_id}", 200, start_t)
        return jsonify(payload), 200
    finally:
        conn.close()


if __name__ == "__main__":
    port = int(os.getenv("ACADEMIC_PORT", "5001"))
    app.run(host="127.0.0.1", port=port, debug=False)

