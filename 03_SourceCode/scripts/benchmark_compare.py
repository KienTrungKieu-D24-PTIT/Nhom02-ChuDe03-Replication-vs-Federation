"""
benchmark_compare.py - SV3 (Dao Tuan Duy) - Nhom 02 / Chu de 03

Do do tre truy van SV0001?semester=2026-1 cua:
  - Federation  (:5003)  - goi truc tiep 2 nguon moi request
  - Replication (:5004)  - doc tu reporting_db
Quy trinh moi phuong an: 5 luot warm-up (bo) + 100 luot chinh thuc.
Hai phuong an duoc do XEN KE (A,B,A,B...) de tranh sai lech do trang thai may thay doi theo thoi gian.

YEU CAU TRUOC KHI CHAY: tam dung Sync Worker (replication_sync.py) de
Replication khong bi nhieu boi tien trinh dong bo chay nen.

Chay:  python scripts/benchmark_compare.py            (se hoi xac nhan)
       python scripts/benchmark_compare.py --yes      (bo qua hoi xac nhan)
Dau ra: 05_Raw_Metrics/latency_benchmark.csv   (du lieu tho)
        05_Raw_Metrics/latency_summary.csv     (Min/P50/Avg/P95/Max)
"""
import argparse
import csv
import math
import os
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

SOURCE_DIR = Path(__file__).resolve().parent.parent          # .../03_SourceCode
REPO_ROOT = SOURCE_DIR.parent
load_dotenv(SOURCE_DIR / ".env")

FED_PORT = os.getenv("FEDERATION_PORT", "5003")
REP_PORT = os.getenv("REPLICATION_PORT", "5004")
TARGETS = {
    "FEDERATION": f"http://127.0.0.1:{FED_PORT}/api/federation/student-report/{{sid}}",
    "REPLICATION": f"http://127.0.0.1:{REP_PORT}/api/replication/student-report/{{sid}}",
}
TS_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"
TIMEOUT = 10


def percentile_nearest_rank(sorted_vals, p):
    """Percentile theo phuong phap nearest-rank (p trong 0..100)."""
    k = max(1, math.ceil(p / 100 * len(sorted_vals)))
    return sorted_vals[k - 1]


def summarize(values):
    s = sorted(values)
    return {
        "n": len(s),
        "min_ms": s[0],
        "median_p50_ms": statistics.median(s),
        "average_ms": statistics.fmean(s),
        "p95_ms": percentile_nearest_rank(s, 95),
        "max_ms": s[-1],
    }


def one_request(session, url, params):
    started = time.perf_counter()
    try:
        resp = session.get(url, params=params, timeout=TIMEOUT)
        elapsed_ms = (time.perf_counter() - started) * 1000
        server_ms = None
        if resp.status_code == 200:
            try:
                server_ms = resp.json().get("duration_ms")
            except ValueError:
                pass
        return resp.status_code, elapsed_ms, server_ms
    except requests.exceptions.RequestException as exc:
        elapsed_ms = (time.perf_counter() - started) * 1000
        print(f"  ! request loi: {type(exc).__name__}", file=sys.stderr)
        return 0, elapsed_ms, None


def main():
    ap = argparse.ArgumentParser(description="So sanh do tre Federation vs Replication")
    ap.add_argument("--student", default="SV0001")
    ap.add_argument("--semester", default="2026-1")
    ap.add_argument("--warmup", type=int, default=5)
    ap.add_argument("--runs", type=int, default=100)
    ap.add_argument("--out-dir", default=str(REPO_ROOT / "05_Raw_Metrics"))
    ap.add_argument("--yes", action="store_true", help="bo qua cau hoi xac nhan")
    args = ap.parse_args()

    if not args.yes:
        ans = input("Da TAM DUNG Sync Worker cua Replication chua? (y/N): ").strip().lower()
        if ans != "y":
            print("Hay tam dung Sync Worker roi chay lai.")
            return 1

    params = {"semester": args.semester}
    urls = {k: v.format(sid=args.student) for k, v in TARGETS.items()}
    sessions = {k: requests.Session() for k in urls}

    # Kiem tra truoc: ca hai phai tra 200
    for name, url in urls.items():
        status, _, _ = one_request(sessions[name], url, params)
        if status != 200:
            print(f"[LOI] {name} tra ve {status} - kiem tra service dang chay va da co du lieu.")
            return 1

    rows = []
    phases = [("WARMUP", args.warmup), ("MEASURE", args.runs)]
    for phase, count in phases:
        print(f"== {phase}: {count} luot moi phuong an (xen ke) ==")
        for i in range(1, count + 1):
            for name, url in urls.items():
                status, client_ms, server_ms = one_request(sessions[name], url, params)
                if phase == "MEASURE":
                    rows.append({
                        "approach": name,
                        "iteration": i,
                        "status_code": status,
                        "client_latency_ms": round(client_ms, 3),
                        "server_duration_ms": server_ms,
                        "timestamp_utc": datetime.now(timezone.utc).strftime(TS_FORMAT),
                    })

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    raw_path = out_dir / "latency_benchmark.csv"
    with open(raw_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    summary_rows = []
    print("\n=== KET QUA (client-side latency, ms; chi tinh request 200) ===")
    header = f"{'Phuong an':<13}{'N':>5}{'Min':>10}{'Median':>10}{'Average':>10}{'P95':>10}{'Max':>10}{'Loi':>6}"
    print(header)
    print("-" * len(header))
    for name in urls:
        subset = [r for r in rows if r["approach"] == name]
        ok = [r["client_latency_ms"] for r in subset if r["status_code"] == 200]
        failed = len(subset) - len(ok)
        if not ok:
            print(f"{name:<13} khong co luot nao thanh cong")
            continue
        s = summarize(ok)
        print(f"{name:<13}{s['n']:>5}{s['min_ms']:>10.2f}{s['median_p50_ms']:>10.2f}"
              f"{s['average_ms']:>10.2f}{s['p95_ms']:>10.2f}{s['max_ms']:>10.2f}{failed:>6}")
        summary_rows.append({"approach": name, **{k: (round(v, 3) if isinstance(v, float) else v)
                                                   for k, v in s.items()}, "failed_requests": failed})

    summary_path = out_dir / "latency_summary.csv"
    with open(summary_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        w.writeheader()
        w.writerows(summary_rows)

    print(f"\nDu lieu tho : {raw_path}")
    print(f"Tong hop    : {summary_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
