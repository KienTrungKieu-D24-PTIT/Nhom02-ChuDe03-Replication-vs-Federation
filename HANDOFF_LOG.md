# HANDOFF LOG - NHOM 02 (CHU DE 03)

## Moc v1_SV1 (02/12/2026)
- **Nguoi ban giao:** SV1 - Kieu Trung Kien (B24DCCC169)
- **Nguoi nghiem thu cheo:** SV2 - Pham Minh Tuan (B24DCCC279)
- **Nhanh / Tag:** `feat/sv1-sources-db` / `v1_SV1`
- **Cac tep da hoan thien:**
  - `03_SourceCode/sql/00_create_users.sql`, `01_init_academic.sql`, `02_init_finance.sql` (UTC DATETIME(6))
  - `03_SourceCode/services/db_config.py`, `academic_app.py` (:5001), `finance_app.py` (:5002)
  - `03_SourceCode/scripts/seed_data.py` (50 SV gia lap, SV0001 = 12,500,000 PAID)
- **Ket qua tu kiem thu:** Health check 200 OK, bulk list 50 ban ghi, loi 400/404 chuan, PUT cap nhat hoc phi nguyen tu (PAID -> PARTIAL) + ghi `finance_audit_log` thanh cong. Da reset du lieu ve trang thai sach.
- **Ket qua nghiem thu cheo (SV2 - 03/12/2026):** PASS. Da chay lai SQL `00/01/02`, `seed_data.py --count 50 --semester 2026-1`, kiem thu health/bulk/400/404 va PUT atomic transaction (PAID -> PARTIAL, timestamp `updated_at == changed_at` trong `finance_audit_log`) thanh cong.
- **Lenh chay nhanh de nghiem thu:**
  1. Nap `00`, `01`, `02` SQL vao MySQL.
  2. Chay `python scripts\seed_data.py --count 50 --semester 2026-1`.
  3. Chay `academic_app.py` va `finance_app.py`, kiem tra `/api/academic/health`, `/api/finance/health` va `PUT /api/finance/tuition/SV0001`.

## Moc v2_SV2 (03/12/2026)
- **Nguoi ban giao:** SV2 - Pham Minh Tuan (B24DCCC279)
- **Nguoi nghiem thu cheo:** SV3 - Dao Tuan Duy (B24DCCC090)
- **Nhanh / Tag:** `feat/sv2-replication` / `v2_SV2`
- **Cac tep da hoan thien:**
  - `03_SourceCode/sql/03_init_reporting.sql` (`rep_academic_students`, `rep_finance_tuition`, `sync_history` voi `DATETIME(6)` UTC & `RUNNING/SUCCESS/FAILED`)
  - `03_SourceCode/services/replication_sync.py` (Sync Worker doc REST API `:5001` & `:5002`, Fetch-All-First -> Atomic Upsert, chu ky 60s)
  - `03_SourceCode/services/replication_app.py` (:5004 - `/health`, `/student-report/<id>?semester=`, `/sync/trigger`, `/sync/status`)
  - `03_SourceCode/scripts/measure_storage.py` (chay `ANALYZE TABLE` va xuat tach bach 3 bang `reporting_db` + tong)
  - `02_Diagrams/Replication_Data_Flow.png`
  - `05_Raw_Metrics/storage_report.csv`, `05_Raw_Metrics/sync_history_export.csv`
  - `04_Tests_And_Evidence/KT1..KT5` (16 anh minh chung chup Postman & PowerShell co timestamp)
- **Ket qua tu kiem thu:** Health 200 OK; `replication_sync.py --once` dong bo 50/50 ban ghi thanh cong; da xac minh du lieu Stale truoc sync vs Updated sau sync; khi tat `:5002`, `POST /sync/trigger` tra `503` + ghi `FAILED` va bao toan snapshot cu (khong ghi nua voi), con `GET :5004` van tra `200 OK` (100% san sang); loi `400/404` chuan; `measure_storage.py` xuat tach bach dung luong (`S_reporting_total = 48.00 KB` vs `0.00 KB` ban sao nghiep vu cho Federation). Da reset du lieu sach va sync ban chuan.
- **Lenh chay nhanh de nghiem thu:**
  1. Nap `03_SourceCode/sql/03_init_reporting.sql` vao MySQL (bang tai khoan co quyen DDL nhu `root`).
  2. Bat `academic_app.py` (:5001), `finance_app.py` (:5002) va `replication_app.py` (:5004).
  3. Chay `python services\replication_sync.py --once` (hoac chay chu ky 60s), kiem tra `GET :5004/api/replication/student-report/SV0001?semester=2026-1`.
  4. Thu tat `:5002` va goi `POST :5004/api/replication/sync/trigger` (xac nhan `503 FAILED`, `GET :5004` van `200 OK`).
  5. Chay `python scripts\measure_storage.py`.


## Moc v2_SV2 (SV3 - 03/12/2026)
- **Nguoi nghiem thu:** SV3 - Dao Tuan Duy (B24DCCC090)
- **Nguoi ban giao:** SV2 - Pham Minh Tuan (B24DCCC279) - nhanh `feat/sv2-replication` / tag `v2_SV2`
- **Ket qua:** PASS
- **Cach nghiem thu:** Gop `origin/feat/sv2-replication` vao nhanh thu nghiem, nap `03_init_reporting.sql` vao MySQL (3 bang `rep_academic_students`, `rep_finance_tuition`, `sync_history`), bat `replication_app.py` (:5004), chay `python services\replication_sync.py --once` (khong chay vong lap sync).
- **Cac ca da kiem tra lai:**
  - Health `:5004` tra 200 OK.
  - `GET /student-report/SV0001?semester=2026-1` tra `DATA_REPLICATION`, co `last_synced_at_utc`, `data_age_seconds`, `is_stale_warning`; du lieu `PAID`, 12,500,000.
  - Stale/Updated: sau PUT hoc phi 12.5tr -> 15tr, `:5004` con gia tri cu (`PAID`) truoc sync; sau `POST /sync/trigger` (200, `SUCCESS`, 50/50) tra gia tri moi (`PARTIAL`, 15,000,000).
  - Khi tat `:5002`, `GET :5004` van tra 200 voi snapshot cu.
  - Loi chuan: 400 `INVALID_INPUT` (student_id sai, thieu semester, semester sai) va 404 `NOT_FOUND` (SV9999, hoc ky 2025-1).
  - Chay lai `measure_storage.py` tren may SV3: `S_reporting_total` = 48.00 KB (SV2 bao cao 48.00 KB).
- **Chua tu kiem tra lai (dua tren bang chung cua SV2):** `POST /sync/trigger` tra 503 va ghi `FAILED` khi nguon loi.
- **Ghi chu cho SV2:**
  1. Dong `Additional_replicated_business_data -> 0.00 KB` trong bao cao `measure_storage.py` de gay hieu nham, vi hai bang `rep_*` van chiem 32 KB; nen doi nhan hoac chu thich.
  2. Anh baseline Replication co `is_stale_warning = true` khi khong chay vong lap sync; nen chu thich khi dua vao bao cao.

## Nghiem thu cheo v3_SV3 & Hop nhat nhanh main (SV1 - 05/12/2026)
- **Nguoi nghiem thu:** SV1 - Kieu Trung Kien (B24DCCC169)
- **Nguoi ban giao:** SV3 - Dao Tuan Duy (B24DCCC090) - nhanh `feat/sv3-federation-tests` / tag `v3_SV3`, `v3_SV3_evidence`
- **Ket qua:** PASS
- **Noi dung da kiem tra tren nhanh `main` hop nhat (4 service + MySQL 9.2.0):**
  - Nap thanh cong `03_init_reporting.sql`, `replication_sync.py --once` dong bo `50/50` ban ghi (`115.68ms`).
  - Health check ca 4 service (`:5001`, `:5002`, `:5003`, `:5004`) deu tra `200 OK`.
  - KT1 song song `SV0001?semester=2026-1`: Federation (`FEDERATION_SIMULATED`, `29.85ms`, `data_age_seconds=0.0`) va Replication (`DATA_REPLICATION`, `8.75ms`, `data_age_seconds=0.71`) khop du lieu `12,500,000` (`PAID`).
  - Ngoai le tren `:5003` chuan contract: `400 INVALID_INPUT` (sai ma SV, thieu `semester`), `404 NOT_FOUND` (`SV9999`), va `503 SOURCE_UNAVAILABLE` khi tat `:5002` (trong khi `:5004` van tra `200 OK`).
  - Doi chieu 4 tep CSV goc: dung luong `S_reporting_total = 48.00 KB` khop tren ca may SV2 va SV3; benchmark `n=100` khong loi (Replication Avg `31.391ms` / P95 `46.560ms` vs Federation Avg `77.814ms` / P95 `110.311ms`).

## Kiem chung tai lap KT6 tren nhanh main sach (SV2 - 05/12/2026)
- **Nguoi thuc hien:** SV2 - Pham Minh Tuan (B24DCCC279)
- **Moi truong & Thu muc sach:** Clone moi nhanh `main` vao thu muc sach (`Bai tap cuoi ki/Nhom02-ChuDe03-Replication-vs-Federation`), Python `3.13.1` (`venv` moi + `requirements.txt`), `.env` tu `.env.example`, MySQL `9.2.0` (`academic_db`, `finance_db`, `reporting_db` san co dung schema `00..03`, xoa du lieu cu & seed lai `50` SV voi `seed_data.py --count 50 --semester 2026-1`).
- **Ket qua:** PASS (100% kich ban KT1, KT2, KT3 chay qua `run_all.bat` & Postman Runner)
  - **KT1_Baseline:** `15/15` assertions PASS (`961ms`) — ca 4 `/health` (`:5001`..`:5004`) tra `200 OK`; Federation (`FEDERATION_SIMULATED`) va Replication (`DATA_REPLICATION`) khop `SV0001` (`12,500,000`, `PAID`).
  - **KT2_Update_Tuition:** `12/12` assertions PASS (`1s 193ms`) — `PUT :5002` doi `12.5tr -> 15tr` (`PAID -> PARTIAL`), Federation thay ngay, Replication truoc sync giu `12.5tr` (`PAID`), sau `POST /sync/trigger` cap nhat `15tr` (`PARTIAL`), roi hoan tac ve `12.5tr` (`PAID`) va sync lai sach.
  - **KT3_Finance_Outage:** `7/7` assertions PASS (`2s 682ms`) — khi tat `:5002`, Federation `:5003` tra `503 SOURCE_UNAVAILABLE` (`failed_source: finance-service`), trong khi Replication `:5004` van tra `200 OK` (`10ms`) tu snapshot `reporting_db`.
- **Minh chung luu kem (`04_Tests_And_Evidence/KT6_Reproducibility/`):**
  - `KT6_Repro_01_KT1_baseline.png`
  - `KT6_Repro_02_KT2_update_tuition.png`
  - `KT6_Repro_03_KT3_finance_outage.png`
