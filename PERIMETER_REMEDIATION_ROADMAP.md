# Perimeter Awareness — Remediation Roadmap

**Prepared:** 2026-10-02 (Asia/Karachi)  
**Phase:** 1 baseline and planning, with R0-01 test isolation implemented.  
**Workspace:** `D:\Faiz\SMIT\compare\perimeter-awareness`  
**Branch:** `master`

## 1. Baseline and preservation notes

The working tree was already substantially modified before this roadmap was created. `git status` showed tracked changes across settings/configuration, Streamlit, CV pipeline, tests, and requirements, and numerous untracked additions including the React frontend, API, camera and storage services, local SQLite database, audit report, validation artifacts, and scripts. The prior audit report is itself untracked in this tree. These changes are treated as existing user work. Nothing was reset, staged, or reverted. This roadmap is the only new source-level planning artifact from this task.

### Current baseline results

| Area | Baseline evidence and result | Confidence / limit |
|---|---|---|
| Frontend build and TypeScript | `npm.cmd run build` in `frontend/` — **PASS**, `tsc -b` and Vite production build completed; Vite transformed 1,940 modules. | Local build only; no browser rendering or deployment build tested. |
| Backend unit tests, safe subset | `.venv\Scripts\python.exe -m pytest tests\test_events.py tests\test_tripwire.py -q` — **28 passed**. `... pytest tests\test_alerts.py tests\test_analytics.py -q` — **30 passed**. `... pytest tests\test_camera_wall.py tests\test_dashboard_ux.py -q` — **17 passed**. Total **75 passed** in three isolated invocations. | These are targeted suites, not the full backend suite. |
| Broader selected test attempt | Running the same five-module group together did not return within the observation window and spawned high-resource Python child processes. The processes attributable by launch time to that attempt were stopped. The individual suites listed above were then run separately and passed. | Combined invocation result is **inconclusive/interrupted**, not a test failure or pass. No claim is made that all tests pass. |
| API HTTP health | At the end of baseline collection, `curl http://localhost:8001/api/v1/analytics/health` failed to connect; no listener was present on port 8001. The Python process that had existed earlier remained listed, but port 8001 had no listener. | **Unavailable at final check.** The listener disappeared after the grouped test attempt; a causal relationship cannot be ruled out from available process evidence. No restart was attempted. Earlier audit-turn GETs are historical only. |
| WebSocket | In this phase, a read-only WebSocket connection to the local endpoint received `TELEMETRY_HEARTBEAT` listing four camera IDs and replied `pong` to `ping`. | Establishes handshake and heartbeat/ping handling at that moment. No telemetry frame delivery-to-UI was verified. The server later became unreachable at final check. |
| SQLite schema/data | Opened `data/perimeter.db` read-only. Counts at final query: 4 cameras, 4 zones, 2 tripwires, 23,963 incidents, 0 `camera_health_logs`. Camera registry rows all have `source_type=file`, status `ONLINE`, enabled. | Local DB only. Counts are time-sensitive; incident count changed from the earlier audit’s 23,858, so record count should be captured with timestamp in future checks. DB row provenance is unverified. |
| Camera and frame provenance | Current database registry is file-backed; repository contains sample and unknown-test MP4s. Earlier audit-turn worker health showed `STREAMING`, but the current API is unavailable so worker state could not be reconfirmed. | Local file-source evidence is verified. Current worker/device state and physical camera are unverified. |
| Existing source findings | Spot-checked previous report findings remain in current files: camera list fallback/merge, analytics synthetic fallback and 2,000-row read, in-memory agent roster, static GIS geometry, sample/cache stream fallback, local alarm tests, randomized/fixed sensor UI. | Static-code findings; verify again before each task because the working tree is changing. |
| Dependencies and commands | `frontend/package.json`: `npm run dev`, `npm run build`, `npm run preview`; no frontend test script. `requirements.txt` includes pytest and backend runtime deps. No deployment manifest was found in root inventory. | Runtime service is not running at final check. `uvicorn src.api.main:app --host 127.0.0.1 --port 8001` is the apparent local backend command; Streamlit launch documented in `dashboard/README.md`. |

### Baseline test safety boundary

The full test suite was deliberately not run. Static test review found `TestClient` tests that start the FastAPI lifespan; lifespan initializes the configured database and seeds zone/tripwire data. Other tests generate files under repository `outputs/`, and webcam/RTSP/physical validation tests may probe real devices or streams. The current local DB and output tree are uncommitted user data. Until tests use an explicitly injected temporary database and isolated output directory, run only reviewed safe subsets. The 75 passing tests above did not invoke the API lifespan, mutate the project database, or target camera hardware. The grouped-test child processes were stopped after prolonged high resource use; afterward, the API listener was absent. Although its parent process remained, available evidence does not establish whether the service listener shared that process tree, so the test attempt's effect on runtime cannot be ruled out.

### Runtime/security blockers

- The API was not reachable at the end of baseline capture. API-backed UI acceptance work needs an approved local service session or a test client configured against an isolated temporary DB.
- Static inspection found camera credential-like userinfo embedded in source/configuration. Values are intentionally omitted. Before any external/stakeholder distribution, identify exposure scope and rotate the affected camera credential through the device owner; rotation is an external device action and is not part of Phase 1.
- No physical device or sensor verification is claimed. Current camera registry records are files. “Streaming” for a file source only proves file capture, not physical camera readiness.

## 2. Verified root causes and dependencies

1. **Data provenance is not modeled end-to-end.** The React UI has defaults and fallback fixtures; stream responses do not consistently identify frame source/freshness; API errors often collapse to null/empty; local tests can resemble alarms. This is the common cause behind misleading camera, stream, alarm, and widget presentation.
2. **Camera source of truth diverges.** `frontend/src/services/api.ts` merges API results with `DEFAULT_CAMERAS` and uses them when the API is empty/unavailable. Current SQLite camera rows are all file sources, while local UI defaults contain an RTSP-labeled slot.
3. **Analytics failure and completeness semantics are unsafe.** `TacticalAnalyticsModal` substitutes a realistic-looking fixture after a failed request. Backend summary code uses only the newest 2,000 incidents while labeling its derived count `total_incidents`; local DB currently contains 23,963 rows.
4. **Video source fallback obscures the feed.** MJPEG code can move from camera worker/configured source to shared sample footage and held frames without a reliable explicit provenance/freshness contract at the UI.
5. **Operational-looking data is partly local or in memory.** GIS reference geometry, test alarms, ticker/seismic values, roster and dispatch history do not share the SQLite incident persistence model. Some are deliberate demos but are not consistently identified as such.
6. **Runtime/test boundary is unclear.** API unavailability is not represented in UI as a unified state, test startup can initialize/seed shared DB, and live-device suites coexist with isolated tests. An injectable test app and isolated output paths should precede broad API regression runs.
7. **Security/deployment needs a dedicated gate.** Camera credential-like values occur in source/config. CORS is broad; API and WebSocket wiring found no auth layer. Deployment mode, allowed origins, secret storage, authorization, and operational/demo controls need an explicit review before any stakeholder or external network exposure.

## 3. Phased remediation task list

Tasks are intentionally small and ordered by dependencies. Each is a separate review point. This roadmap does not authorize implementation, database/schema changes, device actions, deployment, or secret rotation.

### Phase 0 — Reproducible baseline and test isolation

#### R0-01 — Make test app and data outputs isolated

- **Problem/evidence:** Some TestClient tests enter API lifespan, which initializes the configured DB and may seed zones/tripwires; other tests write repository outputs or use camera/media sources. The full suite was not safe to run as one baseline.
- **Root cause/files:** `src/api/main.py` lifespan/global manager wiring; API tests including `tests/test_api.py`, `tests/test_investigation.py`, `tests/test_perimeter_map.py`, `tests/test_vulnerability_analytics.py`; output-writing tests including `tests/test_zones.py`, `tests/test_detection.py`; live validation suites.
- **Solution:** Introduce app/manager dependency injection for tests and a test fixture that uses a temporary SQLite DB and temporary output/media paths. Categorize pure unit, isolated API, file-video integration, and physical-device tests; make physical validation opt-in.
- **Dependencies:** None. Must precede broad backend suite claims and write-based acceptance tests.
- **Risk/regression:** Lifespan behavior may diverge between test and production; test fixtures may leak into module globals. Verify restore/cleanup even on failure.
- **Acceptance:** Tests cannot initialize, seed, truncate, or write the configured runtime DB/output directories. Device tests are excluded unless explicitly selected.
- **Verification:** Run test-isolation tests; hash/query the real DB before and after isolated suite; inspect generated file paths.
- **Result (2026-10-02):** Added `create_app(database=..., start_background_services=...)`, lazy initialization for the configured global database, per-test SQLite/API fixtures, route-service binding/restoration, an autouse guard that fails any test opening the configured runtime DB, and `tmp_path` outputs for video/image/report integration tests. The Streamlit investigation workspace now accepts an injected `IncidentService`. Added `pytest.ini` with `testpaths=tests`, keeping the manual RTSP diagnostic in `scripts/` out of default test discovery. The `physical` marker is registered and skips marked tests unless `RUN_PHYSICAL_TESTS=1`; current camera tests are mocked and the tactical validator uses a sample file.
- **Verification:** `.venv\Scripts\python.exe -m pytest -q --tb=short` — **317 passed**, one existing Starlette/httpx deprecation warning. An initial unconfigured discovery also collected `scripts/test_mobile_stream.py` and failed because its `stream_url` argument is for manual use; setting `testpaths=tests` excluded this diagnostic, and the default suite passed on rerun. The configured DB was read-only queried before and after; its counts changed from 4/4/2/24,021 to 4/4/2/24,055 incidents during this work, and the file remained locked so a stable post-run hash could not be captured. The full-suite autouse guard passed, proving the tests did not use the configured manager; count/hash differences are therefore recorded as concurrent external DB activity and are not attributed to this test run. No test targeted a physical device.
- **Done:** The default backend pytest command discovers only the test suite and passes with configured-DB access blocked; API tests use injected temporary databases with background services off by default; output-producing tests target pytest-managed temporary directories; no physical-device test runs by default.

#### R0-02 — Record reproducible environment and baseline command set

- **Problem/evidence:** At initial planning capture, frontend build and 75 targeted tests passed, the API was unavailable, and a prior WS heartbeat/ping had succeeded; commands, versions, source identity, and result timestamps were not gathered in one runbook.
- **Root cause/files:** No single baseline/health script or documented distinction between local file demo and device validation.
- **Solution:** After R0-01, publish commands for frontend build, isolated backend tests, local API health, DB read-only metrics, WebSocket heartbeat, and file-source integration checks. Capture versions and timestamps without logging secrets.
- **Dependencies:** R0-01 for broad test commands.
- **Risk/regression:** Health scripts can accidentally issue writes or expose paths/secrets; require GET/read-only behavior and redaction.
- **Acceptance:** A new engineer can run commands from a clean shell and distinguish build, isolated test, local runtime, and device evidence.
- **Verification:** Execute documented commands in a controlled local environment.
- **Result (2026-10-02):** Added [PERIMETER_BASELINE_RUNBOOK.md](PERIMETER_BASELINE_RUNBOOK.md) with environment version capture, frontend build, isolated full test suite, read-only API/DB/WebSocket checks, recorded-file video checks, and the physical-device boundary.
- **Verification:** Frontend `npm.cmd run build` passed (TypeScript and Vite, 1,940 modules); `.venv\Scripts\python.exe -m pytest -q --tb=short` passed **317 tests**; read-only file-source metadata/EOF checks passed **2 tests**. Python 3.11.9, Node 24.15.0, npm 11.7.0, FastAPI 0.141.1, pytest 9.1.1, PyTorch 2.6.0+cu124, OpenCV 5.0.0, Vite 5.4.21. At 2026-10-02 04:30 UTC the existing local API health GET returned OPERATIONAL (4 active workers, GPU available; `database_connected` is hard-coded), camera/metrics/GIS GETs succeeded, and WebSocket heartbeat/ping-pong passed. A read-only DB snapshot at 04:31 UTC counted 4 cameras, 4 zones, 2 tripwires, 24,278 incidents, and 0 camera health logs; all registered cameras were enabled file sources. The API was already running; no service was started and no physical device was contacted.
- **Done:** The runbook records commands, observed results, timestamps, source identity, and unavailable/physical verification limits. DB counts and hashes are explicitly point-in-time because another process continues to write incidents.

### Phase 1 — Shared data state and camera provenance

#### CAM-01 — Make camera registry authoritative and states truthful

- **Problem/evidence:** `services/api.ts` merges static slots into partial API lists and returns defaults on empty/error; `App` initializes defaults including online labels. Current local DB records are all `file` sources.
- **Root cause/files:** `frontend/src/services/api.ts` (`DEFAULT_CAMERAS`, `fetchCameras`); `frontend/src/App.tsx` initial fetch/state; camera registry/health endpoints in `src/api/routers/cameras.py`.
- **Solution:** Add explicit loading/empty/error/success state; render returned registry exactly; expose source type and a defined status rule; make demo cameras an explicit, visibly labeled choice. Avoid inventing camera rows after failed/empty fetch.
- **Dependencies:** R0-01 for deterministic API tests; shared state convention may be implemented in parallel only if scoped.
- **Risk/regression:** Existing operators may rely on four visual slots; preserve wall layout without fabricating camera entries. Compatibility of status names must be tested.
- **Acceptance:** Empty DB yields honest empty state; API outage never yields apparent operational cameras; file-backed camera is labeled as file/demo; worker/device health is not inferred from registry existence.
- **Verification:** UI/component tests for loading/empty/error/partial/success; isolated API tests; manual browser check with API reachable/unreachable.
- **Result (2026-10-02):** Removed startup/default camera rows and the embedded RTSP credential from the frontend fixture. The UI now renders only API registry records, with distinct loading, empty, and unavailable states plus retry. A sample layout is user-selected and labeled DEMO; its offline placeholders have no registered stream or operational actions. Registered sources are labeled on the camera card and health list. Registry status initializes to STANDBY; ONLINE is granted only by a fresh health response where the worker is running and reports STREAMING. Health loss demotes online cards to STANDBY and marks the health snapshot stale/unavailable.
- **Verification:** `cd frontend; npm.cmd run build` passed (`tsc -b`, Vite production build; 1,940 modules). An Edge headless DOM smoke check against the isolated API rendered four registered file cameras as non-operational (`0/4 ONLINE`; zero workers reporting `STREAMING`). Empty-registry and API-outage UI states remain unverified; the host's interactive browser automation surface is unavailable and no UI test runner is configured in `frontend/package.json`.
- **Done:** Every card has a real registry ID, source label, status definition, and last health update or a truthful non-operational state.

#### DATA-01 — Establish shared loading/error/empty/stale conventions

- **Problem/evidence:** GET helpers collapse failures into null/empty arrays; pollers differ on clearing vs retaining prior state, with no stale age.
- **Root cause/files:** `frontend/src/services/api.ts`; state/polling in `App.tsx`, `ThreatTriageDeck.tsx`, `PerimeterGISMap.tsx`, `TacticalRadioCommsBar.tsx`, `TacticalAnalyticsModal.tsx`.
- **Solution:** Define typed request outcomes and a small shared state pattern with timestamps, request errors, and stale semantics. Keep last known data only when marked stale and intended.
- **Dependencies:** R0-01. Coordinate CAM-01 and Analytics implementation to avoid duplicate patterns.
- **Risk/regression:** Overabstracting component state can add complexity; maintain straightforward UI behavior and accessible labels.
- **Acceptance:** No component confuses API failure with genuine empty data; recovery updates state; stale values are visibly identified.
- **Verification:** Unit tests for success, empty, timeout/error, stale retention, and recovery; component tests.
- **Result (2026-10-02):** Added typed `ApiOutcome<T>` GET results with response timestamps and explicit request errors, plus shared `RemoteDataState<T>` transitions for loading, success, empty, error, and stale-with-last-good-data. Applied these to camera registry/health, incident triage, GIS tracks, analytics, duty roster, and dispatch history. A valid empty response now clears the prior list; failures preserve prior values only as visibly stale. Removed Tactical Analytics' silent synthetic fallback and added retry/error/empty notices to the poll-driven panels.
- **Verification:** `cd frontend; npm.cmd run test:remote-state` — **5 passed** for success, empty, initial error, stale retention, and recovery. `npm.cmd run build` passed (`tsc -b`, Vite; 1,941 modules). Edge headless DOM smoke against the local API rendered four registered cameras with file-source labels and health-derived states. Component interaction tests for empty/error/recovery remain unverified; no component test runner is configured.
- **Done:** All important poll-driven React panels use documented state meanings.

#### VID-01 — Specify stream source, freshness, and failure behavior

- **Problem/evidence:** MJPEG generator can use registered worker, configured file, shared sample file, cached frame, then synthetic placeholder; client has no source/freshness marker.
- **Root cause/files:** `src/api/routers/streams.py`; `src/cameras/camera_manager.py`; `src/input/threaded_capture.py`; `frontend/src/components/CameraCard.tsx`.
- **Solution:** Define stream modes and response metadata/status mechanism; make sample video available only in explicit demo mode; expose frame timestamp/source/age and errors; visibly mark stale or unavailable content. Preserve intentional demo operation.
- **Dependencies:** CAM-01, R0-01. Requires a backward-compatible decision for MJPEG metadata/health response.
- **Risk/regression:** Streaming response protocol and CPU load; ensure clients close workers cleanly and stale cache does not persist beyond policy.
- **Acceptance:** Sample/cache cannot appear as verified physical live feed; stale frames visibly differ; no-frame path is explicit; source error is observable.
- **Verification:** Isolated generator tests for physical/file/demo/error/cache expiration; file-backed integration test; separately scheduled physical device verification.
- **Done:** Frame provenance/freshness is observable in API/UI and verified across each supported source mode.

### Phase 2 — Analytics and incident consistency

#### ANA-01 — Remove silent analytics fixtures and correct aggregation semantics

- **Problem/evidence:** Modal substitutes plausible synthetic values when fetch fails. Backend engine reads 2,000 records while response calls result `total_incidents`; DB currently has 23,963 rows.
- **Root cause/files:** `frontend/src/services/api.ts`; `TacticalAnalyticsModal.tsx`; `src/api/routers/analytics.py`; `src/analytics/vulnerability_analytics.py`; `src/storage/db_manager.py`.
- **Solution:** Add truthful loading/empty/error/partial states; retain fixtures only behind explicit demo mode. Separate exact filtered total from aggregation input count/window; reconcile SQL aggregates and document timezone/window/duplicate policy.
- **Dependencies:** R0-01, DATA-01. Coordinate API schema compatibility before changing response fields.
- **Risk/regression:** Full-table aggregation may become expensive; add indexes/query aggregation rather than unbounded Python materialization as evidence warrants.
- **Acceptance:** API failure cannot produce operational-looking fixture; totals reconcile with database query for empty, small, and >2,000 rows; any sample/window is explicit.
- **Verification:** Isolated tests for empty, >2,000, malformed fields, duplicates, failure, and reconciliation; compare read-only SQL and API result.
- **Done:** Each displayed KPI/chart has documented source, population, filter, and failure state; no silent fake analytics.

#### INC-01 — Reconcile local alarms with persisted incident lifecycle

- **Problem/evidence:** React test handlers alter alarm/counter state without incident creation; other flows call incident verify/dispatch/resolve routes. Local alarm count is not DB count.
- **Root cause/files:** `frontend/src/App.tsx`; `TacticalCounterBar.tsx`; `src/api/routers/incidents.py`; `src/incidents/incident_service.py`; pipeline coordinator.
- **Solution:** Keep demo triggers in isolated labeled UI state; define backend incident creation ownership for real detections; acknowledge only after persisted write succeeds; define idempotency and reconciliation after refresh.
- **Dependencies:** R0-01, DATA-01, VID-01 for event provenance.
- **Risk/regression:** Duplicate incidents and changed event semantics; never seed real DB or fabricate data for the demo.
- **Acceptance:** Local visual demo cannot imply DB persistence; write failure is visible; successful isolated event reappears after refresh from test DB; duplicate delivery does not create duplicate incidents under chosen key policy.
- **Verification:** Isolated API/service tests and DB read-back; UI failure/success tests; no production DB writes.
- **Done:** Alarm, incident, and acknowledgement state transitions have one documented backend source of truth.

### Phase 3 — GIS and agent state ownership

#### GIS-01 — Separate reference geometry and live tracks

- **Problem/evidence:** React map hardcodes boundary/zones/tripwires/cameras/FOV and does not call `/gis/layout`; live track endpoint returned empty in prior audit and local API is currently unavailable.
- **Root cause/files:** `frontend/src/components/PerimeterGISMap.tsx`; `src/api/routers/gis.py`; `src/utils/geometry_projection.py`; `configs/facility_layout.yaml`.
- **Solution:** Load configured reference layout where authoritative; mark reference/static layers distinctly from current tracks; investigate coordinator projection and empty result; validate coordinate units/reference and reject invalid points. Never synthesize live tracks.
- **Dependencies:** R0-01, DATA-01. API must be reachable in isolated acceptance environment.
- **Risk/regression:** Coordinate conventions and current visual layout may diverge; preserve schema/API compatibility and test geometry transformation explicitly.
- **Acceptance:** Empty tracks remain empty; no static marker is labeled live; each live track includes source and timestamp; invalid/missing geometry is handled without false status.
- **Verification:** Backend projection tests, UI tests for static/empty/live/error states, isolated end-to-end with synthetic test-only coordinates, separately labeled.
- **Done:** GIS layers identify configured reference vs live/historical/simulated data and live tracks trace to telemetry.

#### AGT-01 — Define roster/dispatch persistence boundary

- **Problem/evidence:** `/agents/duty-roster` returns `DEFAULT_DUTY_ROSTER`; dispatch/AAR history is process memory; manual endpoint simulates drills.
- **Root cause/files:** `src/agents/tactical_soc_agent.py`; `src/api/routers/agents.py`; `TacticalRadioCommsBar.tsx` and debrief components.
- **Solution:** First label current roster/dispatch mode and stale/error state. Decide whether authoritative persistence/external roster is in scope. Do not add tables/schema until that design decision, migration/backup plan, and owner are reviewed.
- **Dependencies:** DATA-01; explicit persistence decision before schema work.
- **Risk/regression:** Identity, dispatch transition, audit-retention and restart semantics are operationally sensitive.
- **Acceptance:** UI identifies configured/demo vs connected/persisted records; failed refresh is stale/error; restart behavior is explicit; supported transitions validated.
- **Verification:** Unit/API tests against isolated storage or in-memory demo mode; restart persistence test only after persistence design is approved.
- **Done:** Source and lifecycle ownership are documented; no in-memory demo record is presented as a real dispatch.

### Phase 4 — WebSocket and remaining display provenance

#### WS-01 — Verify and harden telemetry lifecycle

- **Problem/evidence:** Current baseline received heartbeat and ping/pong but no telemetry frame. App handles selected event types, ignores heartbeat/team-status updates, and recreates the socket when `autoFocusEnabled` changes; reconnect behavior is absent in inspected code.
- **Root cause/files:** `frontend/src/App.tsx`; `frontend/src/services/api.ts:createWebSocket`; `src/api/routers/streams.py`; `src/api/websocket_manager.py`; `src/cameras/pipeline_coordinator.py`.
- **Solution:** Define versioned payload types/validation; separate connection from last-message/freshness status; use bounded reconnect/backoff; stabilize socket lifecycle; handle intended messages and deduplicate/out-of-order events where needed.
- **Dependencies:** R0-01, DATA-01. Coordinate camera/incident data ownership to avoid conflicting updates.
- **Risk/regression:** Duplicate subscriptions/broadcast pressure and payload incompatibility; bound retries and validate cleanup.
- **Acceptance:** Connection and message receipt separately shown; supported message updates tested; malformed payload is safely ignored/reported; disconnect becomes stale; reconnect has one active subscription.
- **Verification:** WebSocket tests for heartbeat, telemetry, team status, malformed messages, disconnect/reconnect, and duplicate ordering; manual browser Network capture in a local test env.
- **Done:** Message-to-render path and recovery are reproducible and no socket is recreated by unrelated UI state.

#### UI-01 — Label or remove unsupported operational indicators

- **Problem/evidence:** Ticker uses fixed security/throughput/GPS figures; seismic waveform uses `Math.random()` and fixed measurements; radar/dossier includes fixed target IDs and claims.
- **Root cause/files:** `SafeCityTelemetryTicker.tsx`; `SeismicSensorBar.tsx`; `ThreatTriageDeck.tsx`; `TargetDossierModal.tsx`; related `App.tsx` state.
- **Solution:** Trace each reading. Connect only verified sources; otherwise label as decorative/demo or unavailable and remove unsupported precision/security claims. Keep animation decorative and independent of real alarm classification.
- **Dependencies:** DATA-01, CAM-01, WS-01 if telemetry is intended source.
- **Risk/regression:** Demo aesthetic may change; keep explicit demo mode while ensuring operational mode has truthful displays.
- **Acceptance:** No random/fixed value is shown as verified operational measurement; every operational metric has source and update time.
- **Verification:** Static search for literals/randomness plus component tests for demo vs operational mode.
- **Done:** All high-visibility indicators have provenance and an honest absence behavior.

### Phase 5 — Security, deployment and demo gate

#### SEC-01 — Resolve credential exposure and deployment access controls

- **Problem/evidence:** Static source/config review found camera credential-like userinfo and no auth layer in inspected API/WebSocket wiring; broad CORS configuration exists. Values are intentionally excluded from this roadmap.
- **Root cause/files:** Camera defaults/config; `src/api/main.py`; deployment/runtime environment and secret handling.
- **Solution:** Determine whether credentials were exposed beyond the workstation/repository; have device owner rotate affected credentials where necessary; move secrets to approved runtime configuration; review CORS, authentication/authorization, WebSocket access, file-path/stream input access, and debug/demo exposure. No secret rotation or infrastructure action is performed by this plan.
- **Dependencies:** Before stakeholder or external-network demonstration; external device rotation requires the device owner's coordination.
- **Risk/regression:** Credential rotation can disconnect camera; auth changes can break local clients. Schedule with rollback/contact path.
- **Acceptance:** No live credentials in source/reports/logs; least-privilege access and origin policy documented/tested; sensitive operations are authorized.
- **Verification:** Secret scanner and repository history review; isolated auth/CORS tests; deployment review; physical reconnection only with owner.
- **Done:** Exposure is resolved, controls are verified in intended deployment profile, and rollback steps are documented.

#### SEC-02 — Establish formal demonstration verification matrix

- **Problem/evidence:** Current local runtime has file inputs, API was unavailable at final check, no physical verification evidence collected in this phase, and static widgets resemble capabilities.
- **Root cause/files:** README/deployment docs, React and Streamlit mode controls, validation scripts/reports.
- **Solution:** For every demo capability, record implementation, source, dependency, positive/negative procedure, evidence artifact, and status as backend/DB verified, file-backed/demo, physical verified, or unverified. Produce a demo profile that cannot silently enable operational claims from test fixtures.
- **Dependencies:** CAM-01, VID-01, ANA-01, INC-01, GIS-01, AGT-01, WS-01, UI-01, SEC-01.
- **Risk/regression:** Demo may require real devices or show unavailable panels; prioritize honest, stable operation over fabricated completeness.
- **Acceptance:** Every feature shown to leadership is classified and has a repeatable success/failure procedure; no unverified physical/certification/deployment claim.
- **Verification:** Rehearsal in isolated demo profile; attach redacted logs/screenshots and DB/query evidence; real-device tests scheduled separately.
- **Done:** Reviewer can distinguish database-backed, physical, file/demo, and unavailable features from the evidence pack.

## 4. Dependency-aware order

```text
R0-01 Test isolation ──> R0-02 Baseline protocol
         │
         ├──> CAM-01 ──> VID-01 ──> INC-01
         │        └────> DATA-01 ──> ANA-01
         │                    ├──> GIS-01
         │                    ├──> AGT-01 (persistence decision gate)
         │                    └──> WS-01 ──> UI-01
         └────────────────────────────────────> SEC-01 ──> SEC-02 demo gate
```

Security credential exposure is a **pre-demonstration gate**, even though its implementation depends on device-owner coordination. Test isolation is first because every later write-path or API change needs safe regression coverage. Camera provenance then provides the data-state convention for streams, alarms, GIS, and live telemetry. Analytics and incident persistence are kept separate because one is read/aggregation correctness and the other mutates operational state.

## 5. R0-01 implementation result and next review

R0-01 is implemented. The app accepts a temporary database and disables background camera/pipeline services by default for injected test apps. Tests fail if they reach the configured runtime database manager; output-producing tests use pytest temporary directories. The initial DB hash could not be compared after the run because a concurrent process held the file and the incident count continued changing. The whole-suite guard provides direct evidence that the test process did not open the configured manager. CAM-01 is the next recommended product remediation after review of R0-01.

**R0-01 acceptance:**

1. API test apps use injected temporary DBs; the full-suite guard blocks configured-manager connections.
2. Generated video/image/report output stays under pytest temporary directories. Input media remains read-only repository fixtures.
3. Camera/RTSP tests in the suite are mocked; physical validation has an opt-in marker and is not part of the default run.
4. `pytest.ini` limits default discovery to `tests/`, and `.venv\Scripts\python.exe -m pytest -q --tb=short` completes with deterministic results.
5. A stable database hash comparison remains unverified while another process is writing; the regression guard blocks test access independently of that concurrent writer.

## 6. Available commands and manual checks

| Purpose | Command / method | Baseline status |
|---|---|---|
| Frontend production build and type-check | `cd frontend; npm.cmd run build` | Passed during this phase. |
| Safe backend unit subset | `.venv\Scripts\python.exe -m pytest tests\test_events.py tests\test_tripwire.py -q` (28); corresponding separate invocations for `test_alerts.py test_analytics.py` (30) and `test_camera_wall.py test_dashboard_ux.py` (17). | All passed separately. |
| Full backend tests | `.venv\Scripts\python.exe -m pytest -q --tb=short` | **317 passed**; configured DB access blocked by autouse guard; manual script discovery excluded by `pytest.ini`. |
| Local API startup (when explicitly scheduled) | `.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8001` | Not started for R0-02; an existing listener was read-only checked. Startup seeds configured DB if needed. |
| API health/read-only data | `curl.exe --max-time 3 -sS http://127.0.0.1:8001/api/v1/analytics/health` and other GETs in the runbook | HTTP 200, operational health at 2026-10-02 04:30 UTC. |
| WebSocket heartbeat | `ws://127.0.0.1:8001/api/v1/ws/telemetry`; connect, receive heartbeat, send `ping`, expect `pong` | Heartbeat and pong received at 2026-10-02 04:30 UTC; telemetry frame delivery not verified. |
| Streamlit UI | `.venv\Scripts\streamlit.exe run dashboard/app.py` | Not launched; separate process reads video and can write outputs. |
| Git preservation review | `git status --short`; `git diff --stat`; inspect only task-owned diff | Branch `master`, worktree contains extensive pre-existing changes. |

## 7. Phase 1 exit criteria and blockers

- [x] Confirm root/branch and record dirty worktree; no reset/staging.
- [x] Read prior audit and spot-check its major findings against current code.
- [x] Run frontend production build/type-check.
- [x] Run a targeted safe backend subset (75 passing tests, in separate invocations).
- [x] Test WebSocket handshake, heartbeat, and ping/pong once.
- [x] Read local DB with a read-only connection and capture current registry/counts.
- [x] Record current API listener unavailable at final baseline check.
- [x] Create dependency-aware roadmap; no application code remediation started.
- [x] Implement R0-01 test isolation and run the default backend suite (317 passed).
- [x] Publish the R0-02 baseline runbook and record environment, build, test, local API/WebSocket, DB, and file-input checks.
- [ ] Decide credential exposure response with camera/device owner before any external demo.
- [ ] Provide/approve an isolated runtime environment for API/browser and physical-device verification.

**Phase 1 baseline conclusion (before R0-01):** Build was green and 75 selected unit tests passed. WebSocket heartbeat/ping worked once. The API listener was down, the DB was file-backed and growing, and no physical device was verified. R0-01 has since made the default suite reproducible (317 passed) and isolated. The current DB still has concurrent writes, and no physical device is verified, so this does not establish live-device readiness.
