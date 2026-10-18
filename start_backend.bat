@echo off
title Perimeter Awareness - Backend Server (Port 8001)
echo Starting Backend FastAPI Server on http://127.0.0.1:8001 ...
cd /d "%~dp0"
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 0.0.0.0 --port 8001 --reload
pause
