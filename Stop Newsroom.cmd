@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\newsroom-local.ps1" -Action Stop
if errorlevel 1 (
  echo.
  pause
)
endlocal
