@echo off
chcp 65001 >nul
set "PROJECT_ROOT=%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%PROJECT_ROOT%scripts\local-control.ps1" %*

if errorlevel 1 (
    echo.
    echo 操作失败，请查看上方错误信息。
    pause
    exit /b 1
)

