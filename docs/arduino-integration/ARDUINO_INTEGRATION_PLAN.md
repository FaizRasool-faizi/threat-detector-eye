# ARDUINO INTEGRATION PLAN: AI Perimeter Situational Awareness System

**Architecture Document**  
**Version:** 1.0.0  
**Target Board:** Arduino Nano (ATmega328P)  

---

## 1. High-Level Concept & Dataflow

The AI Perimeter Awareness system detects people, vehicles, drones, and contraband weapons using YOLO11n and tracks their coordinates inside predefined spatial zones (e.g., Authorized Zone vs. Restricted Zone).

```
┌─────────────────────────────────┐
│     Live Camera / Video Stream  │
└────────────────┬────────────────┘
                 │ Frames (RTSP / USB / File)
                 ▼
┌─────────────────────────────────┐
│  YOLO11n + ByteTrack Inference  │ (GPU RTX 4060)
└────────────────┬────────────────┘
                 │ Tracked Objects (Bounding Boxes & IDs)
                 ▼
┌─────────────────────────────────┐
│ ZoneManager & ThreatEngine      │
│ - Restricted Zone Breach?       │
│ - Threat Priority (P0 - P4)     │
└────────────────┬────────────────┘
                 │ PerimeterEvent / ThreatAssessment
                 ▼
┌─────────────────────────────────┐
│          AlertEngine            │
│ - Decides alert trigger         │
│ - Saves Evidence Snapshot/Clip  │
└───────┬─────────────────────────┘
        │
        ├──────────────────────────────┐
        │                              │
        ▼                              ▼
┌───────────────────────────┐  ┌───────────────────────────────────┐
│ WebSocket Telemetry       │  │ ArduinoController (PySerial Bridge)│
│ -> React SOC Dashboard    │  │ - Non-blocking USB Serial (115200) │
└───────────────────────────┘  └───────────────┬───────────────────┘
                                               │ USB Serial Signal
                                               ▼
                               ┌───────────────────────────────────┐
                               │       Arduino Nano Board          │
                               │ - D12: Alert LED                  │
                               │ - D11: Audible Alarm Buzzer       │
                               │ - D13: Heartbeat / Link OK LED    │
                               └───────────────────────────────────┘
```

---

## 2. Serial Communication Protocol (USB-UART)

### Baud Rate: `115200`
A higher baud rate minimizes serial write latency so video frame processing is never held up.

### Command Format
Single-line ASCII commands ending with newline (`\n`):

| Command | Condition in AI Pipeline | Hardware Action |
|---|---|---|
| `OK\n` | All zones clear, no active threats | LED OFF, Buzzer OFF, Onboard LED steady heart-pulse |
| `WARN\n` | Elevated / Suspicious activity (P2 / P3) | LED slow blink (500ms cycle), Buzzer silent |
| `ALERT\n` | Unauthorized intrusion / Weapon / P0 / P1 breach | LED rapid strobe (100ms cycle), Buzzer pulses |
| `TEST\n` | Self-test command upon initialization | 2 quick LED flashes and 1 chirp |

### Heartbeat & Auto-Recovery
- If Python loses connection to Arduino, Python logs a warning and retries in the background without crashing the video pipeline.
- If Arduino stops receiving commands for more than 5 seconds, it automatically transitions back to a safe idle state (`OK`).

---

## 3. Safe, Non-Blocking Architecture
In `src/hardware/arduino_controller.py`:
- Runs serial communication in a separate worker thread or non-blocking async task.
- Drops duplicate commands (e.g., sending `ALERT` only once when breach begins, rather than flooding the serial port every single video frame).
- Gracefully handles USB disconnection (e.g. wire pulled or COM port reset).
