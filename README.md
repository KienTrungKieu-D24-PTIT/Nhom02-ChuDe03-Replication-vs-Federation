# Nhóm 02 – Chủ đề 03: So sánh Data Replication và Data Federation trong tích hợp thông tin

Học phần **Nhập môn Tích hợp Hệ thống** – Học viện Công nghệ Bưu chính Viễn thông (PTIT).

## 1. Thành viên thực hiện
| Vai trò | Họ và tên | Mã SV | Phụ trách chính |
| :--- | :--- | :--- | :--- |
| **SV1 (Nhóm trưởng)** | Kiều Trung Kiên | B24DCCC169 | Kiến trúc tổng thể, CSDL nguồn (`academic_db`, `finance_db`), phân quyền tối thiểu, `seed_data.py`, `academic_app` (:5001), `finance_app` (:5002), hợp nhất & báo cáo |
| **SV2** | Phạm Minh Tuấn | B24DCCC279 | `reporting_db` (`03_init_reporting.sql`), `replication_sync.py`, `replication_app` (:5004), `measure_storage.py`, sơ đồ & minh chứng Replication |
| **SV3** | Đào Tuấn Duy | B24DCCC090 | `federation_app` (:5003), Postman Collection (KT1–KT5), `benchmark_compare.py`, sơ đồ & minh chứng Federation |

---

## 2. Môi trường kiểm chứng
* **Hệ điều hành:** Windows 10 / 11 (PowerShell)
* **Python:** `3.10.10` (thư viện cố định trong `03_SourceCode/requirements.txt`: Flask 3.1.0, PyMySQL 1.1.1, requests 2.32.3, python-dotenv 1.0.1, cryptography 44.0.0)
* **Cơ sở dữ liệu:** MySQL Server `9.2.0` (cổng mặc định `3306`, chuẩn thời gian UTC `DATETIME(6)`)
* **Công cụ kiểm thử:** Postman / `curl.exe`

---

## 3. Cấu trúc thư mục
```text
Nhom02_ChuDe03_Replication_vs_Federation/
├── 01_BaoCao/                      # Báo cáo tổng kết (.docx, .pdf)
├── 02_Diagrams/                    # 04 sơ đồ kiến trúc, ERD và luồng dữ liệu
├── 03_SourceCode/
│   ├── .env.example                # Mẫu cấu hình kết nối DB (không commit .env)
│   ├── requirements.txt            # Danh sách thư viện Python
│   ├── run_all.bat                 # Script bật nhanh 4 service + Sync Worker
│   ├── sql/                        # 00_create_users, 01_academic, 02_finance, 03_reporting
│   ├── services/                   # db_config, academic_app, finance_app, federation_app, replication_app, replication_sync
│   └── scripts/                    # seed_data.py, measure_storage.py, benchmark_compare.py
├── 04_Tests_And_Evidence/          # Postman Collection + ảnh minh chứng KT1..KT6
├── 05_Raw_Metrics/                 # 04 tệp CSV đo gốc (storage, latency, sync_history)
├── HANDOFF_LOG.md                  # Nhật ký bàn giao và nghiệm thu chéo nội bộ
└── README.md                       # Hướng dẫn cài đặt và chạy lại hệ thống
```

---

## 4. Hướng dẫn cài đặt và chạy lại từ đầu (Kịch bản KT6)

### Bước 1: Clone kho mã nguồn và tạo môi trường ảo Python
```powershell
git clone https://github.com/KienTrungKieu-D24-PTIT/Nhom02-ChuDe03-Replication-vs-Federation.git
cd Nhom02_ChuDe03_Replication_vs_Federation\03_SourceCode

py -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
*(Nếu PowerShell chặn chạy script kích hoạt `venv`, chạy một lần: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`).*

### Bước 2: Tạo tệp cấu hình `.env`
```powershell
Copy-Item .env.example .env
```
Mở tệp `03_SourceCode\.env`, kiểm tra cổng MySQL (`3306`) và điền mật khẩu khớp với tệp `sql/00_create_users.sql`.

### Bước 3: Khởi tạo 03 CSDL và phân quyền trong MySQL
Đăng nhập MySQL bằng tài khoản `root` (có quyền DDL) và nạp tuần tự 04 tệp SQL:
```powershell
mysql -u root -p -e "SOURCE sql/00_create_users.sql; SOURCE sql/01_init_academic.sql; SOURCE sql/02_init_finance.sql; SOURCE sql/03_init_reporting.sql;"
```

### Bước 4: Nạp bộ dữ liệu mẫu 50 sinh viên (`SV0001`–`SV0050`, học kỳ `2026-1`)
```powershell
python scripts\seed_data.py --count 50 --semester 2026-1
```
*Sinh viên đối chứng `SV0001` có học phí cố định `12,500,000` VND, đã đóng `12,500,000` VND (`PAID`).*

### Bước 5: Khởi động toàn bộ hệ thống
Chạy trực tiếp script tự động trong `03_SourceCode\`:
```powershell
.\run_all.bat
```
Hệ thống sẽ mở 05 cửa sổ tương ứng:
* `academic-service` (`:5001`)
* `finance-service` (`:5002`)
* `federation-service` (`:5003`)
* `replication-service` (`:5004`)
* `replication-sync-worker` (tự động đồng bộ mỗi 60 giây; có thể chạy đơn lẻ bằng `python services\replication_sync.py --once`)

---

## 5. Danh mục API & Kịch bản kiểm thử (KT1–KT5)

| Dịch vụ | Cổng | Endpoint chính | Mục đích |
| :--- | :---: | :--- | :--- |
| Academic | `5001` | `GET /api/academic/health`, `/students`, `/students/<id>` | Hệ thống nguồn học vụ |
| Finance | `5002` | `GET /api/finance/health`, `/tuition`, `/tuition/<id>?semester=`, `PUT /api/finance/tuition/<id>` | Hệ thống nguồn học phí & giao dịch nguyên tử + audit log |
| Federation (mô phỏng) | `5003` | `GET /api/federation/health`, `/student-report/<id>?semester=` | Truy vấn liên kết thời gian thực (`FEDERATION_SIMULATED`) |
| Replication | `5004` | `GET /api/replication/health`, `/student-report/<id>?semester=`, `POST /sync/trigger`, `GET /sync/status` | Phục vụ từ bản sao `reporting_db` (`DATA_REPLICATION`) |

### Chạy kiểm thử nhanh sau khi khởi động
1. **Postman (KT1–KT4):** Import tệp `04_Tests_And_Evidence/Nhom02_ChuDe03.postman_collection.json` vào Postman và chạy lần lượt các thư mục KT1 đến KT4.
2. **Đo dung lượng lưu trữ (KT5):**
```powershell
python scripts\measure_storage.py
```
3. **Đo độ trễ 100 lượt (KT5 – 5 warm-up + 100 lượt chính thức):**
```powershell
python scripts\benchmark_compare.py
```
4. **Reset dữ liệu về trạng thái sạch sau khi kiểm thử KT2:**
```powershell
python scripts\seed_data.py --count 50 --semester 2026-1
python services\replication_sync.py --once
```

---

## 6. Xử lý sự cố thường gặp
* **Lỗi `python` mở Microsoft Store trên Windows:** Sử dụng bộ khởi chạy `py` (`py -m venv venv`) thay cho `python`.
* **Lỗi không nhận diện lệnh `mysql`:** Thêm thư mục `C:\Program Files\MySQL\MySQL Server 9.2\bin` vào biến môi trường `PATH` và kiểm tra dịch vụ `MySQL92` đang ở trạng thái `Running`.
* **Cổng `5001–5004` đang bị chiếm:** Đóng các cửa sổ Flask cũ trước khi chạy lại `run_all.bat`.
