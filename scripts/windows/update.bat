@echo off
REM STETS - update this folder to the latest main (Windows)
REM Usage: scripts\windows\update.bat [--yes-stash] [--reset-demo]
REM --yes-stash  stashes local changes without asking.
REM --reset-demo resets the demo data without asking (deletes ALL local data).

cd /d "%~dp0..\.."

setlocal EnableDelayedExpansion

echo.
echo ========================================================================
echo   STETS - update
echo ========================================================================
echo.

REM Keep this on one line: cmd reads a batch file while running it, and the update may replace
REM this file.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0update.ps1" %* & set "RC=!ERRORLEVEL!" & echo. & pause & exit /b !RC!
