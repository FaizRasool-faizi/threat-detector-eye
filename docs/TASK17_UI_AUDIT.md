# TASK-17 Dashboard & UX Audit

## 1. Executive Summary & Objective

This audit evaluates the current Streamlit operator dashboard of the Perimeter Situational Awareness System and establishes the architectural and interface plan to upgrade it into an enterprise-grade **Security Operations Dashboard (SecOps / SOC / Facility Control Room)** interface.

The underlying computer vision pipeline (YOLO11n, ByteTrack, ZoneManager, EventEngine, AlertEngine, SnapshotManager, EventLogger, AnalyticsEngine) has been physically validated on recorded video, USB/laptop webcam, and live mobile phone RTSP streams. The objective of TASK-17 is to translate raw technical telemetry into clean, human-readable, actionable security intelligence suitable for non-technical facility managers, security directors, and control-room operators without altering or breaking working pipeline logic.

---

## 2. Current UI Audit & Pain Point Analysis

### 2.1 Current Layout & Information Hierarchy
- **Header:** Basic textual header displaying `PERIMETER AWARENESS MONITOR` with raw file path / RTSP URL and simple status badges.
- **Top Metrics:** Six raw metric boxes (`Pipeline FPS`, `Inference Latency`, `Active Tracks`, `Total Events`, `Total Alerts`, `Snapshots`).
  - *Problem:* Primary cards focus heavily on AI developer benchmarks (`Inference Latency` in ms, `Pipeline FPS`) rather than actionable facility security information (e.g. *People Detected*, *Active Alerts*, *Occupied Zones*, *System Security Status*).
- **Video & Alert Area:** Grid layout with video on left (7 cols) and alerts on right (3 cols).
  - *Problem:* Video feed is visually constrained; active alert cards expose raw technical strings (e.g. `<code>OBJECT_ENTERED_ZONE</code>`, raw numeric timestamps).
- **Zone & Snapshot Area:** Monitored zones display zone IDs (e.g. `zone_courtyard_transit`) and raw track lists (`Active Tracks: #01, #02`).
  - *Problem:* Technical identifiers dominate over plain human status (e.g., "Courtyard Perimeter — Clear" or "Courtyard Perimeter — 2 People Detected").
- **Event History:** Simple dataframe table dumping raw rows (`Frame`, `Confidence`, `OBJECT_PRESENT_TOO_LONG`).
  - *Problem:* Unfriendly table format that requires manual horizontal scanning rather than an intuitive, chronological event timeline.
- **System & Diagnostics:** Raw Python version, PyTorch version, and model paths displayed prominently on the main page.
  - *Problem:* Developer-centric diagnostics clutter the main security operations view.

### 2.2 Missing UX Elements
1. **Human-Readable Event Translation:** No centralized translation layer mapping machine event keys (`OBJECT_ENTERED_ZONE`, `OBJECT_LEFT_ZONE`, `OBJECT_PRESENT_TOO_LONG`, `OBJECT_COUNT_THRESHOLD`) to clear, human-friendly titles with descriptive security badges.
2. **Notification Bell & Unread Counter:** No persistent notification bell badge (`🔔 X`) summarizing unread alerts.
3. **Notification Dropdown / Quick Tray:** No drawer or expander for immediate triage of recent critical notifications.
4. **Alert Sound Notification:** No audio feedback for critical events (`HIGH` severity crowd thresholds or unauthorized intrusions), and no toggle switch or browser autoplay permission helper.
5. **Alert Lifecycle & Acknowledgement:** Alerts are transient in state; operators cannot click `[Acknowledge]` to transition an alert from `NEW` to `ACKNOWLEDGED`.
6. **Dedicated Evidence Viewer:** Snapshots are displayed only as 4 static thumbnails with minimal interaction; operators cannot inspect detailed metadata or preview high-resolution evidence easily.
7. **Business Analytics View:** The analytics engine is decoupled from the dashboard; there is no intuitive tab/view displaying historical occupancy trends, peak hours, or zone activity summaries.
8. **Credential Security in Header:** Source string display could inadvertently reveal unmasked URLs if not sanitized consistently.

---

## 3. Reusable Existing Components & Data Contracts

| Component / Service | Location | Current Role | TASK-17 Reuse Strategy |
| :--- | :--- | :--- | :--- |
| `PipelineService` | `dashboard/services/pipeline_service.py` | Full pipeline coordinator | **Keep untouched.** Continue consuming `PipelineFrameResult` (frame, detections, tracks, zone_eval, events, alerts, latencies). |
| `DashboardState` | `dashboard/services/dashboard_state.py` | Session state container | **Extend cleanly.** Add notification collections, acknowledgement tracking, unread counter, audio alert trigger flags, and sound toggle state. |
| `AnalyticsEngine` & `EventLogReader` | `src/analytics/` | Post-processing analytics | **Integrate.** Power the dedicated Analytics tab using real CSV/JSONL records from `logs/events.csv`. |
| `SnapshotManager` | `src/alerts/snapshot_manager.py` | Evidence frame capture | **Keep untouched.** Continue retrieving valid captured JPEG images from `outputs/snapshots/`. |
| `ZoneManager` & `EventEngine` | `src/zones/`, `src/events/` | Spatial & event state machines | **Keep untouched.** Source of truth for all spatial events and occupancy counts. |

---

## 4. Proposed Product Experience & Component Architecture

### 4.1 Modular Component Organization
```text
dashboard/
├── app.py                      # Main entrypoint, page routing (Live Monitor vs Analytics vs System Health)
├── components/
│   ├── header.py               # SOC Header (System status, Camera connection, Source badge, Notification bell)
│   ├── summary_cards.py        # 4 High-level cards (People Detected, Active Alerts, Occupied Zones, System Status)
│   ├── live_monitor.py         # Large dominant video player with overlay controls & status badges
│   ├── alert_center.py         # Alert cards with severity pills, timestamps, snapshot previews & [Acknowledge]
│   ├── notification_tray.py    # Notification bell dropdown with unread badge & "Mark all read"
│   ├── event_timeline.py       # Human-readable chronological event stream with icons & badges
│   ├── evidence_viewer.py      # Modal/expander evidence viewer for full-resolution snapshot inspection
│   ├── analytics_view.py       # Operational charts & metrics (Zone activity, Event distributions, Peak occupancy)
│   ├── system_health.py        # Collapsible diagnostics drawer (GPU, FPS, latencies, model weights)
│   └── audio_alert.py          # Browser Web Audio API synthesizer for non-intrusive security chimes
└── utils/
    └── event_display.py        # Centralized human-readable event translator & severity color token mapping
```

### 4.2 Centralized Event Translation Matrix

| Raw Event Type | Human-Readable Title | Icon | Severity | Default Description |
| :--- | :--- | :---: | :---: | :--- |
| `OBJECT_ENTERED_ZONE` | **Person Entered Zone** | 🚪 | `MEDIUM` | Subject crossed into monitored perimeter boundary |
| `OBJECT_LEFT_ZONE` | **Person Left Zone** | 🚶 | `LOW` | Subject exited monitored perimeter boundary |
| `OBJECT_PRESENT_TOO_LONG` | **Loitering / Prolonged Stay** | ⏱️ | `HIGH` | Subject remained stationary past dwell limit |
| `OBJECT_COUNT_THRESHOLD` | **Crowd Limit Reached** | 👥 | `HIGH` | Zone occupancy reached or exceeded safety limit |

### 4.3 Alert Lifecycle & State Management
- **States:** `NEW` (unread, plays chime if enabled) → `ACKNOWLEDGED` (operator reviewed, shows timestamp & operator confirmation).
- **Sound Policy:** Non-looping, subtle audio chime synthesized via HTML5 Web Audio API (no external audio assets required; immune to 404s). Mute toggle provided in the header.

---

## 5. Scope of Modifications

### Files to Create:
1. `dashboard/utils/event_display.py` — Centralized translation and visual tokens.
2. `dashboard/components/header.py` — Professional SOC header with status pills and notification bell.
3. `dashboard/components/summary_cards.py` — Security-focused KPI cards.
4. `dashboard/components/live_monitor.py` — Refined video monitoring panel.
5. `dashboard/components/alert_center.py` — Interactive alert cards with lifecycle buttons.
6. `dashboard/components/notification_tray.py` — Notification panel with unread badge.
7. `dashboard/components/event_timeline.py` — Chronological visual timeline.
8. `dashboard/components/evidence_viewer.py` — Evidence inspector.
9. `dashboard/components/analytics_view.py` — Operational security metrics and charts.
10. `dashboard/components/system_health.py` — Collapsible hardware/pipeline diagnostics.
11. `dashboard/components/audio_alert.py` — Web Audio chime component.
12. `tests/test_dashboard_ux.py` — Unit tests for translation, notifications, state persistence, and lifecycle.
13. `docs/TASK17_DASHBOARD_GUIDE.md` — User guide for non-technical operators.
14. `outputs/reports/task17_dashboard_validation_report.json` — Final validation report.

### Files to Update:
1. `dashboard/services/dashboard_state.py` — Support notification lists, acknowledgement sets, and audio triggers.
2. `dashboard/app.py` — Integrate new components, tabbed views (Live Monitor, Analytics, Evidence, System Health), and responsive styling.
3. `dashboard/components/__init__.py` — Expose upgraded components.
4. `.gitignore` — Whitelist TASK-17 report.

### Files to Preserve Untouched:
- `src/detection/detector.py`
- `src/tracking/tracker.py`
- `src/zones/zone_manager.py`
- `src/zones/zone.py`
- `src/events/event_engine.py`
- `src/alerts/alert_engine.py`
- `src/alerts/snapshot_manager.py`
- `src/logging/event_logger.py`
- `src/input/video_stream.py`
- `configs/settings.yaml`
- `configs/zones.yaml`
- `configs/events.yaml`
- All existing 132 tests in `tests/`
