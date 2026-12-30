@echo off
REM ============================================================
REM  Lead Generator - One-click launcher (Windows)
REM
REM  - Creates the venv ONLY if it does not already exist.
REM  - Installs dependencies ONLY the first time (marker file).
REM  - On subsequent runs it just starts the server (fast).
REM  - Uses a dynamic port (writes to web/.server_port) so it never
REM    conflicts with an already-in-use port.
REM ============================================================

setlocal enabledelayedexpansion
cd /d "%~dp0"
set VENV_PY=myenv\Scripts\python.exe
set MARKER=myenv\.launcher_ready
set PORT_FILE=web\.server_port

echo.
echo ============================================================
echo   Lead Generator - Starting...
echo ============================================================
echo.

REM 1) Create venv ONLY if missing (never recreated once present)
if not exist "%VENV_PY%" (
    echo [1/3] First run: creating virtual environment...
    python -m venv myenv
    if errorlevel 1 (
        echo ERROR: Could not create virtual environment.
        pause
        exit /b 1
    )
) else (
    echo [1/3] Virtual environment already present - skipping creation.
)

REM 2) Install dependencies ONLY on first successful run (marker)
if not exist "%MARKER%" (
    echo [2/3] First-time dependency install (only once)...
    "%VENV_PY%" -m pip install --disable-pip-version-check -q -r requirements_relaxed.txt
    if errorlevel 1 (
        echo ERROR: Failed to install dependencies.
        pause
        exit /b 1
    )
    "%VENV_PY%" -m playwright install chromium >nul 2>&1
    echo "%DATE% %TIME% setup complete" > "%MARKER%"
    echo      Dependencies installed and marker created.
) else (
    echo [2/3] Dependencies already installed - skipping.
)

REM 3) Start the server (dynamic port) in the background
echo [3/3] Starting web interface...
echo   Port is chosen dynamically (see web\.server_port).
echo   (Close this window or press Ctrl+C to stop the server)
echo ============================================================
echo.

REM Remove stale port file if present
if exist "%PORT_FILE%" del "%PORT_FILE%"

REM Launch server in background (same window, no new console)
start "" /b "%VENV_PY%" web/run.py

REM Wait up to 15 seconds for the port file to appear
set PORT=8000
for /L %%i in (1,1,30) do (
    if exist "%PORT_FILE%" (
        set /p PORT=<"%PORT_FILE%"
        goto :port_found
    )
    timeout /t 1 /nobreak >nul
)
:port_found

echo.
echo   Server URL: http://127.0.0.1:%PORT%
echo   Opening browser...

REM Open browser to the dynamic port
start "" "http://127.0.0.1:%PORT%"

echo.
echo   Server is running. Press any key to stop.
pause >nul
endlocal
