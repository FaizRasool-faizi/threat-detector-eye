# Security Operations Center (SOC) Dashboard User Guide

**Perimeter Situational Awareness System — Version 2.0 (TASK-17)**

---

## 1. Executive Overview

The **Perimeter Awareness SOC Dashboard** is a real-time command, control, and visual intelligence platform designed for security managers, facility directors, school administrators, and control-room operators. It translates complex computer vision events (YOLO detections, ByteTrack associations, and polygon zone evaluations) into intuitive, actionable, human-readable operational security intelligence.

---

## 2. Dashboard Layout & Information Hierarchy

The SOC interface is organized into five primary zones:

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  PERIMETER AWARENESS SOC   🟢 OPERATIONAL   📹 RTSP (Masked)   LIVE   🔔 (3)  │
├──────────────────────────────────────────────────────────────────────────────┤
│  [ People Detected ]   [ Active Alerts ]   [ Occupied Zones ]   [ Status ]   │
├──────────────────────────────────────────────────────────────────────────────┤
│  [Tabs: 📹 Live Surveillance | 📷 Evidence | 📊 Analytics | 🛠️ Diagnostics ]  │
│                                                                              │
│  ┌──────────────────────────────────────┐  ┌──────────────────────────────┐  │
│  │                                      │  │ 🚨 REAL-TIME ALERT CENTER    │  │
│  │                                      │  │ 🔴 HIGH: Crowd Limit Reached │  │
│  │        LIVE SURVEILLANCE FEED        │  │    Courtyard Perimeter       │  │
│  │       (Bounding Boxes & Zones)       │  │    [Acknowledge]             │  │
│  │                                      │  ├──────────────────────────────┤  │
│  │                                      │  │ 🕒 EVENT TIMELINE            │  │
│  └──────────────────────────────────────┘  └──────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Persistent SOC Header
- **Brand Title:** `PERIMETER AWARENESS SOC`
- **System Health Badge:** `🟢 SYSTEM: OPERATIONAL` or `🔴 SYSTEM: STOPPED`
- **Source Indicator:** Displays the active video source. When streaming from an RTSP camera, credentials are automatically masked:
  - Example: `rtsp://***:***@192.168.2.104:8554/live/0`
- **Clock:** Real-time synchronized live clock.
- **Notification Tray Icon (`🔔 X`):** Shows the count of unread security alerts.

### 2.2 Operational KPI Summary Cards
Four non-technical metrics provide instantaneous situational awareness:
1. **People Detected:** Current count of individuals actively detected in the camera view.
2. **Active Alerts:** Count of unacknowledged operational security warnings or violations.
3. **Monitored Zones:** Real-time occupancy status (e.g., `0 / 2 occupied`).
4. **Security Status:** Color-coded threat indicator (`🟢 NORMAL`, `🟠 ELEVATED`, `🔴 HIGH ALERT`, or `⚪ STANDBY`).

---

## 3. Human-Readable Event Translation

Technical pipeline events are automatically converted into clear, natural language:

| Technical Machine Event | Human-Readable SOC Title | Description | Default Severity |
| :--- | :--- | :--- | :--- |
| `OBJECT_ENTERED_ZONE` | 🚪 **Person Entered Zone** | Individual entered a monitored zone perimeter. | `LOW` |
| `OBJECT_LEFT_ZONE` | 🚶 **Person Left Zone** | Individual departed a monitored zone perimeter. | `LOW` |
| `OBJECT_PRESENT_TOO_LONG` | ⏱ **Loitering / Prolonged Stay** | Individual exceeded maximum authorized dwell duration. | `MEDIUM` |
| `OBJECT_COUNT_THRESHOLD` | 👥 **Crowd Limit Reached** | Zone occupancy exceeded authorized safety threshold. | `HIGH` |

---

## 4. Alert Lifecycle & Acknowledgment

Every alert undergoes a strictly managed lifecycle:
1. **NEW (Unacknowledged):**
   - Highlighted with a colored severity border (Red = High, Orange = Medium, Gray = Low).
   - Generates an unread notification in the notification tray.
   - Prominently displays an **[Acknowledge]** action button.
2. **ACKNOWLEDGED:**
   - Once clicked, the alert badge transitions to `✓ ACKNOWLEDGED [Timestamp]`.
   - The unread counter in the header decrements.
   - The alert remains preserved in historical timeline records and audit logs.
3. **Batch Dismissal:**
   - Click **[Mark all as read]** in the notification tray to acknowledge all current notifications simultaneously.

---

## 5. Audio Alert & Browser Chime Behavior

### 5.1 Web Audio Synthesizer
- Uses HTML5 Web Audio API oscillators to generate gentle, discrete audio tones for operators:
  - **HIGH Priority Alerts:** Double alert tone (880 Hz &rarr; 660 Hz).
  - **MEDIUM Priority Alerts:** Single warning tone (550 Hz).
  - **LOW Informational Events:** Silent (no audible distraction).
- **Mute Toggle:** Located in the sidebar (`🔊 Alert Audio Chimes`). When toggled off, audio is muted silently.

### 5.2 Browser Autoplay Limitations
Modern web browsers (Chrome, Edge, Safari) prohibit web applications from playing audio automatically until the operator interacts with the page (click or toggle).
- If the browser blocks automatic audio, click anywhere on the dashboard or toggle the audio switch in the sidebar to grant audio permission.

---

## 6. Live Surveillance & Visual Marking

- **Person Detections:** Clean green bounding boxes with friendly labels (e.g. `Person #02 | 94%`). Raw YOLO class IDs and verbose Python debug strings are completely hidden.
- **Monitored Zones:** Semi-transparent polygon boundaries overlaid on the camera feed:
  - `🟢 Clear`: Zone is unoccupied.
  - `🟠 Active Occupancy`: Zone contains individuals within normal limits.
  - `🔴 Alarm`: Zone has triggered a dwell or crowd alert.

---

## 7. Evidence Archive & Snapshot Inspection

- Navigating to the **📷 Evidence Archive** tab displays visual photographic proof captured automatically by the Alert Engine.
- Each evidence card includes:
  - High-resolution camera snapshot with detection bounding box and zone boundary.
  - Timestamp, zone name, and detected occupants.
  - Expandable **Inspect Evidence** metadata panel.
- If a snapshot file is pending or absent, a clean placeholder badge is rendered without crashing.

---

## 8. Security Analytics & Historical Reporting

- The **📊 Security Analytics** tab aggregates structured events from `outputs/logs/events.jsonl` into executive charts:
  - **KPI Metrics:** Total Events, Entries, Exits, Loitering Alerts, Crowd Alerts, and Evidence Captures.
  - **Events by Severity:** Distribution bar chart (High, Medium, Low).
  - **Activity Distribution by Event Type:** Breakdown of perimeter behaviors.
  - **Monitored Zone Activity Breakdown:** Detailed table reporting event volume per zone.
- If no historical data is logged, a graceful notification is displayed without error.

---

## 9. Source Management & Credential Security

- Available camera sources:
  1. **Recorded Video File** (Demonstration & offline review).
  2. **USB / Integrated Webcam** (Local surveillance).
  3. **Mobile Phone IP / RTSP Camera** (Wireless IP surveillance).
- **Credential Protection:** RTSP URLs containing authentication credentials (e.g., `rtsp://user:pass@host:port/path`) are automatically sanitized into `rtsp://***:***@host:port/path` before display in headers, notifications, or logs.

---

## 10. Technical Diagnostics & System Health

- Located in the **🛠️ System Health** tab.
- Non-technical operators see simple operational health badges:
  - `🟢 Camera Stream: Connected`
  - `🟢 AI Detection: Running (YOLO11n)`
  - `🟢 Tracking Engine: Running (ByteTrack)`
  - `🟢 Event & Alert Engine: Running`
  - `🟢 Audit Logging: Active`
- An expandable **Technical Diagnostics** drawer exposes detailed hardware acceleration metrics (NVIDIA RTX 4060 GPU, CUDA, inference latency ms, FPS) for systems engineers.
