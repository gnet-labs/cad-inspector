@echo off
REM Stop CAD Inspector. Your uploads are kept in the data\ folder.
docker compose down
echo CAD Inspector stopped. Past uploads are preserved in the data folder.
timeout /t 2 >nul
