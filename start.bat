@echo off
setlocal EnableDelayedExpansion
title RCI Intelligence
color 0B

echo.
echo  ============================================================
echo     RCI Intelligence - Initializing...
echo  ============================================================
echo.

:: 1. Check Python
where python >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo  [*] Python not found. Installing via winget...
    winget install Python.Python.3.12 --accept-package-agreements --accept-source-agreements --silent
    if %ERRORLEVEL% NEQ 0 (
        echo  [X] Failed to install Python automatically.
        echo      Please install from python.org
        pause
        exit /b 1
    )
    echo  [OK] Python installed.
    :: Refresh PATH for the current session
    set "PATH=%LOCALAPPDATA%\Programs\Python\Python312\;%LOCALAPPDATA%\Programs\Python\Python312\Scripts\;%PATH%"
)

:: 2. Launch Ai.py (which handles everything else)
cd /d "%~dp0"
if not exist "Ai.py" (
    echo  [X] Error: Ai.py not found in the current directory.
    pause
    exit /b 1
)

python Ai.py
pause
