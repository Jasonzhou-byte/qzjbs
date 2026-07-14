@echo off

echo =========================================
echo  Pre-deployment System - One-Click Setup
echo =========================================
echo.

cd /d "%~dp0"

echo [1/3] Checking pip...
python\embed\python.exe -m pip --version >nul 2>nul
if errorlevel 1 (
    echo pip not found, installing...
    python\embed\python.exe python\embed\get-pip.py --no-index --no-warn-script-location 2>nul
    if errorlevel 1 (
        python\embed\python.exe python\embed\get-pip.py
    )
) else (
    echo pip already present, skip install
)
echo Done

echo.
echo [2/3] Installing dependencies...
cd backend
..\python\embed\python.exe -m pip install --no-index --find-links="..\offline_packages\python" -r requirements.txt
if errorlevel 1 (
    echo.
    echo [ERROR] Offline install failed! Make sure offline_packages\python
    echo contains all dependencies required by requirements.txt.
    echo Run download_missing.bat on a networked machine to fetch missing packages.
    cd ..
    pause
    exit /b 1
)
echo Done

cd ..

echo.
echo [3/3] Setup complete!
echo.
echo =========================================
echo  Now run start.bat to start the system
echo =========================================
echo.
pause
