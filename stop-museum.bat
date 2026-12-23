@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\museum-docker.ps1" stop
if not errorlevel 1 exit /b 0
echo.
echo Museum Guide could not stop. Review the messages above.
pause
exit /b 1
