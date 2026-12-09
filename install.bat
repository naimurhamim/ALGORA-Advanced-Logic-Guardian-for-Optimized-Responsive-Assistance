@echo off
setlocal EnableExtensions EnableDelayedExpansion
title A.L.G.O.R.A 2.0 -- 1-Click Auto Installer
cd /d "%~dp0"

echo ============================================================
echo   A.L.G.O.R.A 2.0 -- 1-Click Windows Auto Installer
echo ============================================================
echo.

REM 1. Locate Python 3.10+ (or auto-install Python 3.12 via winget)
set "PY_CMD="
py -3.12 --version >nul 2>&1 && set "PY_CMD=py -3.12"
if not defined PY_CMD (
    py -3.11 --version >nul 2>&1 && set "PY_CMD=py -3.11"
)
if not defined PY_CMD (
    python --version >nul 2>&1 && set "PY_CMD=python"
)

if not defined PY_CMD (
    echo [1/5] Python not found. Attempting auto-install via winget...
    where winget >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] Python 3.11/3.12 and winget were not found.
        echo Please install Python 3.12 from https://www.python.org/downloads/ and check "Add Python to PATH".
        pause
        exit /b 1
    )
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    echo [INFO] Please close this window and re-run install.bat so the updated PATH takes effect.
    pause
    exit /b 0
)
echo [1/5] Using Python: %PY_CMD%

REM 2. Create virtual environment (venv2) and install dependencies
if not exist "venv2\Scripts\python.exe" (
    echo [2/5] Creating virtual environment in venv2...
    %PY_CMD% -m venv venv2
    if errorlevel 1 (
        echo [ERROR] Failed to create venv2.
        pause
        exit /b 1
    )
) else (
    echo [2/5] Found existing venv2 virtual environment.
)

echo [3/5] Installing Python dependencies (this may take a few minutes)...
"venv2\Scripts\python.exe" -m pip install --upgrade pip
"venv2\Scripts\pip.exe" install -r requirements.txt
if errorlevel 1 (
    echo [WARN] One or more optional packages failed to install. Continuing setup...
)

REM 3. Initialize .env safely without overwriting existing keys
if not exist ".env" (
    if exist ".env.example" (
        copy /y ".env.example" ".env" >nul
        echo [4/5] Created .env from .env.example.
    )
) else (
    echo [4/5] Preserving your existing .env configuration.
)

REM 4. Optional local GPU engine (Ollama) check
set "HAS_OLLAMA=0"
where ollama >nul 2>&1 && set "HAS_OLLAMA=1"
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "HAS_OLLAMA=1"
if exist "D:\Ollama\ollama.exe" set "HAS_OLLAMA=1"
if "%HAS_OLLAMA%"=="0" (
    echo.
    echo [OPTIONAL] Ollama is not installed yet (needed only for offline Local GPU models).
    set /p INSTALL_OLLAMA="Install Ollama now via winget? [y/N]: "
    if /i "!INSTALL_OLLAMA!"=="y" (
        winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
    )
) else (
    echo [OK] Ollama detected on system.
)

REM 5. Create Windows Desktop Shortcut
echo [5/5] Creating Desktop Shortcut for A.L.G.O.R.A 2.0...
set "WORKDIR=%CD%"
set "ICONPATH=%CD%\assets\algora_icon.ico"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ws = New-Object -ComObject WScript.Shell; $lnk = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\A.L.G.O.R.A 2.0.lnk'); $lnk.TargetPath = '%WORKDIR%\venv2\Scripts\pythonw.exe'; $lnk.Arguments = '\"%WORKDIR%\run_algora.py\"'; $lnk.WorkingDirectory = '%WORKDIR%'; if (Test-Path '%ICONPATH%') { $lnk.IconLocation = '%ICONPATH%' }; $lnk.Save()"

echo.
echo ============================================================
echo   Setup Complete! Desktop shortcut "A.L.G.O.R.A 2.0" ready.
echo ============================================================
set /p LAUNCH_NOW="Launch A.L.G.O.R.A 2.0 now? [Y/n]: "
if /i "!LAUNCH_NOW!"=="n" goto :eof
start "" "venv2\Scripts\pythonw.exe" "%CD%\run_algora.py"
