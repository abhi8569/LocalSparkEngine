@echo off
REM Keep window open no matter what happens
if "%LOCALSPARK_RUNNING%"=="" (
    set LOCALSPARK_RUNNING=1
    cmd /k "%~f0"
    exit
)

setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================
echo   LocalSpark - Launch
echo ============================================
echo.

REM --- Check venv exists ---
if not exist ".venv\Scripts\activate.bat" (
    echo [ERROR] Virtual environment not found.
    echo         Please run setup.bat first.
    goto :end
)

REM --- Check JupyterLab is installed ---
if not exist ".venv\Scripts\jupyter.exe" (
    echo [ERROR] JupyterLab not found inside the virtual environment.
    echo         Please run setup.bat again to install dependencies.
    goto :end
)

REM --- Activate venv ---
call ".venv\Scripts\activate.bat"

echo [INFO] Starting JupyterLab ...
echo [INFO] Your browser will open automatically in a few seconds.
echo [INFO] To stop the server, press Ctrl+C in this window.
echo.

REM Launch JupyterLab - opens browser automatically
jupyter lab --notebook-dir="%~dp0notebooks"

if !errorlevel! neq 0 (
    echo.
    echo [ERROR] JupyterLab failed to start ^(exit code !errorlevel!^).
    echo         Try running setup.bat again.
)

:end
echo.
echo Press any key to close this window ...
pause >nul
endlocal
