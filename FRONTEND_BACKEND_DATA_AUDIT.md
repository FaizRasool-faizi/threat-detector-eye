# Frontend–Backend Data Pipeline Audit

**Audit date:** 2026-10-02 (Asia/Karachi)  
**Scope:** Repository source/configuration review plus read-only checks against the local FastAPI server and SQLite database. No application code, settings, schema, or records were changed.  
**Evidence labels:** *Static* means established by source inspection. *Runtime* means observed by GET-only HTTP calls or SQLite `mode=ro` queries. HTTP 200 alone was not treated as proof of data authenticity.

## Executive summary

This repository has two distinct interfaces: the React/Vite console calls FastAPI; the separate Streamlit dashboard runs the CV pipeline in-process and is not a React client of FastAPI.

The React console does receive backend data. Runtime checks confirmed the camera registry, worker health, persisted incidents, computed tactical analytics, an empty GIS track response, and the tactical agent roster. However, the current registered camera inputs are local MP4 files, including the sample perimeter and unknown-test video. The live capture workers were streaming from these file sources, not a verified physical RTSP camera. SQLite held 23,858 incidents while tactical analytics reported only 2,000 because its engine caps input at the newest 2,000 records.

The visible console is **MIXED**: real persisted data, backend-computed data, hardcoded defaults, local simulation state, synthetic fallback analytics, fixed map geometry, in-memory agent data, prerecorded or cached stream fallback, and fabricated sensor displays coexist without consistent provenance labels. A successful HTTP/API handshake does not make every displayed value real.

The largest confirmed issues are silent synthetic analytics fallback, camera defaults being merged into or substituted for API results, a stream fallback chain that may show sample or cached imagery, and analytics totals computed from a capped subset. Duty roster responses are sourced from a Python constant and memory, not an authoritative external roster/database. The facility GIS layers are client constants; runtime `/gis/tracks` returned no tracks.

## Architecture and integration configuration

- **Frontend:** React 18/TypeScript/Vite, `frontend/src/main.tsx`, `frontend/src/App.tsx`; dev server port 5174 (`frontend/vite.config.ts`).
- **API client:** `frontend/src/services/api.ts`. Default base `http://localhost:8001/api/v1` (line 3); WebSocket URL is derived from it unless overridden (lines 270–278). `VITE_API_URL`/`VITE_WS_URL` are supported. No root or `frontend` `.env*` file was found. Vite proxies `/api` and `/ws` to port 8001, but default frontend URLs are absolute.
- **Backend:** FastAPI in `src/api/main.py`; routers mounted under `/api/v1` at lines 80–87. CORS is configured broadly (lines 68–75). No authentication dependency/middleware was found in inspected application wiring. Routers cover cameras, zones, tripwires, incidents, analytics, streams/WebSocket, GIS, and agents.
- **Persistence:** SQLite at `data/perimeter.db` from `configs/settings.yaml`; `src/storage/db_manager.py` implements records and queries. Zones/tripwires are seeded from configuration on startup when empty (`src/api/main.py`, `src/storage/db_seeder.py`). Tactical agent duty roster, dispatches, and AAR collections are Python in-memory structures (`src/agents/tactical_soc_agent.py`).
- **CV/streams:** FastAPI lifespan starts camera workers and `PipelineCoordinator`. `src/api/routers/streams.py` supplies MJPEG and WebSocket. The separate Streamlit flow uses `dashboard/app.py`, `PipelineService`, and `DashboardState` directly.
- **Build/tests:** `frontend/package.json` defines a build script but no test script. Python tests exist under `tests/`; they were not run. Existing reports/screenshots were treated as repository artifacts, not current runtime proof.

## Component-by-component audit matrix

| Page/component | Displayed data | Source/endpoint | Backend/DB verified? | Dummy/fallback/stale logic | Status and evidence |
|---|---|---|---|---|---|
| React camera wall / metadata | Name, location, status, source | `App` → `fetchCameras()` → `GET /api/v1/cameras?enabled_only=false` | **Yes.** Runtime returned four SQLite registry entries. All currently have `source_type=file`. | Initial `DEFAULT_CAMERAS`; nonempty results are merged with all four default slots, filling missing IDs locally. Empty/error returns all defaults. `cam-01` default claims phone RTSP/ONLINE while runtime DB says file. | **MIXED.** `App.tsx:46,107–114`; `services/api.ts:6–67,69–90`; `src/api/routers/cameras.py:41–46`; runtime GET and DB read. |
| Camera health bar | Online count, worker state, FPS, latency, drops | 3-second poll → `GET /cameras/health-summary` | **Yes.** Runtime: 4/4 workers running/STREAMING, positive FPS and latency, zero drops. | On failure, null response leaves old state with no stale-age indicator; initial camera state can say ONLINE before poll. | **MIXED.** `App.tsx:117–182`; `services/api.ts:193–227`; `cameras.py:83–137`; runtime GET. |
| Camera video cards | MJPEG image and telemetry canvas overlays | `<img>` → `/streams/{id}/live.mjpeg`; overlay from WS | Worker status was verified; browser frame content was not separately sampled. | Stream tries worker, configured file, then always shared sample video; it holds last valid frame up to 3 sec, then displays a generated placeholder. A “live” card can show prerecorded/cached footage. | **MIXED.** `CameraCard.tsx`; `src/api/routers/streams.py:22,25,100–108,115–177,205–219`; runtime registry/health. |
| Telemetry HUD / entity counters | FPS, latency, tracks, counts, threat | WebSocket → `App` state → `CameraWall`/`CameraCard` | Coordinator broadcast path exists; actual WS frame delivery was not runtime-observed. | State starts at zero; `CameraWall` has zero telemetry fallback. App handles `telemetry` frames but ignores heartbeat. Persons/vehicles are updated from WS counts; weapons/breaches are set by local simulation handlers, not frame counts. | **MIXED.** `App.tsx:80–105,284–377`; `CameraWall.tsx:23–29,65–150`; `pipeline_coordinator.py:593–629`; `streams.py:241–278`. |
| Alarm banner / status | Severity, camera, zone, track, description | WS `PERIMETER_ALERT` or local callbacks | Backend event path exists; WS runtime not observed. | Header test alarm, demo breach, red-box and weapon tests call local `triggerIntrusionAlarm`. Built-in fallback fabricates track, zone, description, FPS, latency. `open_incidents` increments only in React state; clear action resets local state. | **MIXED.** `App.tsx:388–458,479–535,624–628,711`; `TacticalCounterBar.tsx`. |
| Tactical counters | Persons, vehicles, weapons, breaches | Telemetry plus local handlers | Person/vehicle telemetry path exists; no separate count API. | Test buttons alter React state only and do not insert incidents. Local simulated weapons/breaches can coexist with backend counts. | **MIXED.** `App.tsx:319–330,479–535`; `TacticalCounterBar.tsx`. |
| Threat triage drawer | Incidents, severity, target, distance/speed, snapshot, radar blips | 4-second poll → `GET /incidents?limit=50` | **Yes for incident rows.** Runtime returned persisted SQLite rows. | Helper returns `[]` on failure. Mapper inserts camera/target/confidence/distance/speed defaults when fields missing, coerces P4 to P3. Radar blips are fixed positions/sample IDs. Action status updates optimistically before request result and is not rolled back on failure. | **MIXED.** `ThreatTriageDeck.tsx:69–103` plus radar markup; `services/api.ts:371–442`; `incidents.py:56–75`; runtime GET. |
| Tactical analytics modal | Incident total, sector rankings, temporal/guard/false alarm charts | `GET /analytics/tactical-summary` | **Yes, scope-limited.** Runtime response was computed from DB rows. SQLite had 23,858 incidents; endpoint reports 2,000. | On fetch failure modal loads a plausible synthetic report (42 incidents, index 94.5) without a demo label. Backend engine also requests only 2,000 newest incidents, so “total” is capped. Guard metrics rely on audit/in-memory state; runtime showed 18 dispatches and zero latency. | **MIXED.** `TacticalAnalyticsModal.tsx:34–255`; `services/api.ts:339–347`; `analytics.py:56–60`; `vulnerability_analytics.py:522–529`; runtime GET and DB query. |
| Perimeter GIS map | Facility outline, zones, tripwires, cameras/FOV, moving tracks | Geometry is React constants; 1.5-second poll → `GET /gis/tracks` | Runtime track response was `[]`. Backend layout endpoint was not called by UI. | Map geometry is hardcoded; status falls back to ONLINE. Fetch errors become `[]`. GIS backend returns no tracks when none projected; a test-only fixture exists under `PYTEST_CURRENT_TEST`. | **MIXED.** `PerimeterGISMap.tsx:106–257,263–280,568`; `services/api.ts:444–457`; `gis.py:39–44,63–91`; runtime GET. |
| Radio communications / duty roster | Team names/callsigns/status, dispatches | Poll `/agents/duty-roster`, `/agents/dispatches`; manual POST `/agents/dispatch-manual` | Runtime roster GET returned 3 teams. | Endpoint response is initialized from `DEFAULT_DUTY_ROSTER`; dispatch/AAR collections are memory-only and reset on process restart. Manual route explicitly simulates a drill with fixed track/zone/dwell values. Empty failed polls leave old state because UI only replaces with nonempty values. | **MOCKED / STALE.** `TacticalRadioCommsBar.tsx:42–99`; `services/api.ts:526–570`; `agents.py:24–68`; `tactical_soc_agent.py:90–137,226–234`; runtime GET. |
| SafeCity telemetry ticker | Neural engine, security, throughput, GPS, suppression/comms | Inline literals | No backend path | Fixed figures, including 100% secure and anti-false-alarm values. | **HARDCODED.** `SafeCityTelemetryTicker.tsx:1–43`. |
| Seismic sensor bar | Waveform and sensitivity/pressure/rate | Canvas animation from props | No sensor source/API | Waveform uses `Math.random()` and sine wave; numeric readings/status are fixed text. Breach prop merely changes visual waveform. | **MOCKED.** `SeismicSensorBar.tsx:22–92,108–146`. |
| Target dossier / tactical labels | Target IDs, confidence, ETA, weapon, canned action text | Local React state/constants | No dossier fetch path found | Default target TRK-019; fixed precision/ETA and canned dispatch prose. Separate from incident record opened through triage. | **HARDCODED / MIXED.** `App.tsx:65–69,717–726`; `TargetDossierModal.tsx`; triage radar markup. |
| Source configuration modal | Camera URL/name/location/type, probe and save | `/cameras/probe-url`, PATCH/POST camera, start | DB-backed endpoints by code; not exercised. | Save attempts start but ignores start errors, so metadata can persist even if capture does not start. | **UNVERIFIED runtime.** `SourceConfigModal.tsx`; `services/api.ts:133–190`; `cameras.py:48–80,149–167`. |
| Guard debrief/AAR | Resolution and generated report | POST `/agents/debrief`, in-memory agent response | Route exists; not exercised. | Request defaults contain canned action/notes; report stored in process memory. | **MIXED / UNVERIFIED.** `services/api.ts:573–606`; `agents.py:123–164`; `tactical_soc_agent.py`. |
| Streamlit live monitor | Frames, detections, tracks, zones, events, alerts, evidence, metrics | Session state → in-process `PipelineService` → source, detector, tracker, zones, event/alert engines | Code path reviewed; dashboard not opened. | Default source is local recorded video; user can choose webcam/RTSP. State is Streamlit session state; processing loop reruns. Independent from React state. | **UNVERIFIED runtime / real CV path by code.** `dashboard/app.py:53–61,100–137,276–321,401+`; `pipeline_service.py`; `dashboard_state.py:74–75`; `settings.yaml:45,109–110`. |

## Endpoint and database verification

GET-only calls were made against the already-running service at `localhost:8001`. No POST/PATCH/DELETE/probe/start/stop or database mutation was performed.

| Check | Observed result | Interpretation |
|---|---|---|
| `GET /api/v1/cameras?enabled_only=false` | HTTP 200, four records; all `source_type=file`; `cam-01` points to unknown-test video, remaining records to sample video. | Current API returns registry data matching local SQLite. Does not establish physical camera capture. |
| Read-only SQLite | 4 cameras, 4 zones, 2 tripwires, 23,858 incidents, 0 camera-health-log rows. Latest incidents are persisted `OBJECT_PRESENT_TOO_LONG` rows for tracks from `cam-01`. | Establishes local DB content, not data provenance. Health shown by UI comes from active worker telemetry, not health history rows. |
| `GET /api/v1/cameras/health-summary` | Four online/running workers; STREAMING; positive FPS/latency; 0 drops. | Workers are active in the local service. Their registry sources are files, not RTSP. |
| `GET /api/v1/incidents?limit=3` | HTTP 200, structured rows with IDs, event types, timestamps, camera/track/object/status, snapshot paths/details. | Confirms persisted incident response; DB presence does not prove real-world scene origin. |
| `GET /api/v1/analytics/tactical-summary` | HTTP 200, total=2,000, active=282, P0=182, 100 risk scores for all sectors, 18 dispatches with zero latency. | Computed response, not a static route body. It uses capped incident input; active/risk/latency semantics should be quality-checked before operational reliance. |
| `GET /api/v1/gis/tracks` | HTTP 200, `[]`. | No live GIS tracks were served at audit time. |
| `GET /api/v1/agents/duty-roster` | Three team records. | API works, but content is from in-memory defaults, not external roster/DB. |
| WebSocket | No client connection/message capture performed. | Handshake, cadence, reconnect, and rendered update are unverified. Static code emits heartbeat and coordinator broadcasts. |
| Browser Network/console | Not inspected. | No claims about frontend browser traffic, CORS console, or viewport rendering. No service worker/localStorage/sessionStorage cache code was found in source search. |

Current registered sources are local video assets in `recordings/input`. Runtime timestamps and record volume warrant treating the DB as development/validation-like until its provenance is confirmed; that is an evidence-based caution, not proof every record is fabricated. Source secrets are not reproduced here.

## Data pipeline diagram

```mermaid
flowchart LR
  subgraph React[React / Vite console]
    C[CameraWall / CameraCard]
    H[ThreatTriageDeck]
    A[TacticalAnalyticsModal]
    G[PerimeterGISMap]
    R[TacticalRadioCommsBar]
    F[Decorative ticker / seismic / test controls]
    S[frontend/src/services/api.ts]
    L[React local state and fixtures]
  end
  subgraph API[FastAPI /api/v1]
    CR[Camera routes]
    IR[Incident routes]
    AR[Analytics routes]
    GR[GIS tracks route]
    TR[Agent routes]
    SR[MJPEG + WebSocket routes]
    PC[PipelineCoordinator / camera workers]
  end
  DB[(SQLite data/perimeter.db)]
  MEDIA[(Local MP4 sources)]
  MEM[In-memory default roster / dispatch history]
  C --> S -->|GET cameras, health| CR --> DB
  C -->|MJPEG image| SR --> PC
  PC -->|capture/CV| MEDIA
  PC -->|incident persistence| DB
  PC -->|telemetry broadcasts| SR
  SR -.->|telemetry frames; runtime unverified| S
  S -->|GET incidents| IR --> DB --> H
  S -->|GET tactical summary| AR --> DB --> A
  S -->|GET GIS tracks; observed empty| GR --> PC --> G
  S -->|GET roster/dispatches| TR --> MEM --> R
  R -->|manual drill POST| TR
  L -->|camera defaults, demo analytics, local alarms| C
  L --> H
  L --> A
  L --> G
  L --> F
  F -.->|fixed values / generated waveform| L
  SR -->|sample fallback / held frame / placeholder| C
```

The camera, incident, and analytics REST paths were runtime-verified. The WS frame path is code-backed only. GIS tracks were empty. The mapped facility geometry and decorative sensor values are local UI sources. Runtime capture registry showed local files; frame-by-frame imagery was not independently inspected.

## Prioritized issue register

| Priority | Issue | Root cause / conflict stage | Affected components | Evidence | Recommended fix |
|---|---|---|---|---|---|
| **Critical** | Analytics can present synthetic data as genuine when API unavailable | Client returns null → modal silently installs plausible full fixture without demo label. | Analytics modal and charts | `TacticalAnalyticsModal.tsx:36–...`, fallback begins line 41; `api.ts:339–347`. | Render explicit unavailable state; allow fixture only in visibly labeled demo mode. |
| **High** | Camera wall can show wrong identity/config or ONLINE after API failure/partial registration | Initial React defaults and merge logic make default slots non-authoritative; errors/empty return all defaults. | Camera wall, health bar, stream source | `services/api.ts:6–67,69–90`; `App.tsx:46,107–114`; runtime records are file sources. | Make API list authoritative; expose loading/error/empty; isolate demo cameras and show actual source type/status. |
| **High** | “Live” video can actually be sample or cached footage | Worker/file failure → sample loop; previous frame held up to 3 sec before placeholder. | Camera cards | `streams.py:115–177`; runtime source registry says `file`. | Expose stream source and freshness; prevent silent sample fallback in operational mode. |
| **High** | CV data may be mistaken for physical-camera detections | Active inputs are local MP4 even though a default camera label implies mobile RTSP. | Streams, telemetry, incidents, analytics | Runtime camera/health responses and local media files. | Confirm deployment registry and validate actual physical RTSP source; label recorded/demo input. |
| **High** | Analytics summary is capped at newest 2,000 rows | Summary engine explicitly queries `list_incidents(limit=2000)`; SQLite has 23,858 rows. | Analytics API/modal | `vulnerability_analytics.py:522–529`; runtime API vs read-only DB counts. | Aggregate across full filtered dataset or label explicit window/sample; separate exact count from sample. |
| **High** | GIS looks operational but geometry is hardcoded and no tracks appeared | Client does not call `/gis/layout`; live `/gis/tracks` is empty at runtime. | GIS map | `PerimeterGISMap.tsx:106–257,263–280`; `gis.py:39–44,63–91`; runtime `[]`. | Load geometry from backend/config or label illustrative; remove ONLINE default; validate projected track flow. |
| **Medium** | Roster/dispatch values presented as live backend data are not persistent/external | FastAPI returns `DEFAULT_DUTY_ROSTER`; histories live in memory; manual endpoint is a simulated drill. | Radio panel, agent state | `tactical_soc_agent.py:90–137,226–234`; `agents.py:24–68`. | Connect authoritative persistence or label subsystem simulation and process lifetime. |
| **Medium** | Test alarms change UI but do not create incidents | Local callback mutates React state; no incident write call. | Alarm/counters/status | `App.tsx:388–458,479–535`; `TacticalCounterBar.tsx`. | Separate demo mode and prevent simulated events from appearing as persisted incidents. |
| **Medium** | Camera/roster state can silently be stale | Failed health requests retain old state; radio replaces only with nonempty responses; no last-updated marker. | Health/radio panels | `App.tsx:121–173`; `TacticalRadioCommsBar.tsx:78–85`; catch logic in API helpers. | Show error, stale age, and empty response distinctly. |
| **Medium** | Triage presents measurements/IDs not supplied by an incident | Mapper inserts confidence, distance, speed, camera, and target defaults; P4 becomes P3; status is optimistic. | Triage rows and actions | `ThreatTriageDeck.tsx:69–103`; `api.ts:371–442`. | Preserve unknown fields, label estimates, preserve taxonomy, commit status only on server success/refetch. |
| **Low** | Decorative sensor/ticker values labeled as telemetry | Inline literals and `Math.random()` canvas have no data source. | Ticker/seismic | `SafeCityTelemetryTicker.tsx:1–43`; `SeismicSensorBar.tsx:22–92,108–146`. | Label decorative/demo or connect real sensors. |
| **Low** | Health route overstates database readiness | `/analytics/health` hardcodes `database_connected=True`. | Health API consumers | `src/api/routers/analytics.py:41–53`. | Perform a DB check and report degraded state on failure. |

**Primary root cause:** no consistent data-provenance boundary in the product. Real persisted rows, CV output over demo media, static API defaults, in-memory agent data, stream fallbacks, and simulated UI state share one visual language. Client fallback design and incomplete aggregation are secondary causes.

## Real-time handshake and state synchronization

- `App.tsx` opens a WebSocket through `createWebSocket()` and updates `ws_connected` on open/close. The route sends an initial and periodic `TELEMETRY_HEARTBEAT`; coordinator code assembles telemetry and calls `ws_manager.broadcast_json` (`pipeline_coordinator.py:593–629`).
- React handles `telemetry`, `PERIMETER_ALERT`, `AGENT_WIRELESS_DISPATCH`, and `AGENT_DEBRIEF_COMPLETED`; it does not handle heartbeat or `TEAM_STATUS_UPDATED`. Socket open therefore does not prove useful messages are arriving or being rendered. The WebSocket was not runtime-observed and no reconnect loop is visible. App effect depends on `autoFocusEnabled`, recreating socket when toggled (`App.tsx:284–379`).
- Poll periods: camera health 3 sec, incidents 4 sec, GIS tracks 1.5 sec, roster/dispatch 5 sec. GET helpers swallow many exceptions into null/empty arrays; empty and failure states are not consistent across widgets.
- Alarm state is separate from persisted incidents. Local `triggerIntrusionAlarm()` alters React state and focus; test breach/weapon/vehicle handlers do not write incidents. Some other UI actions do call backend write routes.
- No service-worker, localStorage/sessionStorage cache, React Query/SWR, or Redux path was found in source. Stream-level frame cache and retained React state do exist.

## Exact pipeline conflict locations

1. **Camera identity/fallback:** API response → `fetchCameras()` merges default slots / returns defaults on empty or error → wall renders them (`services/api.ts:69–90`; `App.tsx:46,107–114`).
2. **Video provenance:** stream request → worker/configured file → shared sample fallback → last valid frame held for 3 sec (`src/api/routers/streams.py:115–177`).
3. **Analytics fallback:** request failure → helper returns null → modal replaces it with synthetic report (`services/api.ts:339–347`; `TacticalAnalyticsModal.tsx:34–255`).
4. **Analytics completeness:** summary engine reads only 2,000 incidents and calls that total (`analytics.py:56–60`; `vulnerability_analytics.py:522–529`; runtime count comparison).
5. **GIS:** static local layers render; `/gis/layout` is unused and `/gis/tracks` was empty (`PerimeterGISMap.tsx:106–257,263–280`; `gis.py`; runtime GET).
6. **Alarm persistence:** test callback → local React state only → banner changes without Incident POST/DB row (`App.tsx:479–535`).
7. **Roster provenance:** GET succeeds → FastAPI returns Python `DEFAULT_DUTY_ROSTER` and in-memory state (`agents.py:24–38`; `tactical_soc_agent.py:90–137`).
8. **Sensor provenance:** render code uses literals and randomized canvas; no API call (`SafeCityTelemetryTicker.tsx`, `SeismicSensorBar.tsx`).

## Tests, limitations, and manual verification

**Performed:** file inventory; source/config searches; inspection of React components, API client, mounted routers, camera manager, stream generator, coordinator, SQLite manager/seeder/models, analytics engine, tactical agent, and Streamlit path. Read-only SQLite `mode=ro` queries and GET-only HTTP calls to cameras, health summary, incidents, tactical summary, GIS tracks, and duty roster. No writes or application-code modifications.

**Results:** API reachable; camera and incident API records are backed by local DB/service; four workers report streaming from file-backed camera entries; GIS track endpoint is empty; analytics summary uses 2,000 rows while DB contains 23,858; roster response is backed by in-memory defaults.

**Not performed:** Python test suite, frontend build, browser Network/console inspection, WebSocket client capture, frame-source comparison, physical camera validation, external/production DB comparison, or test record insertion. Historical screenshots/reports were not treated as proof of the current run.

**Limitations:** Local runtime/DB may be development or validation environment. Data origin for all 23,858 incident rows is not conclusively knowable from source. Persisted rows and active workers are verified, but not the real-world provenance of every observation. Source secrets are intentionally omitted.

## Recommended remediation sequence

1. Make source provenance visible: demo file, physical stream, cached frame, synthetic fixture, persisted event, and unavailable data; remove false ONLINE defaults.
2. Remove silent analytics fallback; show explicit unavailable state or opt-in labeled demo data. Correct the 2,000-row limit/total semantics before using dashboard totals.
3. Make camera registry authoritative and display actual source type/status; distinguish loading, empty, error, and demo configuration.
4. Gate sample/cached-frame fallback in operational mode and show source/freshness in the UI.
5. Put simulated alarms and decorative sensors in a visibly separate demo mode; do not imply local test state is a persisted incident.
6. Load GIS geometry from backend/config and validate projected-track updates; current track list was empty.
7. Persist agent roster/dispatch state or label it simulation; consume relevant WS broadcasts and show stale/error age.
8. Acceptance-check in target environment: browser Network/console, WS payload-to-render, frame source/freshness, DB-row-to-UI, and physical camera.

## Direct answers

- **Is the frontend actually receiving data from the backend?** Yes. GET checks verified camera registry/health, SQLite incidents, and DB-derived analytics. React browser rendering and WS message delivery were not runtime-inspected. Current capture sources are local MP4 files, not verified physical RTSP.
- **Which components display verified backend data?** Camera metadata and worker health (with merge/default caveats); incident rows (with mapper defaults); analytics on success (capped to newest 2,000); roster API responses (but sourced from hardcoded/in-memory Python defaults). GIS track list returned empty.
- **Which components still display dummy/mock/fallback/stale data?** Analytics on failure; camera defaults; sample/cached stream frames; locally simulated alarms, weapons, vehicles, breaches; hardcoded GIS geometry and status defaults; in-memory roster/dispatch drills; fixed ticker figures; randomized seismic waveform and fixed readings; radar/dossier IDs and labels; retained old health/roster values after failures.
- **If API handshake works, why is dummy data still visible?** Some widgets bypass APIs; some API routes expose static/in-memory defaults; some components combine response fields with local defaults; and error/empty paths substitute synthetic analytics, camera slots, sample video, cache, or retained state. Transport success only proves connectivity.
- **At which stage do conflicts occur?** Camera result merge/fallback; stream worker-to-sample/cache chain; client catch-to-analytics-fixture; capped DB query; GIS constants instead of `/layout`; local alarm callback without persistence; API roster backed by in-memory constant; sensor rendering without a data request.
- **What must be fixed first?** Remove unlabeled synthetic analytics and misleading fallback states; make camera source and stream provenance explicit and prevent sample/cache footage from masquerading as operational feed. Correct the analytics cap before relying on totals, and isolate demo controls in a clearly labeled mode.
