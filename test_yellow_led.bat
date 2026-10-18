@echo off
title Yellow LED Warning Test (Pin D9)
cd /d "%~dp0"
echo ========================================================
echo   TESTING YELLOW WARNING LED (Arduino Pin D9)
echo ========================================================
echo.
echo Look at your breadboard Yellow LED now!
echo.
powershell.exe -ExecutionPolicy Bypass -File .\scripts\test_yellow_led.ps1
echo.
pause
