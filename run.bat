@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found. Please run setup.bat first.
    exit /b 1
)

if not exist "frontend\dist\index.html" (
    echo [INFO] Frontend bundle missing. Building React dashboard...
    pushd frontend
    call npm install && call npm run build
    if errorlevel 1 (
        popd
        exit /b 1
    )
    popd
)

echo Starting SENTINEL AI on http://127.0.0.1:8000 ...
".venv\Scripts\python.exe" main.py --open-browser
endlocal
