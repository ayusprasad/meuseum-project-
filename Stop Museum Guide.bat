@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" scripts\museum_launcher.py --stop
) else (
  cd MuseumGuide_Docker_Bundle
  docker compose --env-file .env.docker -p museum_guide stop
)
if errorlevel 1 pause
