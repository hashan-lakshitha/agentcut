@echo off
setlocal
cd /d "%~dp0"

echo ========================================================
echo   Video Agent Studio v1.0.0 - One-Click Launcher
echo ========================================================
echo.

where docker >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Docker Desktop is not installed or not in PATH.
    echo Please install Docker Desktop first: https://www.docker.com/products/docker-desktop/
    pause
    exit /b 1
)

where nvidia-smi >nul 2>nul
if %errorlevel%==0 (
    echo [GPU] NVIDIA GPU detected - starting with CUDA + NVENC acceleration...
    docker compose up -d --build
) else (
    echo [CPU] No NVIDIA GPU detected - starting in portable CPU mode...
    docker compose -f docker-compose.yml up -d --build
)

if errorlevel 1 (
    echo [ERROR] Failed to start Video Agent Studio container.
    pause
    exit /b 1
)

echo.
echo Waiting for Studio server at http://localhost:8891/health ...
:waitloop
curl -fsS http://127.0.0.1:8891/health >nul 2>nul
if errorlevel 1 (
    timeout /t 2 /nobreak >nul
    goto waitloop
)

echo.
echo [READY] Video Agent Studio is LIVE!
echo   Web UI : http://localhost:8891
echo   MCP API: http://localhost:8891/mcp
start "" http://localhost:8891
echo.
pause
