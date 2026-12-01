@echo off
setlocal
title Chandu Studio Launcher
cd /d "%~dp0"

set "PORT=8001"
set "URL=http://127.0.0.1:%PORT%/"

:: Pick venv python if available, otherwise system python
set "PY=python"
if exist "venv\Scripts\python.exe" (
  set "PY=venv\Scripts\python.exe"
)

:: Check if Chandu Studio is already running on port 8001
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:%PORT%/health' -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }"
if %errorlevel%==0 (
  echo Chandu Studio is already running at %URL%
  start "" "%URL%"
  exit /b 0
)

echo Starting Chandu Studio backend on %URL% ...
start "Chandu Studio Server" /min cmd /k "cd /d "%~dp0" && "%PY%" -m uvicorn api.app:app --host 127.0.0.1 --port %PORT% --reload"

:: Wait up to 10 seconds for the server to come online
set /a TRIES=0
:waitloop
set /a TRIES+=1
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:%PORT%/health' -TimeoutSec 1; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }"
if %errorlevel%==0 goto openbrowser
if %TRIES% GEQ 10 goto openbrowser
timeout /t 1 /nobreak >nul
goto waitloop

:openbrowser
echo Opening %URL% ...
start "" "%URL%"
exit /b 0
