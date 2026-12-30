@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

title EnglishHub V6 - Khoi dong nhanh

echo ==================================================
echo   EnglishHub V6 - Ban tich hop V5 + PR #11..#17
echo ==================================================
echo.

where python >nul 2>&1 || (
  echo [LOI] Khong tim thay Python trong PATH.
  pause
  exit /b 1
)
where npm.cmd >nul 2>&1 || (
  echo [LOI] Khong tim thay Node.js / npm trong PATH.
  pause
  exit /b 1
)

set "PYTHONUTF8=1"
set "DISABLE_JOBS=1"
set "SMTP_HOST="
set "AWS_ENDPOINT_URL_S3="
set "SCHOOL_TERM=demo-HK1"
set "DATABASE_URL=sqlite:///data/demo-v6.db"
set "BACKEND_URL=http://127.0.0.1:8015"
set "FRONTEND_ORIGIN=http://127.0.0.1:3015"
set "NEXT_TELEMETRY_DISABLED=1"

if not exist "data" mkdir "data"

echo [1/4] Kiem tra co so du lieu V6...
set "SEED_DEMO="
if not exist "data\demo-v6.db" set "SEED_DEMO=1"
python -m alembic upgrade head || (echo [LOI] Migration that bai. & pause & exit /b 1)
if defined SEED_DEMO (
  python -m app.demo_data || (echo [LOI] Seed du lieu mau that bai. & pause & exit /b 1)
)

if not exist "frontend\node_modules" (
  echo [2/4] Cai dat thu vien frontend ^(chi chay lan dau^)...
  call npm.cmd --prefix frontend ci --ignore-scripts || (echo [LOI] npm ci that bai. & pause & exit /b 1)
) else (
  echo [2/4] Thu vien frontend da san sang.
)

if not exist "frontend\.next\BUILD_ID" (
  echo Tao ban chay on dinh, co the mat mot vai phut...
  call npm.cmd --prefix frontend run build || (echo [LOI] Build that bai. & pause & exit /b 1)
)

echo [3/4] Khoi dong Backend API tai http://127.0.0.1:8015 ...
start "EnglishHub Backend :8015" cmd /k python -m uvicorn app.main:app --host 127.0.0.1 --port 8015

echo [4/4] Khoi dong Frontend Next.js tai http://127.0.0.1:3015 ...
start "EnglishHub Frontend :3015" cmd /k npm.cmd --prefix frontend run start -- --hostname 127.0.0.1 --port 3015

echo.
echo Dang cho may chu san sang...
powershell -NoProfile -Command "$urls=@('http://127.0.0.1:8015/health','http://127.0.0.1:3015/login'); for($i=0;$i -lt 45;$i++){ $ok=$true; foreach($u in $urls){ try{ $r=Invoke-WebRequest -UseBasicParsing -Uri $u -TimeoutSec 2; if($r.StatusCode -ne 200){$ok=$false} }catch{$ok=$false} }; if($ok){ exit 0 }; Start-Sleep -Seconds 1 }; exit 1"

if errorlevel 1 (
  echo [CANH BAO] May chu dang khoi dong cham, ban co the tu mo http://127.0.0.1:3015 sau vai giay.
) else (
  echo Da san sang! Dang mo trinh duyet...
  start "" "http://127.0.0.1:3015"
)

echo.
echo ==================================================
echo   Dia chi Web : http://127.0.0.1:3015
echo   Dia chi API : http://127.0.0.1:8015/docs
echo --------------------------------------------------
echo   Tai khoan demo 3 vai tro chinh ^(mat khau: matkhau123^):
echo   - Giao vien : gv.an@truong.edu.vn
echo   - Hoc sinh  : an.nm@truong.edu.vn
echo   - Quan tri  : admin@truong.edu.vn
echo   Phu huynh nhan bao cao qua email da xac nhan.
echo --------------------------------------------------
echo   Dong 2 cua so Backend va Frontend de tat web.
echo ==================================================
pause
