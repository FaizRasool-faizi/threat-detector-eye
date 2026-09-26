# Perimeter Awareness Monitoring Dashboard

A real-time, interactive operator surveillance dashboard for the **Perimeter Situational Awareness System**, built using Streamlit and decoupled Computer Vision services.

---

## 1. Dashboard Purpose

The Perimeter Awareness Monitor provides operators with an interactive visual command center to:
- Monitor live multi-zone perimeter spaces with deterministic spatial awareness.
- Visualize real-time YOLO11n person detections with bounding boxes and class confidence.
- Inspect persistent ByteTrack technical continuity tokens (Track IDs) and motion trajectory trails.
- Evaluate polygon zones with real-time occupancy counts and operational status (`NORMAL`, `OCCUPIED`, `THRESHOLD EXCEEDED`).
- Receive real-time visual alerts (LOW, MEDIUM, HIGH) with contextual details.
- Review recent evidence snapshots captured automatically upon alert triggers.
- Inspect detailed chronological event logs.
- Monitor runtime health, pipeline FPS, and GPU inference latency.

---

## 2. Architecture & Components

The dashboard architecture strictly follows a decoupled service pattern:

```text
Streamlit Dashboard (dashboard/app.py)
      │
      ▼
PipelineService (dashboard/services/pipeline_service.py)
      │
      ├── VideoStream (src/input/video_stream.py)
      ├── YOLODetector (src/detection/detector.py)
      ├── ByteTracker (src/tracking/tracker.py)
      ├── ZoneManager (src/zones/zone_manager.py)
      ├── EventEngine (src/events/event_engine.py)
      ├── AlertEngine (src/alerts/alert_engine.py)
      ├── SnapshotManager (src/alerts/snapshot_manager.py)
      └── EventLogger (src/logging/event_logger.py)
```

### Component Structure:
- `dashboard/app.py`: Streamlit entry point, layout definition, and continuous execution loop.
- `dashboard/services/pipeline_service.py`: Decoupled orchestration service for the CV pipeline.
- `dashboard/services/dashboard_state.py`: Thread-safe, Streamlit rerun-friendly runtime state and telemetry manager.
- `dashboard/components/`:
  - `video_panel.py`: Live annotated video feed displaying boxes, IDs, trails, zones, and alert banners.
  - `metrics_panel.py`: Top KPI metrics bar (FPS, Latency, Active Tracks, Events, Alerts, Snapshots).
  - `alert_panel.py`: High-visibility active alert cards.
  - `zone_panel.py`: Per-zone occupancy counters and operational status badges.
  - `event_panel.py`: Tabular chronological event history.
  - `snapshot_panel.py`: Visual evidence gallery of recent alert snapshots.
  - `system_panel.py`: Environment diagnostics (Python, PyTorch, CUDA, GPU model, latency).

---

## 3. Running the Dashboard

Launch the dashboard from the project root using the project virtual environment:

```powershell
.venv\Scripts\streamlit.exe run dashboard/app.py
```

The dashboard will open automatically in your browser at:
`http://localhost:8501`

---

## 4. Video Source Selection

The dashboard sidebar allows switching between three input modalities:

### A. Recorded Video
- **Source Type**: Select `Recorded Video`.
- **File Path**: Enter the relative or absolute path to an MP4 video file.
  - Default: `recordings/input/sample_perimeter.mp4`
- Click **▶ START** to begin processing.

### B. Laptop / USB Webcam
- **Source Type**: Select `Webcam`.
- **Camera Index**: Enter the device index (typically `0` for built-in webcams, or `1`/`2` for external USB webcams).
- Click **▶ START** to initiate live capture.

### C. Mobile Phone / IP / RTSP Stream
- **Source Type**: Select `RTSP / IP Stream`.
- **URL**: Enter a generic IP camera or RTSP stream URL.
  - Examples:
    - RTSP: `rtsp://<camera-ip>:8554/live`
    - HTTP / MJPEG: `http://<mobile-ip>:8080/video`
- Click **▶ START** to connect.

---

## 5. Controls & Configuration

- **Execution Controls**:
  - `▶ START`: Initialize and run the pipeline.
  - `⏸ PAUSE`: Temporarily freeze processing.
  - `⏹ STOP`: Terminate processing and release the stream.
  - `🔄 RESET`: Clear session state and reset to the beginning.
- **Overlay Toggles**:
  - `Detection Confidence`: Adjust YOLO detection sensitivity (0.10 - 1.0).
  - `Render Zones`: Toggle semi-transparent polygon zone overlays.
  - `Render Tracking & Trails`: Toggle bounding boxes, track labels, and trajectory history.
  - `Render Alert Banners`: Toggle top-right visual alert notifications.
  - `Capture Alert Snapshots`: Enable/disable automated evidence capture.
  - `Enable Structured Logging`: Enable/disable CSV and JSONL persistence.

---

## 6. Troubleshooting

- **"Failed to open video source"**: Verify that the video path exists or that the webcam index is connected and not locked by another application.
- **"CUDA unavailable / CPU Mode"**: Verify that the NVIDIA GPU drivers are loaded and PyTorch CUDA is enabled. The pipeline will automatically fall back to CPU mode if GPU is unavailable.
- **RTSP Disconnect**: Ensure the mobile device or IP camera is on the same local network and that firewall settings allow inbound stream connections.

---

## 7. Mandatory Live-Camera Integration Phase

*Notice: In accordance with project architecture specifications, formal live-camera verification is scheduled for the final live integration phase.*

### Scheduled Live Test Suite:
1. **Laptop / USB Webcam Testing**:
   - Verification of direct camera index ingestion.
   - Live FPS and inference latency benchmarking under natural lighting.
   - Interactive zone entry and dwell time threshold trigger validation.
2. **Mobile Phone Camera IP/RTSP Stream Testing**:
   - Verification of network video streaming over local Wi-Fi.
   - Evaluation of network jitter, packet buffering, and track ID continuity.
   - Full event, alert, and evidence capture verification.
