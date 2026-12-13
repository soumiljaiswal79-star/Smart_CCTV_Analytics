@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================================
echo  SENTINEL AI - Windows 11 Offline Setup
echo ============================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python is not installed or not on PATH.
    exit /b 1
)

where node >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js is not installed or not on PATH.
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/5] Creating Python virtual environment...
    python -m venv .venv
    if errorlevel 1 exit /b 1
) else (
    echo [1/5] Using existing .venv virtual environment.
)

echo [2/5] Installing Python dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 exit /b 1

echo [3/5] Preparing runtime directories and default YOLOv8 models...
".venv\Scripts\python.exe" -c "from config import ensure_directories; from core.detector import YOLODetector; ensure_directories(); d = YOLODetector(); d.load_detection_model('yolov8n.pt'); d.load_pose_model('yolov8n-pose.pt'); print('Models ready on device:', d.device)"
if errorlevel 1 exit /b 1

echo [4/5] Installing frontend dependencies...
pushd frontend
call npm install
if errorlevel 1 (
    popd
    exit /b 1
)

echo [5/5] Building React production dashboard...
call npm run build
if errorlevel 1 (
    popd
    exit /b 1
)
popd

echo ============================================================
echo  Setup complete. Run "run.bat" to launch SENTINEL AI.
echo ============================================================
endlocal
