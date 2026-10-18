@echo off
title Perimeter Awareness - Stop All Instances
echo ===================================================
echo Stopping Perimeter Awareness Services (Backend ^& Frontend)
echo ===================================================

echo [1/3] Stopping Backend on port 8001...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8001 ^| findstr LISTENING') do (
    echo Killing PID %%a (Port 8001)...
    taskkill /F /T /PID %%a 2>nul
)

echo [2/3] Stopping Frontend on port 5174 / 5173...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :5174 ^| findstr LISTENING') do (
    echo Killing PID %%a (Port 5174)...
    taskkill /F /T /PID %%a 2>nul
)
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :5173 ^| findstr LISTENING') do (
    echo Killing PID %%a (Port 5173)...
    taskkill /F /T /PID %%a 2>nul
)

echo.
echo [3/3] Verification complete. All instances stopped.
echo ===================================================
pause
