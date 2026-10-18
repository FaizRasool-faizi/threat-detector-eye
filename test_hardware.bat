@echo off
title Perimeter Awareness - Hardware Diagnostic Test
cd /d "%~dp0"
echo ================================================================
echo   AI PERIMETER AWARENESS - ARDUINO HARDWARE VERIFICATION TEST
echo ================================================================
echo.

echo [*] Installing / Verifying pyserial in virtual environment...
if exist .venv\Scripts\python.exe (
    .\.venv\Scripts\python.exe -m pip install pyserial
    echo.
    echo [*] Starting Hardware Alert Test on Arduino Nano...
    echo.
    .\.venv\Scripts\python.exe scripts\test_arduino_alerts.py
) else (
    pip install pyserial
    echo.
    echo [*] Starting Hardware Alert Test on Arduino Nano...
    echo.
    python scripts\test_arduino_alerts.py
)

echo.
pause
