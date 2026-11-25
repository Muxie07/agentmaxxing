@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_step1.ps1
echo.
echo ==== finished. You can close this window. ====
pause
