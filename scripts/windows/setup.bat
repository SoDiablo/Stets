@echo off
REM STETS - first-time setup (Windows)
REM Usage: scripts\windows\setup.bat
REM Installs dependencies, starts Docker/MySQL, loads demo data, then starts app.

cd /d "%~dp0..\.."

setlocal EnableDelayedExpansion

REM Make Python output UTF-8 on Windows consoles.
set "PYTHONUTF8=1"

echo.
echo ========================================================================
echo   STETS - first-time setup ^(Windows^)
echo   This script prepares a fresh clone and then starts the app.
echo ========================================================================
echo.

REM ---------------------------------------------------------------- [1/10] Git
echo [1/10] Checking Git...
where git >nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: Git was not found.
    echo        Install Git for Windows, then run this script again.
    echo.
    pause
    exit /b 1
)
echo     Git: OK

REM ---------------------------------------------------------------- [2/10] Docker
echo [2/10] Checking Docker...
where docker >nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: Docker was not found.
    echo        Install Docker Desktop, then run this script again.
    echo.
    pause
    exit /b 1
)
docker compose version >nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: "docker compose" is not available.
    echo        Install Docker Desktop with Compose v2, then run this script again.
    echo.
    pause
    exit /b 1
)
echo     Docker: OK

REM ---------------------------------------------------------------- [3/10] Python
echo [3/10] Checking Python 3.12+...
set "PYEXE="
where py >nul 2>&1
if not errorlevel 1 (
    py -3.12 -c "import sys" >nul 2>&1
    if not errorlevel 1 set "PYEXE=py -3.12"
)
if not defined PYEXE (
    where python >nul 2>&1
    if not errorlevel 1 (
        python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,12) else 1)" >nul 2>&1
        if not errorlevel 1 set "PYEXE=python"
    )
)
if not defined PYEXE (
    echo.
    echo ERROR: Python 3.12 or newer was not found.
    echo        Install Python 3.12+ and make sure "py" or "python" is available.
    echo.
    pause
    exit /b 1
)
for /f "delims=" %%V in ('%PYEXE% -c "import sys; print(sys.version.split()[0])" 2^>nul') do set "PYVER=%%V"
echo     Python: OK ^(%PYEXE%, %PYVER%^)

REM ---------------------------------------------------------------- [4/10] Node.js
echo [4/10] Checking Node.js 24+...
where node >nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: Node.js was not found.
    echo        Install Node.js 24 or newer, then run this script again.
    echo.
    pause
    exit /b 1
)
for /f "delims=" %%V in ('node -p "process.versions.node.split('.')[0]" 2^>nul') do set "NODEMAJOR=%%V"
set "NODEOK="
for /f "delims=" %%V in ('node -p "Number(process.versions.node.split('.')[0]) >= 24 ? 'yes' : 'no'" 2^>nul') do set "NODEOK=%%V"
if not "%NODEOK%"=="yes" (
    echo.
    echo ERROR: Node.js 24 or newer is required.
    echo        Found Node.js major version: %NODEMAJOR%
    echo.
    pause
    exit /b 1
)
where npm >nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: npm was not found. Reinstall Node.js ^(npm is included^).
    echo.
    pause
    exit /b 1
)
for /f "delims=" %%V in ('node -v 2^>nul') do set "NODEVER=%%V"
echo     Node.js: OK ^(%NODEVER%^)

REM ---------------------------------------------------------------- [5/10] .env
echo [5/10] Checking .env...
if exist ".env" (
    echo     .env already exists - leaving it unchanged.
    goto ENV_READY
)
if not exist ".env.example" (
    echo.
    echo ERROR: .env.example was not found in the repository root.
    echo.
    pause
    exit /b 1
)
copy /y ".env.example" ".env" >nul
if errorlevel 1 (
    echo.
    echo ERROR: Could not create .env from .env.example.
    echo.
    pause
    exit /b 1
)
echo.
echo     A new .env file was created from .env.example.
echo     Open .env and fill in the required values ^(DB_PASSWORD, JWT_SECRET,
echo     APP_DEMO_PASSWORD, etc.^). Do this before Docker uses it for the first time.
echo     Save the file, then press any key to continue.
echo.
pause
:ENV_READY

REM ---------------------------------------------------------------- [6/10] Backend venv + deps
echo [6/10] Setting up backend virtual environment...
if not exist "backend" (
    echo.
    echo ERROR: backend folder was not found.
    echo.
    pause
    exit /b 1
)
if not exist "backend\.venv\Scripts\python.exe" (
    cd /d "%~dp0..\..\backend"
    %PYEXE% -m venv .venv
    if errorlevel 1 (
        echo.
        echo ERROR: Could not create backend\.venv.
        echo.
        pause
        exit /b 1
    )
    cd /d "%~dp0..\.."
    echo     Created backend\.venv
) else (
    echo     backend\.venv already exists.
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
python -m pip install --upgrade pip
if errorlevel 1 (
    echo.
    echo ERROR: "python -m pip install --upgrade pip" failed.
    echo.
    pause
    exit /b 1
)
python -m pip install -r requirements-dev.txt
if errorlevel 1 (
    echo.
    echo ERROR: "pip install -r requirements-dev.txt" failed.
    echo.
    pause
    exit /b 1
)
echo     Backend packages installed.
cd /d "%~dp0..\.."

REM ---------------------------------------------------------------- [7/10] Frontend deps
echo [7/10] Installing frontend packages...
if not exist "frontend" (
    echo.
    echo ERROR: frontend folder was not found.
    echo.
    pause
    exit /b 1
)
cd /d "%~dp0..\..\frontend"
call npm ci
if errorlevel 1 (
    echo.
    echo ERROR: "npm ci" failed.
    echo.
    pause
    exit /b 1
)
echo     Frontend packages installed.
cd /d "%~dp0..\.."

REM ---------------------------------------------------------------- [8/10] Docker + MySQL
echo [8/10] Starting Docker and database services...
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

docker compose up -d
if errorlevel 1 (
    echo.
    echo ERROR: "docker compose up -d" failed.
    echo.
    pause
    exit /b 1
)

echo     Waiting for MySQL to become healthy...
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

REM ---------------------------------------------------------------- [9/10] Migrations + data
echo [9/10] Applying migrations and loading demo data...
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
echo     Database is ready.

REM ---------------------------------------------------------------- [10/10] Start
echo [10/10] Setup complete. Starting the app...
echo.
echo     Next time use: scripts\windows\start.bat
echo.

REM --no-pull: an update now could replace this file while it is still running.
call "%~dp0start.bat" --no-pull
set "START_RC=%ERRORLEVEL%"

endlocal & exit /b %START_RC%
