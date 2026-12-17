@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start-web.ps1" %*
if errorlevel 1 (
    echo.
    echo [Pacific] Startup failed. Press any key to close...
    pause >nul
)
