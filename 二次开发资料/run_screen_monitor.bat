@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title screen_monitor4

echo ============================================
echo   screen_monitor4
echo ============================================
echo.

set "SESSION_ID=%~1"
if /i "%SESSION_ID%"=="--help" goto :usage
if /i "%SESSION_ID%"=="-h" goto :usage

python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found. Please install Python 3.11+
    pause
    exit /b 1
)

echo [1/2] Installing dependencies...
pip install -r screen_monitor4\requirements.txt --quiet --disable-pip-version-check
if errorlevel 1 (
    echo WARN: Dependency install failed, trying to continue...
)

echo.
echo [2/2] Starting screen monitor...
echo   Config: %~dp0config
if defined SESSION_ID (
    echo   session_id: %SESSION_ID%
) else (
    echo   session_id: none ^(preview mode^)
)
echo   Press Ctrl+C to stop
echo.

set PYTHONPATH=%~dp0
if defined SESSION_ID (
    python -m screen_monitor4.main --config-dir config --session-id "%SESSION_ID%"
) else (
    python -m screen_monitor4.main --config-dir config
)

echo.
echo Exit code: %ERRORLEVEL%
pause
exit /b %ERRORLEVEL%

:usage
echo Usage:
echo   run_screen_monitor.bat                 ^(preview mode, no session_id^)
echo   run_screen_monitor.bat SESSION_ID      ^(session mode from kaibo-compatible startup^)
echo.
pause
exit /b 0