@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo [FORK-FINAL] Starting 91-Node Decision Engine & Frontend Server...
echo [FORK-FINAL] Access URL: http://127.0.0.1:8787
echo.
start "" http://127.0.0.1:8787
python3 backend/server.py || python backend/server.py
pause
