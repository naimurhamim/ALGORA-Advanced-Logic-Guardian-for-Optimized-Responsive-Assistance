@echo off
title Algora 2.0
echo.
echo  ================================
echo    ALGORA 2.0 — Choose Mode
echo  ================================
echo.
echo  [1] UI Mode (recommended)
echo  [2] Voice Only Mode
echo  [3] Text Test Mode
echo.
set /p choice="Enter choice (1/2/3): "

if "%choice%"=="1" (
    echo Starting UI Mode...
    venv2\Scripts\python.exe run_algora.py
) else if "%choice%"=="2" (
    echo Starting Voice Mode...
    venv2\Scripts\python.exe main.py
) else if "%choice%"=="3" (
    echo Starting Text Test Mode...
    venv2\Scripts\python.exe test_text.py
) else (
    echo Invalid choice.
)
pause
