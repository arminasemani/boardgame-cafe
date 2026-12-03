@echo off
setlocal
set "APP_DIR=%~dp0"
set "DATA_DIR=%LOCALAPPDATA%\BoardgameCafe"
set "LOG_DIR=%DATA_DIR%\logs"
set "LICENSE_PUBLIC_KEY_PATH=%APP_DIR%assets\license_public.pem"

if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

rem Start each local service only when its port is not already occupied.
rem The inverted result deliberately returns errorlevel 1 when the port is closed.
powershell.exe -NoProfile -Command "exit [int](-not (Test-NetConnection -ComputerName 127.0.0.1 -Port 8000 -InformationLevel Quiet))" >nul 2>&1
if errorlevel 1 start "Boardgame Cafe API" /b "%APP_DIR%backend.exe" > "%LOG_DIR%\backend.log" 2>&1

powershell.exe -NoProfile -Command "exit [int](-not (Test-NetConnection -ComputerName 127.0.0.1 -Port 3000 -InformationLevel Quiet))" >nul 2>&1
if errorlevel 1 (
  set "PORT=3000"
  set "HOSTNAME=0.0.0.0"
  set "BACKEND_INTERNAL_URL=http://127.0.0.1:8000"
  start "Boardgame Cafe" /b "%APP_DIR%frontend\node.exe" "%APP_DIR%frontend\server.js" > "%LOG_DIR%\frontend.log" 2>&1
)

rem Give first launches a moment to bind, then open the local UI.
timeout /t 3 /nobreak >nul
start "" "http://127.0.0.1:3000"
endlocal
