import argparse
import os
import sys
from datetime import datetime, timezone

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from services.db_config import get_connection


def compute_status(tuition_fee: float, paid_amount: float) -> str:
    if paid_amount <= 0:
        return "UNPAID"
    if paid_amount < tuition_fee:
        return "PARTIAL"
    return "PAID"


def seed(count: int, semester: str):
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")
    classes = ["D24CQHT01", "D24CQHT02", "D24CQCN01", "D24CQCN02"]
    majors = ["He thong thong tin", "Cong nghe thong tin"]

    acad_conn = get_connection("academic")
    fin_conn = get_connection("finance")

    try:
        with acad_conn.cursor() as acur, fin_conn.cursor() as fcur:
            acur.execute("DELETE FROM enrollments")
            acur.execute("DELETE FROM students")
            fcur.execute("DELETE FROM finance_audit_log")
            fcur.execute("DELETE FROM tuition_records")

            student_rows = []
            enrollment_rows = []
            tuition_rows = []

            for i in range(1, count + 1):
                sid = f"SV{i:04d}"
                full_name = f"Nguyen Van A{i:02d}"
                class_code = classes[(i - 1) % len(classes)]
                major = majors[(i - 1) % len(majors)]
                gpa = 3.45 if i == 1 else round(2.50 + ((i * 7) % 140) / 100.0, 2)

                student_rows.append((sid, full_name, class_code, major, "ACTIVE", gpa, now_utc))
                enrollment_rows.append((sid, semester, "INT1340", 3, now_utc))

                if i == 1:
                    fee, paid = 12500000.00, 12500000.00
                elif i % 3 == 0:
                    fee, paid = 12500000.00, 0.00
                elif i % 3 == 1:
                    fee, paid = 12500000.00, 6000000.00
                else:
                    fee, paid = 12500000.00, 12500000.00

                status = compute_status(fee, paid)
                tuition_rows.append((sid, semester, fee, paid, status, now_utc))

            acur.executemany(
                """
                INSERT INTO students
                    (student_id, full_name, class_code, major, academic_status, gpa, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                student_rows,
            )
            acur.executemany(
                """
                INSERT INTO enrollments (student_id, semester, course_code, credits, registered_at)
                VALUES (%s, %s, %s, %s, %s)
                """,
                enrollment_rows,
            )
            fcur.executemany(
                """
                INSERT INTO tuition_records
                    (student_id, semester, tuition_fee, paid_amount, payment_status, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                tuition_rows,
            )

        acad_conn.commit()
        fin_conn.commit()
        print(f"Seeded {count} students and tuition records for semester {semester}.")
    except Exception:
        acad_conn.rollback()
        fin_conn.rollback()
        raise
    finally:
        acad_conn.close()
        fin_conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=50)
    parser.add_argument("--semester", type=str, default="2026-1")
    args = parser.parse_args()
    seed(args.count, args.semester)
