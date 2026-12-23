@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\museum-docker.ps1" start
if not errorlevel 1 exit /b 0
echo.
echo Museum Guide could not start. Review the messages above.
pause
exit /b 1
