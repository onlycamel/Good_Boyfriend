@echo off
title Lead Validator Engine
color 0A
cls
echo ===================================================
echo   INITIALIZING THE PRAXIS ENGINE
echo   Architectural Standard: Fulinsight
echo ===================================================
echo.

REM 1. Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    color 0C
    echo [CRITICAL ERROR] Python not found. Please install Python 3.10+.
    pause
    exit
)

REM 2. Setup Virtual Environment & Dependencies
if not exist "backend\venv" (
    echo [Creating Virtual Environment...]
    python -m venv backend\venv
)

echo [Activating Environment ^& Checking Dependencies...]
call backend\venv\Scripts\activate.bat
REM Force reinstall dependencies to clear out the failed pandas install
pip install -r backend/requirements.txt --force-reinstall

REM 3. Launch Backend
echo.
echo [SUCCESS] Backend dependencies ready.
echo [STARTING ENGINE] Listening on http://localhost:5050...
echo.
echo Keep this window open while using the frontend tool.
echo.
cd backend
python app.py
pause