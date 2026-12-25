@echo off
setlocal EnableExtensions
title CarbonKhata Setup
set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"

echo ==================================================================
echo   CarbonKhata - Local Development Setup (Windows CMD)
echo   Team AUTOBOT ^| MSME Carbon Accounting ^& Decision Support
echo ==================================================================
echo.

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT_DIR%\setup.ps1" %*
set "EXIT_CODE=%ERRORLEVEL%"

echo.
if not "%EXIT_CODE%"=="0" (
    echo [ERROR] Setup exited with code %EXIT_CODE%. Review the message above.
) else (
    echo [OK] Setup complete.
    echo      Optional DB commands in backend\: scripts\init_db.py, create_owner.py, seed_demo.py
    echo      Run start.bat to launch CarbonKhata.
)
pause
exit /b %EXIT_CODE%
