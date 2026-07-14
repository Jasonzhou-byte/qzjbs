@echo off
chcp 65001 >nul 2>nul

echo =========================================
echo  Pre-deployment Automation System
echo =========================================
echo.

cd /d "%~dp0"

REM Set Oracle Instant Client path
if exist "instantclient\oci.dll" (
    set "PATH=%~dp0instantclient;%PATH%"
    echo [OK] Oracle Instant Client loaded
) else (
    echo [ERROR] instantclient not found
    pause
    exit /b 1
)

echo.
echo Starting server...
echo URL: http://localhost:8000
echo.
echo Press Ctrl+C to stop
echo =========================================
echo.

cd backend

REM Clear stale __pycache__ so edited .py always recompiles
REM (avoids loading old .pyc after copying updated files)
for /d /r %%i in (__pycache__) do @if exist "%%i" rmdir /s /q "%%i"
echo [OK] Cleared __pycache__

..\python\embed\python.exe run.py

pause
