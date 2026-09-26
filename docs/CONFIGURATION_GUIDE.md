# Configuration Guide — Perimeter Situational Awareness System

This document outlines the schema, configuration options, validation constraints, and environment parameters across all configuration files.

---

## 1. Application & Hardware Settings (`configs/settings.yaml`)

Controls global hardware targets, model architectures, ingestion defaults, logging policies, analytics targets, and dashboard behavior.

```yaml
app:
  name: "Perimeter Situational Awareness System"
  version: "0.1.0"
  debug: true

hardware:
  device: "cuda:0"        # 'cuda:0' for GPU acceleration or 'cpu'
  gpu_device_id: 0

detection:
  model_type: "yolo11n"   # Pretrained YOLO architecture
  model_path: "models/pretrained/yolo11n.pt"
  confidence_threshold: 0.35  # Detection threshold in (0.0, 1.0]
  iou_threshold: 0.45         # NMS IoU threshold in (0.0, 1.0]
  target_classes: [0]         # 0: person in COCO dataset
  imgsz: 640

tracking:
  tracker_type: "bytetrack"
  track_activation_threshold: 0.25 # in (0.0, 1.0]
  lost_track_buffer: 30            # Frames to maintain lost track state
  minimum_matching_threshold: 0.8
  minimum_consecutive_frames: 1
  trajectory_length: 30            # Number of historical bottom-center points
  reference_point: "bottom_center" # Reference point for zone evaluation

input:
  default_source: "recordings/input/sample_perimeter.mp4"
  fps_limit: null         # null for native speed, or float to throttle

outputs:
  video_output_dir: "outputs/videos"
  snapshot_output_dir: "outputs/snapshots"
  reports_output_dir: "outputs/reports"
  save_annotated_video: true

logging:
  enabled: true
  log_level: "INFO"
  log_file: "logs/system.log"
  events_csv: "logs/events.csv"
  events_json: "logs/events.json"
  flush_interval: 10      # Number of events before disk flush
  append: true            # Append vs truncate logs
  max_log_size_mb: 50     # Size in MB before log rotation

analytics:
  enabled: true
  input:
    csv: "logs/events.csv"
    jsonl: "logs/events.json"
    preferred_format: "jsonl"
  output:
    json: "outputs/reports/analytics_summary.json"
    html: "outputs/reports/analytics_report.html"
    zone_csv: "outputs/reports/zone_summary.csv"
    event_csv: "outputs/reports/event_summary.csv"
  timeline:
    enabled: true
    interval_seconds: 2.0
  reporting:
    include_empty_zones: true

dashboard:
  enabled: true
  title: "Perimeter Situational Awareness Monitor"
  default_source_type: "recorded" # "recorded", "webcam", "rtsp"
  default_recorded_path: "recordings/input/sample_perimeter.mp4"
  default_webcam_index: 0
  default_rtsp_url: "rtsp://192.168.1.100:8554/live"
  max_recent_events: 50
  max_recent_snapshots: 8
  show_zones: true
  show_tracking: true
  show_alerts: true
  save_snapshots: true
  logging_enabled: true
```

---

## 2. Monitored Perimeter Zones (`configs/zones.yaml`)

Defines spatial polygons where object presence and dwell times are evaluated.

### Coordinate Modes:
- **`normalized`**: Vertices specified as relative ratios `[x, y]` in range `[0.0, 1.0]`. The engine dynamically scales normalized coordinates to the actual runtime frame resolution.
- **`absolute`**: Vertices specified in exact pixel coordinates `[x, y]`.

```yaml
zones:
  - id: "zone_courtyard_transit"
    name: "Courtyard Perimeter Transit"
    description: "Main outdoor walkway zone monitored for perimeter traffic"
    coordinate_mode: "normalized"
    polygon:
      - [0.15, 0.40]
      - [0.85, 0.40]
      - [0.85, 0.85]
      - [0.15, 0.85]
    color: [0, 220, 0] # BGR (Green)
    active: true

  - id: "zone_restricted_building"
    name: "Restricted Facility Boundary"
    description: "Restricted non-convex access zone adjacent to building entrance"
    coordinate_mode: "absolute"
    polygon:
      - [450, 180]
      - [720, 180]
      - [720, 360]
      - [580, 360]
      - [580, 280]
      - [450, 280]
    color: [0, 0, 240] # BGR (Red)
    active: true
```

---

## 3. Event Rules & Alert Policies (`configs/events.yaml`)

Configures deterministic state machine rules, cooldown intervals, and evidence snapshot capture criteria.

```yaml
alerts:
  enabled: true
  audio:
    enabled: false
    frequency_hz: 1000
    duration_ms: 150
  snapshots:
    enabled: true
    output_dir: "outputs/snapshots"
    jpeg_quality: 90
    max_files: 500        # Automatic retention pruning threshold
    include_full_frame: true
  severity_colors:
    HIGH: [0, 0, 255]     # Red (BGR)
    MEDIUM: [0, 165, 255] # Orange (BGR)
    LOW: [255, 191, 0]    # Deep Sky Blue (BGR)

events:
  OBJECT_ENTERED_ZONE:
    enabled: true
    severity: "MEDIUM"
    cooldown_seconds: 2.0
    trigger_alert: true
    capture_snapshot: true

  OBJECT_LEFT_ZONE:
    enabled: true
    severity: "LOW"
    cooldown_seconds: 2.0
    trigger_alert: false
    capture_snapshot: false

  OBJECT_PRESENT_TOO_LONG:
    enabled: true
    severity: "HIGH"
    dwell_threshold_seconds: 5.0
    cooldown_seconds: 5.0
    trigger_alert: true
    capture_snapshot: true

  OBJECT_COUNT_THRESHOLD:
    enabled: true
    severity: "HIGH"
    zone_count_limit: 3
    cooldown_seconds: 10.0
    trigger_alert: true
    capture_snapshot: true
```

---

## 4. Configuration Validation

Validation checks are programmatically executed by `validate_all_configs()` in `src/utils/config_loader.py`.
If invalid configuration values are supplied (such as `confidence_threshold > 1.0`, out-of-bounds normalized coordinates, or negative cooldowns), the system detects them immediately and reports structured validation error messages rather than silently continuing.

---

## 5. Credential Security & Network Streaming Configuration

To prevent credential exposure in version control:
- Never commit RTSP passwords or credentials into `settings.yaml`, reports, or source files.
- The system supports loading credentials at runtime via the `RTSP_STREAM_URL` environment variable or direct CLI `--url` argument.
- In `configs/settings.yaml`, generic templates such as `rtsp://192.168.1.100:8554/live` are maintained as non-sensitive placeholders.
- The logging and reporting engines enforce automatic regex credential redaction, formatting all displayed and saved URLs as `rtsp://***:***@<host>:<port>/<path>`.
- Zone occupancy evaluation operates across all active zones using the `zone_count_limit` threshold configured under `OBJECT_COUNT_THRESHOLD`. When concurrent tracked persons in a zone reach or exceed this limit, a `HIGH` severity alert is emitted with a 10.0s deduplication cooldown.
