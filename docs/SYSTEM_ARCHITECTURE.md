# Perimeter Situational Awareness System — Architecture Specification

## 1. System Overview

The **Perimeter Situational Awareness System** is a modular, configuration-driven, and strictly non-identifying Computer Vision platform designed for automated perimeter monitoring, zone evaluation, spatial state transitions, and real-time operator alerts.

The system is architected for strict privacy: **Zero facial recognition, zero identity matching, and zero biometric profiling**. Track identifiers serve solely as technical, frame-to-frame temporal continuity tokens.

---

## 2. End-to-End Dependency Chain

```text
┌─────────────────────────────────────────────────────────────┐
│                       VIDEO INGESTION                       │
│    (Recorded MP4 / Laptop USB Webcam / Mobile RTSP Stream)  │
└──────────────────────────────┬──────────────────────────────┘
                               │ (Raw BGR Frame ndarray)
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                    YOLO11n GPU DETECTOR                     │
│  (PyTorch CUDA-accelerated Object Detection; class 0: person)│
└──────────────────────────────┬──────────────────────────────┘
                               │ (List[Detection]: box, conf, class)
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                    BYTETRACK OBJECT TRACKER                 │
│  (Supervision ByteTrack; Bottom-Center Footprint Trajectory)│
└──────────────────────────────┬──────────────────────────────┘
                               │ (List[TrackedObject]: track_id, pos, trail)
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                     ZONE MANAGER (SPATIAL)                  │
│    (Point-in-Polygon Engine; Normalized & Absolute Polygons) │
└──────────────────────────────┬──────────────────────────────┘
                               │ (ZoneEvaluationResult: occupancies, mapping)
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                    EVENT ENGINE STATE MACHINE               │
│  (ENTRY, EXIT, DWELL THRESHOLD, CROWD LIMIT + Cooldowns)    │
└──────────────────────────────┬──────────────────────────────┘
                               │ (List[PerimeterEvent]: structured events)
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                  ALERT & EVIDENCE ENGINE                    │
│   (AlertEngine Filter + SnapshotManager Retention Pruning)  │
└──────────────────────────────┬──────────────────────────────┘
                               │ (List[AlertDecision] + JPEG snapshots)
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                   STRUCTURED EVENT LOGGER                   │
│   (Thread-Safe Dual Logging to CSV & NDJSON Log Files)      │
└──────────────────────────────┬──────────────────────────────┘
                               │
            ┌──────────────────┴──────────────────┐
            ▼                                     ▼
┌──────────────────────────────┐    ┌──────────────────────────────┐
│       ANALYTICS ENGINE       │    │      STREAMLIT DASHBOARD     │
│  (Historical Metrics, Dwell, │    │  (Live Video, Telemetry,     │
│   Occupancy, HTML & JSON)    │    │   Alert Cards, Diagnostics)  │
└──────────────────────────────┘    └──────────────────────────────┘
```

---

## 3. Core Component Roles

| Layer | Module Path | Role & Operational Characteristics |
| :--- | :--- | :--- |
| **Ingestion** | `src/input/video_stream.py` | OpenCV capture wrapper abstracting file paths, camera indices, and RTSP URLs. Provides clean EOF detection, frame skipping, context-manager resource release, and FPS throttling. |
| **Detection** | `src/detection/detector.py` | Ultralytics YOLO11n inference running on `cuda:0` (NVIDIA GeForce RTX 4060 Laptop GPU). Emits structured `Detection` objects containing bounding boxes and confidence scores. |
| **Tracking** | `src/tracking/tracker.py` | Multi-object association with Supervision ByteTrack. Tracks bottom-center footprint coordinates with configurable trajectory memory. |
| **Spatial Engine** | `src/zones/zone_manager.py` | Manages multiple perimeter polygons (`Zone`). Evaluates membership using `cv2.pointPolygonTest`. Supports normalized `[0.0, 1.0]` and absolute pixel coordinates. |
| **Event Engine** | `src/events/event_engine.py` | Deterministic spatial-temporal state machine emitting: `OBJECT_ENTERED_ZONE`, `OBJECT_LEFT_ZONE`, `OBJECT_PRESENT_TOO_LONG`, `OBJECT_COUNT_THRESHOLD`. Prevents alert flapping via per-object and per-zone cooldown timers. |
| **Alert & Evidence** | `src/alerts/alert_engine.py` | Evaluates rule triggers, assigns severity levels (`LOW`, `MEDIUM`, `HIGH`), and dispatches JPEG evidence frames through `SnapshotManager` with automated retention pruning. |
| **Persistence** | `src/logging/event_logger.py` | Thread-safe, buffered dual persistence to `logs/events.csv` and `logs/events.json` with file rotation safeguards. |
| **Analytics** | `src/analytics/` | Decoupled post-processing engine. Parses CSV/JSONL event logs, calculates dwell times, occupancy limits, and temporal timelines, generating JSON summaries and responsive HTML visual reports. |
| **Dashboard** | `dashboard/` | Interactive Streamlit operator interface featuring live annotated video streaming, active alert panels, zone occupancy cards, and hardware diagnostics. |

---

## 4. Hardware Acceleration

- **Target GPU**: NVIDIA GeForce RTX 4060 Laptop GPU (8GB VRAM)
- **Deep Learning Framework**: PyTorch `2.6.0+cu124` with CUDA acceleration
- **Inference Latency**: ~17 - 20 ms per frame (YOLO11n at 640x640 resolution)
- **Pipeline Throughput**: ~25 - 28 FPS end-to-end processing speed
- **Physical Validation Coverage**:
  - Recorded MP4 Video (`sample_perimeter.mp4`): Verified PASS
  - USB / Integrated Laptop Webcam (DirectShow Index 0): Verified PASS (27.55 FPS, 894 frames)
  - Mobile Phone RTSP Stream (`rtsp://***:***@192.168.2.104:8554/live/0`): Verified PASS (25.59 FPS, 896 frames)
  - Physical Scenarios: Entry (PASS), Exit (PASS), Dwell (PASS), Occupancy Threshold (PASS)
