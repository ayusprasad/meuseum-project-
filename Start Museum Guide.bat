@echo off
setlocal
cd /d "%~dp0"
set "PY="
where uv >nul 2>&1 && for /f "delims=" %%P in ('uv python find 2^>nul') do set "PY=%%P"
if not defined PY (
  py -3 -V >nul 2>&1 && set "PY=py"
)
if not defined PY (
  python -V >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo Install Python 3.10 or newer and add it to PATH.
  goto failed
)
where node >nul 2>&1 || for /f "delims=" %%N in ('powershell -NoProfile -Command "Get-AppxPackage OpenAI.CodexPrimaryRuntime* | ForEach-Object { Join-Path $_.InstallLocation 'dependencies\node\bin' }"') do set "PATH=%%N;%PATH%"
if not exist ".venv\Scripts\python.exe" (
  "%PY%" -m venv --without-pip .venv || goto failed
)
".venv\Scripts\python.exe" scripts\museum_launcher.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Museum Guide could not start. Check logs\launcher.log for details.
pause
exit /b 1
