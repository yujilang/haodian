@echo off
setlocal
cd /d "%~dp0"

rem 1) Start portable MySQL from E:\mysql if port 3306 is not listening
netstat -ano | findstr /R /C:":3306 .*LISTENING" >nul
if errorlevel 1 (
  echo [1/3] Starting MySQL 8.4 ...
  if exist "E:\mysql\start-mysql.bat" (
    start "MySQL 8.4" /min cmd /c "E:\mysql\start-mysql.bat"
    ping -n 6 127.0.0.1 >nul
  ) else (
    echo       E:\mysql\start-mysql.bat not found, please make sure MySQL is running.
  )
) else (
  echo [1/3] MySQL is already running
)

rem 2) Build frontend on first run / when dist is missing
if not exist "%~dp0frontend\dist\index.html" (
  echo [2/3] Building frontend ^(npm install ^&^& npm run build^) ...
  pushd frontend
  call npm install
  call npm run build
  popd
) else (
  echo [2/3] Frontend build is ready
)

rem 3) Start FastAPI backend (also serves frontend)
echo [3/3] Starting backend at http://localhost:8787
start "" http://localhost:8787
cd backend
.venv\Scripts\python.exe run.py
