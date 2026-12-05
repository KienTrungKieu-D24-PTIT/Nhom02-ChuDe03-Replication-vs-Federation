"""
measure_storage.py - SV2 (Pham Minh Tuan) - Nhom 02 / Chu de 03
Chay ANALYZE TABLE tren ca 3 CSDL (academic_db, finance_db, reporting_db),
truy van information_schema.TABLES va xuat 05_Raw_Metrics/storage_report.csv.
"""
import argparse
import csv
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # .../03_SourceCode
REPO_ROOT = BASE_DIR.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

load_dotenv(BASE_DIR / ".env")

from services.db_config import get_connection

TS_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"

SCHEMA_SPECS = [
    ("academic", os.getenv("ACADEMIC_DB_NAME", "academic_db"), ("students", "enrollments")),
    ("finance", os.getenv("FINANCE_DB_NAME", "finance_db"), ("tuition_records", "finance_audit_log")),
    (
        "reporting",
        os.getenv("REPORTING_DB_NAME", "reporting_db"),
        ("rep_academic_students", "rep_finance_tuition", "sync_history"),
    ),
]


def measure_schema(db_key: str, schema_name: str, tables: tuple[str, ...]) -> list[dict]:
    conn = get_connection(db_key)
    try:
        with conn.cursor() as cur:
            quoted = ", ".join(f"`{schema_name}`.`{tbl}`" for tbl in tables)
            cur.execute(f"ANALYZE TABLE {quoted}")
            cur.fetchall()

            placeholders = ", ".join(["%s"] * len(tables))
            cur.execute(
                f"""
                SELECT
                    TABLE_SCHEMA AS database_name,
                    TABLE_NAME AS table_name,
                    TABLE_ROWS AS approx_rows,
                    DATA_LENGTH AS data_bytes,
                    INDEX_LENGTH AS index_bytes,
                    (DATA_LENGTH + INDEX_LENGTH) AS total_bytes,
                    ROUND((DATA_LENGTH + INDEX_LENGTH) / 1024, 2) AS total_kb
                FROM information_schema.TABLES
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME IN ({placeholders})
                ORDER BY TABLE_NAME
                """,
                (schema_name, *tables),
            )
            return cur.fetchall()
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Do Storage Overhead tach bach 3 CSDL MySQL")
    parser.add_argument(
        "--out",
        default=str(REPO_ROOT / "05_Raw_Metrics" / "storage_report.csv"),
        help="Duong dan file CSV ket qua",
    )
    args = parser.parse_args()

    measured_at = datetime.now(timezone.utc).strftime(TS_FORMAT)
    table_rows = []
    for db_key, schema_name, tables in SCHEMA_SPECS:
        rows = measure_schema(db_key, schema_name, tables)
        for r in rows:
            table_rows.append(
                {
                    "record_type": "TABLE",
                    "database_name": r["database_name"],
                    "table_name": r["table_name"],
                    "approx_rows": int(r["approx_rows"] or 0),
                    "data_bytes": int(r["data_bytes"] or 0),
                    "index_bytes": int(r["index_bytes"] or 0),
                    "total_bytes": int(r["total_bytes"] or 0),
                    "total_kb": float(r["total_kb"] or 0.0),
                    "note": "InnoDB page-level statistics after ANALYZE TABLE",
                    "measured_at_utc": measured_at,
                }
            )

    by_key = {(r["database_name"], r["table_name"]): r for r in table_rows}
    acad_db = os.getenv("ACADEMIC_DB_NAME", "academic_db")
    fin_db = os.getenv("FINANCE_DB_NAME", "finance_db")
    rep_db = os.getenv("REPORTING_DB_NAME", "reporting_db")

    sources_bytes = sum(r["total_bytes"] for r in table_rows if r["database_name"] in (acad_db, fin_db))
    rep_acad_bytes = by_key[(rep_db, "rep_academic_students")]["total_bytes"]
    rep_fin_bytes = by_key[(rep_db, "rep_finance_tuition")]["total_bytes"]
    rep_meta_bytes = by_key[(rep_db, "sync_history")]["total_bytes"]
    rep_total_bytes = rep_acad_bytes + rep_fin_bytes + rep_meta_bytes

    summary_rows = [
        {
            "record_type": "SUMMARY",
            "database_name": f"{acad_db} + {fin_db}",
            "table_name": "S_sources_total",
            "approx_rows": sum(r["approx_rows"] for r in table_rows if r["database_name"] in (acad_db, fin_db)),
            "data_bytes": sum(r["data_bytes"] for r in table_rows if r["database_name"] in (acad_db, fin_db)),
            "index_bytes": sum(r["index_bytes"] for r in table_rows if r["database_name"] in (acad_db, fin_db)),
            "total_bytes": sources_bytes,
            "total_kb": round(sources_bytes / 1024, 2),
            "note": "Tong dung luong 2 CSDL nguon",
            "measured_at_utc": measured_at,
        },
        {
            "record_type": "SUMMARY",
            "database_name": rep_db,
            "table_name": "S_rep_academic",
            "approx_rows": by_key[(rep_db, "rep_academic_students")]["approx_rows"],
            "data_bytes": by_key[(rep_db, "rep_academic_students")]["data_bytes"],
            "index_bytes": by_key[(rep_db, "rep_academic_students")]["index_bytes"],
            "total_bytes": rep_acad_bytes,
            "total_kb": round(rep_acad_bytes / 1024, 2),
            "note": "Ban sao hoc vu (rep_academic_students)",
            "measured_at_utc": measured_at,
        },
        {
            "record_type": "SUMMARY",
            "database_name": rep_db,
            "table_name": "S_rep_finance",
            "approx_rows": by_key[(rep_db, "rep_finance_tuition")]["approx_rows"],
            "data_bytes": by_key[(rep_db, "rep_finance_tuition")]["data_bytes"],
            "index_bytes": by_key[(rep_db, "rep_finance_tuition")]["index_bytes"],
            "total_bytes": rep_fin_bytes,
            "total_kb": round(rep_fin_bytes / 1024, 2),
            "note": "Ban sao hoc phi (rep_finance_tuition)",
            "measured_at_utc": measured_at,
        },
        {
            "record_type": "SUMMARY",
            "database_name": rep_db,
            "table_name": "S_sync_meta",
            "approx_rows": by_key[(rep_db, "sync_history")]["approx_rows"],
            "data_bytes": by_key[(rep_db, "sync_history")]["data_bytes"],
            "index_bytes": by_key[(rep_db, "sync_history")]["index_bytes"],
            "total_bytes": rep_meta_bytes,
            "total_kb": round(rep_meta_bytes / 1024, 2),
            "note": "Metadata lich su dong bo (sync_history)",
            "measured_at_utc": measured_at,
        },
        {
            "record_type": "SUMMARY",
            "database_name": rep_db,
            "table_name": "S_reporting_total",
            "approx_rows": sum(r["approx_rows"] for r in table_rows if r["database_name"] == rep_db),
            "data_bytes": sum(r["data_bytes"] for r in table_rows if r["database_name"] == rep_db),
            "index_bytes": sum(r["index_bytes"] for r in table_rows if r["database_name"] == rep_db),
            "total_bytes": rep_total_bytes,
            "total_kb": round(rep_total_bytes / 1024, 2),
            "note": "Tong dung luong ban sao + metadata cua Data Replication",
            "measured_at_utc": measured_at,
        },
        {
            "record_type": "SUMMARY",
            "database_name": "federation_simulated",
            "table_name": "Additional_replicated_business_data",
            "approx_rows": 0,
            "data_bytes": 0,
            "index_bytes": 0,
            "total_bytes": 0,
            "total_kb": 0.0,
            "note": "Federation khong duy tri ban sao du lieu nghiep vu (0 KB)",
            "measured_at_utc": measured_at,
        },
    ]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    all_rows = table_rows + summary_rows
    fieldnames = list(all_rows[0].keys())
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_rows)

    print(f"\n=== STORAGE OVERHEAD REPORT ({measured_at}) ===")
    print(f"{'Schema':<16}{'Table':<26}{'Rows':>6}{'Data(B)':>10}{'Idx(B)':>10}{'Total(KB)':>12}")
    print("-" * 80)
    for r in table_rows:
        print(
            f"{r['database_name']:<16}{r['table_name']:<26}{r['approx_rows']:>6}"
            f"{r['data_bytes']:>10}{r['index_bytes']:>10}{r['total_kb']:>12.2f}"
        )
    print("-" * 80)
    for s in summary_rows:
        print(f"{s['table_name']:<42} -> {s['total_kb']:>8.2f} KB ({s['total_bytes']} bytes)")
    print(f"\nDa xuat CSV: {out_path}")


if __name__ == "__main__":
    main()
