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
- **Lenh chay nhanh de nghiem thu:**
  1. Nap `00`, `01`, `02` SQL vao MySQL.
  2. Chay `python scripts\seed_data.py --count 50 --semester 2026-1`.
  3. Chay `academic_app.py` va `finance_app.py`, kiem tra `/api/academic/health`, `/api/finance/health` va `PUT /api/finance/tuition/SV0001`.
