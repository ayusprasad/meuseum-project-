@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\archive.ps1" RESTORE
if errorlevel 1 echo RESTORE did not complete.
pause
