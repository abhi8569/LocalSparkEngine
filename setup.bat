@echo off
REM Run inside an interactive cmd window so it never vanishes silently
if "%LOCALSPARK_RUNNING%"=="" (
    set LOCALSPARK_RUNNING=1
    cmd /k "%~f0"
    exit
)

setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================
echo   LocalSpark - Setup
echo ============================================
echo.

REM --- Check for Python ---
where python >nul 2>&1
if !errorlevel! neq 0 (
    echo [ERROR] Python was not found on PATH.
    echo.
    echo   Please install Python 3.9+ first. Recommended steps:
    echo     1. Open Start Menu, search for "Terminal" or "PowerShell"
    echo     2. Run:  winget install Python.Python.3.11
    echo     3. Close this window, then re-run setup.bat
    echo.
    goto :end
)

REM --- Verify Python version >= 3.9 ---
python -c "import sys; exit(0 if sys.version_info >= (3,9) else 1)" >nul 2>&1
if !errorlevel! neq 0 (
    echo [ERROR] Python 3.9+ is required. Your current version:
    python --version
    echo.
    echo   Please upgrade Python, then re-run setup.bat.
    goto :end
)

echo [OK] Python found:
python --version
echo.

REM --- Create virtual environment ---
if exist .venv (
    echo [INFO] Virtual environment already exists, skipping creation.
) else (
    echo [STEP] Creating virtual environment (.venv^) ...
    python -m venv .venv
    if !errorlevel! neq 0 (
        echo [ERROR] Failed to create virtual environment.
        echo         Make sure you have write access to this folder.
        goto :end
    )
    echo [OK] Virtual environment created.
)
echo.

REM --- Upgrade pip ---
echo [STEP] Upgrading pip ...
.venv\Scripts\python.exe -m pip install --upgrade pip --quiet
echo [OK] pip upgraded.
echo.

REM --- Install dependencies ---
echo [STEP] Installing packages (may take 2-5 minutes the first time) ...
echo        You will see a progress bar below:
echo.
.venv\Scripts\pip.exe install -r requirements.txt
if !errorlevel! neq 0 (
    echo.
    echo [ERROR] Package installation failed.
    echo         Check your internet connection and try again.
    goto :end
)
echo.
echo [OK] All packages installed.
echo.

REM --- Pre-install DuckDB extensions ---
echo [STEP] Pre-installing DuckDB extensions (delta + azure) ...
.venv\Scripts\python.exe -c "import duckdb; con = duckdb.connect(); con.execute('INSTALL delta'); con.execute('INSTALL azure'); print('[OK] DuckDB extensions ready.')"
if !errorlevel! neq 0 (
    echo [WARN] DuckDB extensions could not be pre-installed.
    echo        They will be downloaded automatically on first use.
)
echo.

echo ============================================
echo   Setup complete!
echo   Double-click  launch.bat  to start.
echo ============================================

:end
echo.
echo Press any key to close this window ...
pause >nul
endlocal
