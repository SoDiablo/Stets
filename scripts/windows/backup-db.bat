@echo off
REM STETS - back up the app database (Windows)
REM Usage: scripts\windows\backup-db.bat
REM Writes backups\stets-YYYYMMDD-HHMM.sql.gz and keeps the newest 14. MySQL must be running
REM (docker compose up -d). User and password come from .env through the mysql container; they are
REM never printed.

cd /d "%~dp0..\.."
setlocal EnableExtensions

REM restore-db.bat uses its own name, so the rotation never removes that copy.
set "PREFIX=%~1"
if "%PREFIX%"=="" set "PREFIX=stets"
set "KEEP=14"

for /f %%t in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmm"') do set "STAMP=%%t"
set "FILE=backups\%PREFIX%-%STAMP%.sql.gz"
if not exist backups mkdir backups

docker compose exec -T mysql bash -c "set -o pipefail; MYSQL_PWD=$MYSQL_PASSWORD mysqldump --single-transaction --no-tablespaces -u$MYSQL_USER $MYSQL_DATABASE | gzip" > "%FILE%.part"
if errorlevel 1 (
    del "%FILE%.part" 2>nul
    echo Backup FAILED. Is MySQL running? Try: docker compose up -d
    exit /b 1
)
move /y "%FILE%.part" "%FILE%" >nul
echo Backup written: %FILE%

REM The names sort by date.
if "%PREFIX%"=="stets" for /f "skip=%KEEP% delims=" %%f in ('dir /b /a-d /o-n "backups\stets-*.sql.gz"') do (
    del "backups\%%f"
    echo Old backup removed: backups\%%f
)
exit /b 0
