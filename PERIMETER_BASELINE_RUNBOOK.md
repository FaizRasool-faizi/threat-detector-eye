# Perimeter Awareness baseline runbook

These checks record build/test state and distinguish the local API, database, recorded-file input, and physical devices. Run commands from the repository root unless a section says otherwise. They do not start the API, connect to a camera, or issue database mutation requests; the direct database snapshot opens SQLite in read-only mode.

## Environment versions

Capture installed versions without printing environment variables or configuration secrets:

```powershell
.\.venv\Scripts\python.exe --version
node --version
npm.cmd --version
.\.venv\Scripts\python.exe -c "import cv2, fastapi, pytest, torch; print('fastapi', fastapi.__version__); print('pytest', pytest.__version__); print('torch', torch.__version__); print('opencv', cv2.__version__)"
```

Recorded on 2026-10-02: Python 3.11.9, Node 24.15.0, npm 11.7.0, FastAPI 0.141.1, pytest 9.1.1, PyTorch 2.6.0+cu124, OpenCV 5.0.0. Frontend build used Vite 5.4.21. Dependency versions can change; capture them again when reproducing a result.

## Frontend build

```powershell
Push-Location frontend
npm.cmd run build
Pop-Location
```

This runs TypeScript project checks and the Vite production build. It does not start the dev server. **Recorded result:** passed on 2026-10-02; Vite transformed 1,940 modules.

## Backend tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q --tb=short
```

`pytest.ini` limits default discovery to `tests/`. The autouse fixture in `tests/conftest.py` fails if a test opens the configured runtime database. Injected API apps use a temporary SQLite DB and do not start camera/pipeline background services by default. Test-generated media/reports use pytest temporary directories. Mark any genuinely physical-device test with `@pytest.mark.physical`; those tests skip unless `RUN_PHYSICAL_TESTS=1` is set. The current RTSP/webcam tests are mocked, and the tactical validator reads a repository sample file.

**Recorded result:** 317 passed, one Starlette/httpx deprecation warning, on 2026-10-02. This result covers software tests and recorded media only; it does not verify a physical camera.

## Local API health (read-only)

Check an already-running local API. Do not start `src.api.main:app` against the configured database just to run this check: its lifespan initializes the configured DB and seeds default zones/tripwires. Use an approved isolated runtime if a service needs to be started.

```powershell
curl.exe --max-time 3 -sS http://127.0.0.1:8001/api/v1/analytics/health
curl.exe --max-time 3 -sS http://127.0.0.1:8001/api/v1/cameras
curl.exe --max-time 3 -sS http://127.0.0.1:8001/api/v1/analytics/metrics
curl.exe --max-time 3 -sS http://127.0.0.1:8001/api/v1/gis/layout
```

The health endpoint reports API status, active worker count, and GPU availability. Its current `database_connected` field is hard-coded `true`, so it does not verify a database connection; use the separate SQLite read-only snapshot for that evidence. Treat an HTTP connection error as **unavailable**; do not substitute historical test output. Redact camera identifiers and stream URLs before sharing raw endpoint responses.

**Recorded result (2026-10-02 04:30 UTC):** `/api/v1/analytics/health` returned `OPERATIONAL`, `database_connected=true` (reported, not probed), `active_cameras=4`, and `gpu_available=true`; camera registry, analytics metrics, and GIS layout GETs also returned successfully. The registry returned four records. A successful health response does not establish camera source authenticity or physical-device health.

## Database snapshot (read-only)

Use SQLite URI `mode=ro`; this opens the DB read-only and reports counts plus camera source/status categories without emitting URLs or row contents:

```powershell
.\.venv\Scripts\python.exe -c "from datetime import datetime, timezone; import sqlite3; c=sqlite3.connect('file:data/perimeter.db?mode=ro', uri=True); print('utc_snapshot', datetime.now(timezone.utc).isoformat()); print('counts', {t:c.execute('select count(*) from '+t).fetchone()[0] for t in ('cameras','zones','tripwires','incidents','camera_health_logs')}); print('camera_sources', c.execute('select source_type,status,is_enabled,count(*) from cameras group by source_type,status,is_enabled order by source_type,status,is_enabled').fetchall()); c.close()"
```

Counts are time-sensitive. Record the timestamp and do not compare database hashes while another process is writing. A hash comparison is meaningful only across a quiescent interval and should never be used to justify resetting or editing the DB.

**Recorded snapshot (2026-10-02 04:31 UTC):** 4 cameras, 4 zones, 2 tripwires, 24,278 incidents, 0 camera health logs; all four registered cameras were `file` sources with `ONLINE` status and enabled. Incident count had been increasing during the session, so this is a point-in-time snapshot, not a stable fixture. No stable hash comparison was recorded while the database was active in WAL mode.

## WebSocket heartbeat and ping/pong (read-only)

The application heartbeat is read-only; the text `ping` receives the protocol's `pong` response. This check does not submit alarms or alter incidents.

```powershell
@'
import asyncio
import websockets

async def main():
    async with websockets.connect('ws://127.0.0.1:8001/api/v1/ws/telemetry', open_timeout=3) as ws:
        heartbeat = await asyncio.wait_for(ws.recv(), timeout=5)
        await ws.send('ping')
        pong = await asyncio.wait_for(ws.recv(), timeout=5)
        print('heartbeat_type', __import__('json').loads(heartbeat).get('type'))
        print('ping_reply', pong)

asyncio.run(main())
'@ | .\.venv\Scripts\python.exe -
```

**Recorded result (2026-10-02 04:30 UTC):** received `TELEMETRY_HEARTBEAT` and `pong`; heartbeat reported four active cameras. This confirms the local socket handshake and heartbeat only, not telemetry frame delivery to the UI.

## Recorded-file video input

These tests read the checked-in sample clip and do not open a webcam or network camera:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_video_stream.py::test_video_stream_open_and_metadata tests\test_video_stream.py::test_video_stream_frame_retrieval_and_eof -q --tb=short
```

**Recorded result (2026-10-02):** 2 passed. The clip metadata and complete 50-frame read/EOF path passed. The broader full suite also exercises detector output to pytest-managed temporary files.

## Device verification boundary

Do not run a live camera, RTSP, or webcam check as part of this default baseline. Physical-device verification requires an explicitly scheduled session, a known device owner, and an opt-in marked test or diagnostic command. A file source marked `ONLINE` is evidence of a registered file input only, not a physical camera.
