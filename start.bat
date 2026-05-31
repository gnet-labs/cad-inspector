@echo off
REM CAD Inspector launcher for Windows. Requires Docker Desktop.
REM Double-click this file to start the app and open it in your browser.

where docker >nul 2>nul
if errorlevel 1 (
    echo Docker was not found. Please install Docker Desktop for Windows first:
    echo     https://www.docker.com/products/docker-desktop/
    echo Then run this file again.
    pause
    exit /b 1
)

echo Starting CAD Inspector (first run pulls the image, ~1-2 min)...
docker compose pull
docker compose up -d
if errorlevel 1 (
    echo.
    echo Failed to start. Is Docker Desktop running? Start it and try again.
    pause
    exit /b 1
)

echo.
echo CAD Inspector is starting at http://localhost:8000
echo (First upload of a DWG triggers a one-time ODA download inside the container.)
timeout /t 3 >nul
start "" http://localhost:8000
