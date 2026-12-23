@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo  MedDeID-VN Local Dev Launcher (SYNTHETIC DEMO DATA ONLY)
echo  Never upload real patient PHI. Not a diagnostic device.
echo ============================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Missing .venv. Run: uv sync --extra ocr --extra service
    pause
    exit /b 1
)

if not exist "web\node_modules" (
    echo [ERROR] Missing web\node_modules. Run: npm --prefix web install
    pause
    exit /b 1
)

if not defined MEDDEID_K_PROJECT (
    set "MEDDEID_K_PROJECT=0123456789abcdef0123456789abcdef"
    echo [INFO] Using local-only synthetic demo key for MEDDEID_K_PROJECT.
)

echo [1/2] Starting FastAPI backend on http://127.0.0.1:8000 ...
start "MedDeID-VN API (8000)" /D "%~dp0" cmd /k "uv run --no-sync uvicorn api.app:app --reload --port 8000"

echo [2/2] Starting Vite React Web Platform on http://localhost:5173 ...
start "MedDeID-VN Web (5173)" /D "%~dp0" cmd /k "npm --prefix web run dev"

echo Waiting 3 seconds before opening browser...
timeout /t 3 /nobreak >nul
start "" "http://localhost:5173"

echo.
echo Ready! Close the two opened terminal windows to stop the servers.
endlocal
