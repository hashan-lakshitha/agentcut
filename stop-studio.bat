@echo off
cd /d "%~dp0"
echo Stopping Video Agent Studio...
docker compose down
echo Stopped.
pause
