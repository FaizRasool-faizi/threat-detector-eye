@echo off
if not defined PERIMETER_API_PORT set "PERIMETER_API_PORT=8001"
title Perimeter Awareness - Backend Server (Port %PERIMETER_API_PORT%)
echo Starting Backend FastAPI Server on http://127.0.0.1:%PERIMETER_API_PORT% ...
cd /d "%~dp0"
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port %PERIMETER_API_PORT% --reload
pause
