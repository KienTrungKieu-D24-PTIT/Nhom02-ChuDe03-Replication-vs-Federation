"""
federation_app.py - SV3 (Dao Tuan Duy) - Nhom 02 / Chu de 03
Service-level federated query illustration (port 5003).

Moi request: goi TRUC TIEP academic-service (:5001) va finance-service (:5002),
ghep du lieu trong bo nho, KHONG luu du lieu o dau ca.
"""
import logging
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv
from flask import Flask, jsonify, request

BASE_DIR = Path(__file__).resolve().parent.parent  # .../03_SourceCode
load_dotenv(BASE_DIR / ".env")

FEDERATION_PORT = int(os.getenv("FEDERATION_PORT", "5003"))
ACADEMIC_URL = f"http://127.0.0.1:{os.getenv('ACADEMIC_PORT', '5001')}"
FINANCE_URL = f"http://127.0.0.1:{os.getenv('FINANCE_PORT', '5002')}"
TIMEOUT_SECONDS = 3

STUDENT_ID_RE = re.compile(r"^SV\d{4}$")
SEMESTER_RE = re.compile(r"^\d{4}-[123]$")
TS_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"
INTEGRATION_MODE = "FEDERATION_SIMULATED"
NOTE = (
    "Service-level federated query illustration "
    "(not a full Data Federation platform)"
)

# ---------- Logging: ra ca console va logs/federation_service.log ----------
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
logger = logging.getLogger("federation-service")
logger.setLevel(logging.INFO)
_fmt = logging.Formatter("%(asctime)sZ [%(levelname)s] %(message)s")
_fmt.converter = time.gmtime  # log theo gio UTC
for _h in (
    logging.StreamHandler(),
    logging.FileHandler(LOG_DIR / "federation_service.log", encoding="utf-8"),
):
    _h.setFormatter(_fmt)
    logger.addHandler(_h)

app = Flask(__name__)
app.json.ensure_ascii = False  # giu nguyen tieng Viet trong message
app.json.sort_keys = False

session = requests.Session()  # keep-alive, tranh tao ket noi moi moi request


def utc_now_str() -> str:
    return datetime.now(timezone.utc).strftime(TS_FORMAT)


def error_response(status, error_code, message, **extra):
    body = {"error_code": error_code, "message": message}
    body.update(extra)
    return jsonify(body), status


def source_unavailable(name, base_url, reason):
    logger.warning("SOURCE_UNAVAILABLE %s (%s): %s", name, base_url, reason)
    body = {
        "integration_mode": INTEGRATION_MODE,
        "error_code": "SOURCE_UNAVAILABLE",
        "failed_source": f"{name} ({base_url})",
        "message": (
            f"Không thể tổng hợp dữ liệu thời gian thực do {name} "
            f"tạm ngừng hoặc quá hạn timeout {TIMEOUT_SECONDS}s."
        ),
    }
    return jsonify(body), 503


class SourceFailure(Exception):
    """Mot nguon khong tra duoc du lieu (lam federation tra 503/502)."""

    def __init__(self, response):
        self.response = response


def fetch_source(name, base_url, path, params=None):
    """Goi 1 nguon. Tra ve (status, json) neu 200/404; nem SourceFailure neu loi."""
    url = base_url + path
    try:
        resp = session.get(url, params=params, timeout=TIMEOUT_SECONDS)
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
        raise SourceFailure(source_unavailable(name, base_url, type(exc).__name__))
    if resp.status_code >= 500:
        raise SourceFailure(source_unavailable(name, base_url, f"HTTP {resp.status_code}"))
    if resp.status_code not in (200, 404):
        logger.error("Unexpected status %s from %s", resp.status_code, url)
        raise SourceFailure(
            error_response(
                502, "SOURCE_ERROR",
                f"{name} tra ve ma trang thai khong mong doi: {resp.status_code}",
                failed_source=f"{name} ({base_url})",
            )
        )
    try:
        return resp.status_code, resp.json()
    except ValueError:
        raise SourceFailure(source_unavailable(name, base_url, "invalid JSON"))


@app.get("/api/federation/health")
def health():
    return jsonify(
        {"service": "federation-service", "status": "ok", "time_utc": utc_now_str()}
    ), 200


@app.get("/api/federation/student-report/<student_id>")
def student_report(student_id):
    started = time.perf_counter()
    semester = request.args.get("semester", "")

    # 1) Validate dau vao
    if not STUDENT_ID_RE.match(student_id):
        return error_response(400, "INVALID_INPUT", "student_id phai co dang SV0001 (^SV\\d{4}$).")
    if not SEMESTER_RE.match(semester):
        return error_response(
            400, "INVALID_INPUT",
            "semester la bat buoc va phai co dang 2026-1 (^\\d{4}-[123]$), truyen qua ?semester=.",
        )

    # 2) Goi truc tiep 2 nguon (timeout 3s moi nguon)
    try:
        st_ac, academic = fetch_source(
            "academic-service", ACADEMIC_URL, f"/api/academic/students/{student_id}"
        )
        if st_ac == 404:
            return error_response(404, "NOT_FOUND", f"Khong tim thay sinh vien {student_id}.")

        st_fin, finance = fetch_source(
            "finance-service", FINANCE_URL, f"/api/finance/tuition/{student_id}",
            params={"semester": semester},
        )
        if st_fin == 404:
            return error_response(
                404, "NOT_FOUND",
                f"Khong co ban ghi hoc phi cua {student_id} trong hoc ky {semester}.",
            )
    except SourceFailure as failure:
        return failure.response

    # 3) Ghep du lieu trong bo nho
    data = {
        "student_id": academic["student_id"],
        "full_name": academic["full_name"],
        "class_code": academic["class_code"],
        "major": academic["major"],
        "academic_status": academic["academic_status"],
        "gpa": academic["gpa"],
        "semester": finance["semester"],
        "tuition_fee": finance["tuition_fee"],
        "paid_amount": finance["paid_amount"],
        "payment_status": finance["payment_status"],
        "finance_updated_at_utc": finance["updated_at_utc"],
    }
    body = {
        "integration_mode": INTEGRATION_MODE,
        "note": NOTE,
        "queried_at_utc": utc_now_str(),
        "last_synced_at_utc": None,
        "data_age_seconds": 0.0,
        "is_stale_warning": False,
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        "data": data,
    }
    logger.info("200 student-report %s %s in %.2f ms", student_id, semester, body["duration_ms"])
    return jsonify(body), 200


@app.errorhandler(404)
def not_found(_e):
    return error_response(404, "NOT_FOUND", "Endpoint khong ton tai.")


@app.errorhandler(405)
def method_not_allowed(_e):
    return error_response(405, "METHOD_NOT_ALLOWED", "Phuong thuc HTTP khong duoc ho tro.")


@app.errorhandler(Exception)
def unhandled(exc):
    logger.exception("Unhandled error: %s", exc)
    return error_response(500, "INTERNAL_ERROR", "Loi noi bo cua federation-service.")


if __name__ == "__main__":
    logger.info("federation-service starting on :%s", FEDERATION_PORT)
    app.run(host="127.0.0.1", port=FEDERATION_PORT, debug=False)
