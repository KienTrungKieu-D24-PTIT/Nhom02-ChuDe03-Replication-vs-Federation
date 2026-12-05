@echo off
setlocal

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "PY=%ROOT%\venv\Scripts\python.exe"

echo ============================================================
echo   NHOM 02 - CHU DE 03: DATA REPLICATION vs. DATA FEDERATION
echo ============================================================

if not exist "%PY%" (
    echo [ERROR] Khong tim thay moi truong ao: %PY%
    echo Vui long chay: py -m venv venv ^&^& venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

if not exist "%ROOT%\.env" (
    echo [ERROR] Khong tim thay tep .env trong %ROOT%
    echo Vui long copy .env.example thanh .env va dien mat khau MySQL.
    pause
    exit /b 1
)

echo [1/5] Dang khoi dong Academic Service (:5001)...
start "Academic Service (:5001)" /D "%ROOT%" cmd /k ""%PY%" services\academic_app.py"

echo [2/5] Dang khoi dong Finance Service (:5002)...
start "Finance Service (:5002)" /D "%ROOT%" cmd /k ""%PY%" services\finance_app.py"

echo [3/5] Dang khoi dong Federation Service (:5003)...
start "Federation Service (:5003)" /D "%ROOT%" cmd /k ""%PY%" services\federation_app.py"

echo [4/5] Dang khoi dong Replication Service (:5004)...
start "Replication Service (:5004)" /D "%ROOT%" cmd /k ""%PY%" services\replication_app.py"

echo Cho 3 giay de 2 dich vu nguon san sang truoc khi bat Sync Worker...
timeout /t 3 /nobreak >nul

echo [5/5] Dang khoi dong Replication Sync Worker (chu ky 60s)...
start "Replication Sync Worker (60s)" /D "%ROOT%" cmd /k ""%PY%" services\replication_sync.py"

echo.
echo ============================================================
echo   DA KHOI DONG DU 4 DICH VU VA SYNC WORKER
echo   - Academic    : http://127.0.0.1:5001/api/academic/health
echo   - Finance     : http://127.0.0.1:5002/api/finance/health
echo   - Federation  : http://127.0.0.1:5003/api/federation/health
echo   - Replication : http://127.0.0.1:5004/api/replication/health
echo ============================================================
echo Nhan phim bat ky de dong cua so khoi dong nay (cac service van chay)...
pause >nul
