@echo off
REM STETS - daily start (Windows)
REM Usage: scripts\windows\start.bat [--no-pull]
REM --no-pull (or STETS_NO_PULL=1) skips the update from origin/main.
REM Updates a clean main from GitHub, starts Docker/MySQL, applies migrations, opens backend+frontend, opens browser.

cd /d "%~dp0..\.."

setlocal EnableDelayedExpansion

REM Make Python output UTF-8 on Windows consoles.
set "PYTHONUTF8=1"

set "BACKEND_URL=http://127.0.0.1:8000"
set "HEALTH_URL=%BACKEND_URL%/api/v1/health"
set "FRONTEND_URL=http://localhost:5173"

echo.
echo ========================================================================
echo   STETS - daily start
echo ========================================================================
echo.

REM ---------------------------------------------------------------- [1/7] Update main
REM --updated: this script restarted itself after an update (see below).
if /i "%~1"=="--updated" goto UPDATE_DONE
if /i "%~1"=="--no-pull" goto UPDATE_SKIPPED
if "%STETS_NO_PULL%"=="1" goto UPDATE_SKIPPED
REM Keep this on one line: cmd reads a batch file while running it, and the update may replace
REM this file. After an update the new start.bat takes over and never returns here.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0update-main.ps1" & if errorlevel 11 (pause & exit /b 1) else if errorlevel 10 "%~dp0start.bat" --updated
goto UPDATE_DONE
:UPDATE_SKIPPED
echo [1/7] Update skipped ^(--no-pull^).
:UPDATE_DONE

REM ---------------------------------------------------------------- [2/7] Docker
echo [2/7] Checking Docker...
docker info >nul 2>&1
if errorlevel 1 goto START_DOCKER
echo     Docker is running.
goto DOCKER_READY

:START_DOCKER
echo     Docker is not running. Starting Docker Desktop...
if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" (
    start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
) else if exist "%LOCALAPPDATA%\Docker\Docker\Docker Desktop.exe" (
    start "" "%LOCALAPPDATA%\Docker\Docker\Docker Desktop.exe"
) else if exist "%LOCALAPPDATA%\Programs\Docker\Docker\Docker Desktop.exe" (
    start "" "%LOCALAPPDATA%\Programs\Docker\Docker\Docker Desktop.exe"
) else (
    echo.
    echo ERROR: Docker Desktop was not found.
    echo        Install Docker Desktop, start it, then run this script again.
    echo.
    pause
    exit /b 1
)
set /a WAITED=0
:WAIT_DOCKER
set /a WAITED+=5
ping -n 6 127.0.0.1 >nul
docker info >nul 2>&1
if not errorlevel 1 goto DOCKER_STARTED
if !WAITED! lss 120 (
    echo     Still waiting for Docker... !WAITED!s
    goto WAIT_DOCKER
)
echo.
echo ERROR: Docker did not start within 120 seconds.
echo        Start Docker Desktop manually and run this script again.
echo.
pause
exit /b 1
:DOCKER_STARTED
echo     Docker is running.

:DOCKER_READY

REM ---------------------------------------------------------------- [3/7] Database up
echo [3/7] Starting MySQL and Mailpit...
docker compose up -d
if errorlevel 1 (
    echo.
    echo ERROR: "docker compose up -d" failed.
    echo        Make sure Docker Desktop is running and try again.
    echo.
    pause
    exit /b 1
)

REM ---------------------------------------------------------------- [4/7] Wait healthy
echo [4/7] Waiting for MySQL to become healthy...
set "HEALTHFILE=%TEMP%\stets_mysql_health.txt"
set /a WAITED=0
:WAIT_HEALTH
if exist "%HEALTHFILE%" del /q "%HEALTHFILE%" >nul 2>&1
set "MYSQL_ID="
for /f "delims=" %%i in ('docker compose ps -q mysql') do set "MYSQL_ID=%%i"
if "!MYSQL_ID!"=="" (
    set "HEALTH=container-not-found"
    goto HEALTH_RETRY
)
docker inspect --format="{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}" !MYSQL_ID! > "%HEALTHFILE%" 2>nul
set "HEALTH="
if exist "%HEALTHFILE%" set /p HEALTH=<"%HEALTHFILE%"
if /i "!HEALTH!"=="healthy" goto HEALTH_OK
if /i "!HEALTH!"=="running" goto HEALTH_OK
:HEALTH_RETRY
set /a WAITED+=3
ping -n 4 127.0.0.1 >nul
if !WAITED! lss 120 (
    echo     Still waiting... !WAITED!s ^(state: !HEALTH!^)
    goto WAIT_HEALTH
)
echo.
echo ERROR: MySQL did not become healthy within 120 seconds.
echo        Current state: !HEALTH!
echo        Check: docker compose ps
echo.
pause
exit /b 1
:HEALTH_OK
echo     MySQL is healthy.

REM ---------------------------------------------------------------- [5/7] Migrations
echo [5/7] Applying database migrations...
if not exist "backend\.venv\Scripts\python.exe" (
    echo.
    echo ERROR: backend\.venv was not found.
    echo        Run scripts\windows\setup.bat once for first-time setup.
    echo.
    pause
    exit /b 1
)
cd /d "%~dp0..\..\backend"
call .venv\Scripts\activate.bat
if errorlevel 1 (
    echo.
    echo ERROR: Could not activate backend\.venv.
    echo.
    pause
    exit /b 1
)
python -m alembic upgrade head
if errorlevel 1 (
    echo.
    echo ERROR: "python -m alembic upgrade head" failed.
    echo        Check that .env is configured and MySQL is healthy.
    echo.
    pause
    exit /b 1
)
cd /d "%~dp0..\.."

REM ---------------------------------------------------------------- [6/7] Start servers
echo [6/7] Opening backend and frontend windows...
start "STETS Backend" /d "%~dp0..\..\backend" cmd /k "call .venv\Scripts\activate.bat && python -m uvicorn app.main:app --reload --port 8000"
if errorlevel 1 (
    echo.
    echo ERROR: Could not open the backend window.
    echo.
    pause
    exit /b 1
)
start "STETS Frontend" /d "%~dp0..\..\frontend" cmd /k "npm run dev"
if errorlevel 1 (
    echo.
    echo ERROR: Could not open the frontend window.
    echo.
    pause
    exit /b 1
)

REM ---------------------------------------------------------------- [7/7] Wait and open browser
echo [7/7] Waiting for servers...
set /a WAITED=0
:WAIT_BACKEND
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -Uri '%HEALTH_URL%' -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
if not errorlevel 1 goto BACKEND_READY
set /a WAITED+=2
ping -n 3 127.0.0.1 >nul
if !WAITED! lss 90 (
    echo     Waiting for backend... !WAITED!s
    goto WAIT_BACKEND
)
echo.
echo WARNING: Backend did not answer within 90 seconds: %HEALTH_URL%
echo          Check the "STETS Backend" window for the error.
echo.
goto WAIT_FRONTEND
:BACKEND_READY
echo     Backend is ready.

:WAIT_FRONTEND
set /a WAITED=0
:WAIT_FRONTEND_LOOP
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://localhost:5173' -TimeoutSec 2; if ($r.StatusCode -ge 200) { exit 0 } else { exit 1 } } catch { try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:5173' -TimeoutSec 2; if ($r.StatusCode -ge 200) { exit 0 } else { exit 1 } } catch { exit 1 } }" >nul 2>&1
if not errorlevel 1 goto FRONTEND_READY
set /a WAITED+=2
ping -n 3 127.0.0.1 >nul
if !WAITED! lss 90 (
    echo     Waiting for frontend... !WAITED!s
    goto WAIT_FRONTEND_LOOP
)
echo.
echo WARNING: Frontend did not answer within 90 seconds: %FRONTEND_URL%
echo          Check the "STETS Frontend" window for the error.
echo.
goto OPEN_BROWSER
:FRONTEND_READY
echo     Frontend is ready.

:OPEN_BROWSER
echo     Opening browser...
start "" "%FRONTEND_URL%"

echo.
echo ========================================================================
echo   STETS is ready
echo   URL: %FRONTEND_URL%
echo.
echo   Demo accounts ^(password = APP_DEMO_PASSWORD in .env^):
echo     Yonetici        yonetici@stets.local
echo     Depo Sorumlusu  depo@stets.local
echo     Teknik Personel teknik@stets.local
echo ========================================================================
echo.

endlocal
exit /b 0
