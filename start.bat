@echo off
setlocal EnableExtensions
title CarbonKhata Launcher
set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"

echo ==================================================================
echo   CarbonKhata - Starting Local Development Servers
echo ==================================================================
echo.

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT_DIR%\start.ps1" %*
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo [ERROR] Startup failed with code %EXIT_CODE%.
    pause
)
exit /b %EXIT_CODE%
