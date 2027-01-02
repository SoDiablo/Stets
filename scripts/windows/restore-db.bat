@echo off
REM STETS - restore the app database from a backup (Windows)
REM Usage: scripts\windows\restore-db.bat backups\stets-YYYYMMDD-HHMM.sql.gz
REM WARNING: replaces ALL data of the app database. Asks first, and keeps a copy of the current
REM data in backups\before-restore-*.sql.gz. Stop the backend before you run it.

setlocal EnableExtensions
set "FILE=%~f1"
if "%~1"=="" goto USAGE
if not exist "%FILE%" goto USAGE
cd /d "%~dp0..\.."

REM A damaged file stops here.
docker compose exec -T mysql gzip -t < "%FILE%"
if errorlevel 1 (
    echo The backup file cannot be read, or MySQL is not running. No data was changed.
    exit /b 1
)

echo This replaces ALL data of the STETS database with: %FILE%
set "ANSWER="
set /p "ANSWER=Type RESTORE to continue: "
if not "%ANSWER%"=="RESTORE" (
    echo Cancelled. No data was changed.
    exit /b 1
)

call "%~dp0backup-db.bat" before-restore
if errorlevel 1 exit /b 1
docker compose exec -T mysql bash -c "set -eo pipefail; export MYSQL_PWD=$MYSQL_PASSWORD; echo DROP DATABASE $MYSQL_DATABASE';' CREATE DATABASE $MYSQL_DATABASE | mysql -u$MYSQL_USER; gunzip | mysql -u$MYSQL_USER $MYSQL_DATABASE" < "%FILE%"
if errorlevel 1 (
    echo Restore FAILED. The data from before is in backups\before-restore-*.sql.gz
    exit /b 1
)
echo Restored. Run "python -m alembic upgrade head" in backend\ before you start the app.
exit /b 0

:USAGE
echo Usage: scripts\windows\restore-db.bat backups\stets-YYYYMMDD-HHMM.sql.gz
exit /b 1
