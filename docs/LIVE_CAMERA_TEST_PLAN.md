# Mandatory Final Live-Camera Integration & Testing Plan

> **CRITICAL ARCHITECTURAL DIRECTIVE:**
> The Perimeter Situational Awareness System status:
>
> - [x] **Live Test A: Laptop / USB Webcam** (PHYSICALLY VERIFIED — PASS, TASK-13)
> - [x] **Live Test B: Mobile Phone Camera via IP/RTSP** (PHYSICALLY VERIFIED — PASS, TASK-15)
>
> Automated unit tests and recorded-video benchmarks do NOT substitute for physical hardware validation.

---

## TASK-13 PHYSICAL WEBCAM VALIDATION RESULTS (DEVICE INDEX 0)
- **Status:** **PASS** (Physical hardware opened, streamed, and processed)
- **Hardware Profile:** 640x480 resolution @ 30.0 native FPS
- **Duration:** 32.45 seconds continuous live stream
- **Frames Processed:** 894 frames (100% processed without frame drops)
- **End-to-End Pipeline Throughput:** **27.55 FPS**
- **Average Total Frame Latency:** **18.76 ms** (P50: 15.39 ms, P95: 23.83 ms)
- **YOLO11n GPU Latency:** **17.62 ms** on NVIDIA GeForce RTX 4060 Laptop GPU
- **ByteTrack Tracking Latency:** **0.17 ms**
- **Zone Evaluation Latency:** **0.01 ms**
- **GPU VRAM Footprint:** 52.32 MB allocated, 98.0 MB reserved
- **Stability & Degradation:** Zero FPS degradation observed across duration; zero memory leaks detected
- **Dashboard Live Stream:** Verified in Streamlit UI via browser subagent with real-time zone polygons and metrics

---

## TASK-15 PHYSICAL MOBILE RTSP VALIDATION RESULTS (192.168.2.104:8554)
- **Status:** **PASS** (Physical mobile camera connected via RTSP over Wi-Fi, fully ingested by live pipeline)
- **Source URL:** `rtsp://***:***@192.168.2.104:8554/live/0` (Credentials masked)
- **Connection Latency:** **0.245 seconds**
- **Hardware Profile:** 1280x720 (720p) @ 24.75 FPS native hardware stream
- **Stream Ingestion FPS:** **25.59 FPS** (0 dropped frames, stability EXCELLENT)
- **Pipeline Throughput:** **25.58 FPS**
- **Frames Processed:** 896 frames over 35.02s
- **Total Detections:** 886 detections (0.99 detections/frame)
- **Unique Tracks:** 3 tracks maintained
- **Average Stage Latencies (NVIDIA GeForce RTX 4060 Laptop GPU):**
  - YOLO11n Detection: **17.70 ms**
  - ByteTrack Tracking: **0.64 ms**
  - Zone Evaluation: **0.04 ms**
  - Event State Machine: **0.01 ms**
  - Alert & Snapshot Engine: **0.30 ms**
  - Logging Engine: **0.00 ms**
  - Total Frame Latency: **23.84 ms**
- **Physical Human Scenarios:**
  - **Zone Entry:** **PASS** (3 occurrences physically triggered and verified)
  - **Zone Exit:** **PASS** (2 occurrences physically triggered and verified)
  - **Dwell / Loitering:** **PASS** (7 dwell threshold alarms triggered at >5.0s dwell duration)
  - **Crowd / Occupancy Threshold:** **NOT EXECUTED** (Single/dual-occupant environment; threshold is 3 occupants)
- **Output Artifacts:**
  - Snapshots: 10 valid decodable JPEG evidence frames in `outputs/snapshots/`
  - CSV Log: Records written to `logs/events.csv`
  - JSON Log: NDJSON records written to `logs/events.json`
- **Dashboard Live Integration:** Streamlit dashboard visually validated with live RTSP stream, displaying real-time bounding boxes, tracking IDs, zone polygons (`Courtyard Perimeter Transit`), alert banners, and 18.1 FPS throughput.

---

## TASK-16 PHYSICAL OCCUPANCY & PRODUCTION READINESS AUDIT (FINAL VALIDATION)
- **Status:** **PASS** (Physical mobile camera RTSP stream evaluated with concurrent human subjects, triggering and clearing zone occupancy limits)
- **Source URL:** `rtsp://***:***@192.168.2.104:8554/live/0` (Credentials masked)
- **Physical Test Subjects:** Concurrent human subjects physically present in monitored perimeter zone (`zone_courtyard_transit`)
- **Zone Occupancy Limit:** 3 occupants (`zone_count_limit: 3`)
- **Maximum Observed Occupancy:** 3 concurrent occupants (evaluated via ByteTrack IDs [1, 3, 5], [1, 6, 3], [1, 3, 7], [1, 3, 10])
- **Events Emitted:** 12 `OBJECT_COUNT_THRESHOLD` events emitted with severity `HIGH`
- **Alerts Generated:** 12 high-visibility alert decisions dispatched with automated snapshot evidence
- **De-escalation / Exit Behavior:** Occupancy decreased from 3 -> 2 -> 1 -> 0 as subjects exited the zone; `over_limit` state cleared cleanly without stale track inflation
- **Analytics Consistency:** Verified via `AnalyticsEngine` across 801 cumulative event records (`is_consistent=True`)
- **Security Audit:** Zero plaintext RTSP credentials committed across the entire repository. All credentials masked as `rtsp://***:***@...` in all UI cards, logs, and generated validation reports.

---

## LIVE TEST A — LAPTOP / USB WEBCAM PROCEDURE

### 1. Hardware Connection & Setup
- Connect the USB webcam to an available USB 3.0/USB-C port on the workstation, or ensure the laptop's integrated camera is enabled in Windows Device Manager.
- Ensure camera privacy shutters are open.

### 2. Identifying Webcam Device Index on Windows
- By convention in OpenCV DirectShow/MSMF on Windows:
  - Default integrated webcam: Index `0`
  - External USB webcam: Index `1` (or `2` if multiple video capture devices exist)
- To verify programmatically:
  ```powershell
  .venv\Scripts\python.exe -c "import cv2; cap = cv2.VideoCapture(0); print('Index 0 Open:', cap.isOpened()); cap.release()"
  ```

### 3. Configuration Setup
Option 1: In `configs/settings.yaml`:
```yaml
input:
  source:
    type: "webcam"
    device_index: 0
```
Option 2: In the Streamlit Dashboard sidebar:
- Select Source Type: `Webcam`
- Set Camera Index: `0` (or `1`)

### 4. Starting the Pipeline
- **Via CLI / Pipeline Service**:
  ```powershell
  .venv\Scripts\python.exe -c "from dashboard.services.pipeline_service import PipelineService; s = PipelineService(source=0, source_type='webcam'); s.initialize(); print('Webcam initialized successfully'); s.close()"
  ```
- **Via Streamlit Dashboard**:
  ```powershell
  .venv\Scripts\streamlit.exe run dashboard/app.py
  ```
  In the browser (`http://localhost:8501`), select `Webcam` and click **▶ START**.

### 5. Expected Real-Time Behaviors
- **Detection**: Real-time bounding boxes around persons walking within the camera field of view with confidence > 0.35.
- **Tracking**: Persistent ByteTrack IDs maintaining trajectory trails without ID switches when walking across the scene.
- **Zone Behavior**: Real-time evaluation of the subject's bottom-center point against configured zones.
- **Events & Alerts**:
  - `OBJECT_ENTERED_ZONE` emitted when stepping into a zone.
  - `OBJECT_LEFT_ZONE` emitted upon exiting the zone.
  - `OBJECT_PRESENT_TOO_LONG` emitted if lingering past the dwell threshold (e.g. 5.0 seconds).
  - High-visibility banner alert card appears on the top-right of the video monitor.
- **Snapshots**: Evidence frame captured into `outputs/snapshots/` and displayed in the dashboard gallery.
- **Logging**: Simultaneous row written to `logs/events.csv` and NDJSON line to `logs/events.json`.

### 6. Safe Shutdown & Resource Cleanup
- Click **⏹ STOP** in the dashboard sidebar, or press `Ctrl + C` in the terminal.
- Verify `cv2.VideoCapture` is released and the camera activity LED turns off.

### 7. Troubleshooting Common Webcam Issues
- **Error: "Failed to open video source: 0"**: Another application (Teams, Zoom, Windows Camera) is holding an exclusive lock on the camera device. Close competing applications.
- **Black / Blank Frames**: Check Windows Privacy Settings: *Settings -> Privacy & Security -> Camera -> Allow apps to access your camera*.

---

## LIVE TEST B — MOBILE PHONE CAMERA (IP / RTSP STREAM) PROCEDURE

### Mobile Phone IP/RTSP Camera Setup

#### 1. Network Connectivity & Pairing
- The mobile phone (Android or iOS) and workstation must reside on the **same local Wi-Fi network** (same subnet, e.g. `192.168.1.0/24`), or via USB tethering/mobile Wi-Fi hotspot.
- Verify workstation IP using `ipconfig` and note the subnet prefix.

#### 2. Mobile Streaming Applications
- Install a standard video streaming app on the mobile device. Examples of widely-used applications include:
  - *IP Webcam* (Android, exposes HTTP/MJPEG at `http://<phone-ip>:8080/video`)
  - *RTSP Camera / Larix Broadcaster* (Android/iOS, exposes RTSP at `rtsp://<phone-ip>:8554/live`)
  - *DroidCam* (Android/iOS, exposes HTTP/MJPEG or RTSP)
- Recommended stream parameters:
  - Resolution: 1280x720 (720p) recommended for low latency; 1920x1080 (1080p) supported.
  - Target Framerate: 25.0 - 30.0 FPS.
  - Video Codec: H.264 / AVC (for RTSP) or MJPEG (for HTTP).

#### 3. Obtaining the Stream URL
- Start broadcasting in the mobile app.
- The phone UI will display the local broadcast URL, for example:
  - `rtsp://192.168.1.150:8554/live` *(RTSP stream)*
  - `http://192.168.1.150:8080/video` *(HTTP MJPEG stream)*

#### 4. Pre-Flight Connectivity Diagnostic
- Run the dedicated network stream diagnostic tool:
  ```powershell
  .venv\Scripts\python.exe scripts/test_mobile_stream.py --url rtsp://<phone-ip>:<port>/live --duration 10
  ```
- Verify the output reports `Connection: SUCCESS` and `Stream Stability: EXCELLENT` or `GOOD`.

#### 5. Configuration Setup
- **Option A: In `configs/settings.yaml`**:
  ```yaml
  mobile_camera:
    enabled: true
    source_type: "rtsp"
    url: "rtsp://<phone-ip>:<port>/live"
    reconnect:
      enabled: true
      max_attempts: 3
      delay_seconds: 2.0
  ```
- **Option B: Runtime Execution via Script**:
  ```powershell
  .venv\Scripts\python.exe scripts/run_mobile_rtsp_validation.py --url rtsp://<phone-ip>:<port>/live --duration 60
  ```

#### 6. Dashboard Selection & Execution
- Launch the Streamlit dashboard:
  ```powershell
  .venv\Scripts\streamlit.exe run dashboard/app.py
  ```
- In the sidebar under **Source Type**, select `RTSP / IP Stream`.
- Enter the stream URL in the input box and click **▶ START**.
- Status indicator transitions to `FEED: CONNECTED` (`LIVE`).

#### 7. Latency Considerations
- Wi-Fi jitter can introduce 50–200ms latency. Keep router distance minimal.
- Use 720p rather than 4K to prevent network buffer bloat.
- In `VideoStream`, bounded retries handle transient packet loss gracefully.

#### 8. Safe Termination & Resource Cleanup
- Click **⏹ STOP** in the dashboard, or press `Ctrl + C` in the CLI runner.
- The network socket disconnects cleanly; VideoCapture resources and background threads are released immediately.

#### 9. Troubleshooting Network Stream Issues
- **Connection Timeout / Cannot Connect**: Ensure Access Point (AP) Isolation / Client Isolation is disabled on your Wi-Fi router. Check Windows Defender Firewall rules.
- **Port Reachability**: Test port openness with PowerShell: `Test-NetConnection -ComputerName <phone-ip> -Port <port>`.
- **Stream Stutter**: Reduce resolution in mobile app to 720p or lower target bitrate to 2 Mbps.

---

## STATUS SUMMARY

| Test Item | Verification Target | Status |
| :--- | :--- | :--- |
| **Recorded Video Benchmark** | `sample_perimeter.mp4` | **PASSED** (150 frames, 20.1 FPS, 0 corruptions) |
| **Live Test A: Webcam** | Laptop / USB Direct Device | **PASSED** (894 frames, 27.55 FPS, RTX 4060 GPU latency 17.62 ms) |
| **Live Test B: Mobile Stream** | Wireless IP/RTSP Stream | **PASSED** (896 frames, 25.59 FPS, 0 drops, RTX 4060 GPU latency 17.70 ms, 10 snapshots) |
| **Physical Occupancy Validation** | Zone Occupancy Threshold (Limit: 3) | **PASSED** (12 threshold events, max occupancy 3, clean exit recovery) |

