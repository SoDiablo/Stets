@echo off
REM STETS - reset local demo data (Windows)
REM Usage: scripts\windows\reset-demo.bat
REM WARNING: deletes ALL local Docker volume data (including the test database).

cd /d "%~dp0..\.."

setlocal EnableDelayedExpansion

REM Make Python output UTF-8 on Windows consoles.
set "PYTHONUTF8=1"

echo.
echo ========================================================================
echo   STETS - reset demo data
echo   WARNING: This deletes ALL local data in Docker volumes.
echo   ^(stets database, stets_test database, and local MySQL data^)
echo ========================================================================
echo.

if /i "%~1"=="/Y" goto DO_RESET
if /i "%~1"=="--yes" goto DO_RESET

choice /C YN /M "This deletes ALL local data. Continue?"
if errorlevel 2 goto CANCELLED
if errorlevel 255 goto CANCELLED
if not errorlevel 1 goto CANCELLED
goto DO_RESET

:CANCELLED
echo.
echo Cancelled. No data was changed.
echo.
exit /b 0

:DO_RESET
REM ---------------------------------------------------------------- [1/5] Docker check
echo [1/5] Checking Docker...
docker info >nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: Docker is not running.
    echo        Start Docker Desktop and run this script again.
    echo.
    pause
    exit /b 1
)
echo     Docker is running.

REM ---------------------------------------------------------------- [2/5] Reset volume
echo [2/5] Removing containers and local volumes...
docker compose down -v
if errorlevel 1 (
    echo.
    echo ERROR: "docker compose down -v" failed.
    echo.
    pause
    exit /b 1
)

echo     Starting MySQL and Mailpit again...
docker compose up -d
if errorlevel 1 (
    echo.
    echo ERROR: "docker compose up -d" failed after reset.
    echo.
    pause
    exit /b 1
)

REM ---------------------------------------------------------------- [3/5] Wait healthy
echo [3/5] Waiting for MySQL to become healthy...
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
echo.
pause
exit /b 1
:HEALTH_OK
echo     MySQL is healthy.

REM ---------------------------------------------------------------- [4/5] Migrations
echo [4/5] Applying database migrations...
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
    echo.
    pause
    exit /b 1
)

REM ---------------------------------------------------------------- [5/5] Seed + demo
echo [5/5] Loading users, categories, and demo data...
python -m app.seed
if errorlevel 1 (
    echo.
    echo ERROR: "python -m app.seed" failed.
    echo.
    pause
    exit /b 1
)
python -m app.demo
if errorlevel 1 (
    echo.
    echo ERROR: "python -m app.demo" failed.
    echo.
    pause
    exit /b 1
)
cd /d "%~dp0..\.."

echo.
echo ========================================================================
echo   Demo data was reset successfully.
echo   You can start the app with: scripts\windows\start.bat
echo ========================================================================
echo.

endlocal
exit /b 0
