@echo off
title Red LED Alert Test (Pin D12)
cd /d "%~dp0"
echo ========================================================
echo   TESTING RED ALERT LED (Arduino Pin D12)
echo ========================================================
echo.
echo Look at your breadboard Red LED now!
echo.
powershell.exe -ExecutionPolicy Bypass -File .\scripts\test_red_led.ps1
echo.
pause
