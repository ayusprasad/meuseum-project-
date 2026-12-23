@echo off
setlocal
cd /d "%~dp0"
docker info >nul 2>&1
if errorlevel 1 (
 echo Start Docker Desktop in Linux container mode and try again.
 pause
 exit /b 1
)
set "archive=museum-guide.tar"
for /f "delims=" %%A in ('docker version --format "{{.Server.Arch}}"') do if /i "%%A"=="arm64" set "archive=museum-guide-arm64.tar"
if not exist "%archive%" (
 echo Please copy %archive% into this folder first.
 pause
 exit /b 1
)
docker image load --input "%archive%"
if errorlevel 1 goto fail
docker compose up -d --pull never --wait
if errorlevel 1 goto fail
echo Museum Guide is ready. Check the dashboard address below.
docker compose port frontend 8000
echo For staff login instructions open README.md.
pause
exit /b 0
:fail
echo Open README.md for troubleshooting. No data has been reset.
pause
exit /b 1
