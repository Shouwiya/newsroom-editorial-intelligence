@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\newsroom-test.ps1" -Action Start
pause
