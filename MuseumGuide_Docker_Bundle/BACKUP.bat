@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\archive.ps1" BACKUP
if errorlevel 1 echo BACKUP did not complete.
pause
