@echo off
title Aegis Tactical SOC - Live Diorama Breach Test
cd /d "%~dp0"
echo ================================================================
echo   AEGIS SOC: PHYSICAL DIORAMA INTRUSION & ARDUINO ALERT TRIGGER
echo ================================================================
echo.
echo Running AI Spatial Intrusion Detection on your Diorama Photo...
echo.
.\.venv\Scripts\python.exe scripts\trigger_live_diorama_breach.py
echo.
pause
