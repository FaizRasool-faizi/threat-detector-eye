# Phase B quality and performance

The pipeline coordinator retains capture and incident orchestration. The recorded-source helper owns replay context, and `frame_telemetry.py` owns track, zone, and tripwire annotations. The React console uses separate hooks for camera registry state and health polling. The registry ignores stale responses after a local selection change, and repeated health polling failures preserve the stale-state indicator.

## SQLite upgrade and rollback

- Version 0 covers databases created before migrations were tracked. Version 1 creates the base schema and backfills incident lifecycle timestamps. Version 2 adds indexes for recent forensic search, camera and status search, and the status list. Initialization holds a SQLite write lock and advances the schema version in the same transaction as the changes. Keep `src/storage/schema.sql` at the version 1 baseline and append later changes as numbered migrations so fresh and existing databases follow the same upgrade path.
- Before upgrading, stop all writers and use SQLite's backup API or the SQLite shell's `.backup` command to snapshot the configured database. Back up the evidence directory and retain the prior release and configuration. Check `PRAGMA integrity_check` on the backup and record `PRAGMA user_version`. Rehearse on a copy first.
- Start the new release against a copy and verify that incidents, evidence references, acknowledgement history, and simulated dispatch records are present. If startup reports an unsupported version or a migration error, save the startup log and investigate before reopening the site.
- To roll back after a committed upgrade, stop all writers, hold the upgraded database and any SQLite sidecars together for recovery, and restore the pre-upgrade database and matching evidence before starting the prior release. Cases written after the backup remain in the retained upgraded database and require reconciliation if the prior release is put back into service. Avoid resetting `user_version` by hand.
- `test_preupgrade_backup_restores_original_version_and_case_history` rehearses restoration with the SQLite backup API on a disposable database. Separate tests cover failure during migration and concurrent opens.

## Reproduce the checks

Run the following from the repository root with the project dependencies and local video fixture available.

```text
python -m pytest -q tests/test_storage_migrations.py tests/test_phase_a_access.py tests/test_phase_a_restart.py tests/test_phase_a_dispatch.py tests/test_phase_a_evidence.py tests/test_camera_manager.py tests/test_background_incident_deduplication.py
python scripts/benchmark_phase_b_storage.py --rows 40000 --iterations 150
python scripts/benchmark_phase_b_frames.py --device cuda:0
npm ci --prefix frontend
npm run --prefix frontend test:remote-state
npm run --prefix frontend build
node frontend/tests/pilotSmoke.cjs
```

For the browser command, set `PHASE_B_PLAYWRIGHT` to a Playwright 1.62.1 installation with Chromium installed. Set `PHASE_B_PYTHON` to select the project interpreter and `PHASE_B_FRONTEND_DIST` to use a separate compiled console directory. Both fixture servers bind to loopback on dynamically selected ports. The test covers Viewer sign-in, same-origin WebSocket heartbeat, incident rendering, and evidence access before sign-in, while signed in, and after logout.

The workflow installs the pinned CPU fixture dependencies and the frontend lockfile, runs selected backend tests, checks indexed query equivalence, and runs the compiled console in Chromium. Local recorded-frame measurements use local detector weights with `--weights` available for an alternate copy. The frame benchmark measures video decode, primary YOLO inference, tracking, zone and event processing, and telemetry assembly. It excludes network transport, browser rendering, the optional weapon model, and plate recognition. The 50 ms budget is for 20 FPS and is reported per run. The test does not exercise a live camera or measure detection accuracy.

The laptop measurements are in [SQLite benchmark](../project_audit/test_results/phase-b-storage-benchmark.json) and [recorded-frame benchmark](../project_audit/test_results/phase-b-frame-benchmark.json). Dispatch remains simulated and the application covers one shared site.
