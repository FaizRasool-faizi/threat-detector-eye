# PROJECT STATE: AI Perimeter Awareness Physical Hardware Integration

**Last Updated:** 2026-10-13 21:15 PKT  
**Status Version:** 1.0.0  

---

## 1. Project Purpose
Bridge the existing **AI-Powered Perimeter Situational Awareness System** (Python/OpenCV/YOLO11n/FastAPI) to physical hardware indicators using an **Arduino Nano**. The hardware provides immediate, real-world visual (LED) and auditory (Buzzer) alerts mirroring the tactical threat states detected in camera surveillance zones.

---

## 2. Verified Repository & Environment
- **Active Repository Path:** `D:\Faiz\SMIT\compare\perimeter-awareness`
- **Legacy Path (Verified Inactive/Nonexistent):** `D:\Faiz\SMIT\swera projects\perimeter-awareness`
- **Python Version:** 3.11.x (Active venv at `d:\Faiz\SMIT\compare\perimeter-awareness\.venv`)
- **Computer Vision Pipeline:**
  - Detection: Ultralytics YOLO11n (`models/pretrained/yolo11n.pt`)
  - Tracking: ByteTrack
  - Spatial Analytics: Polygon-based Restricted & Authorized Zones (`configs/zones.yaml`)
  - Threat Engine: Multi-factor scoring (P0 Critical to P4 Info) in `src/analytics/threat_engine.py`
  - Alert Engine: `src/alerts/alert_engine.py` (Dispatches alerts, snapshots, video evidence)
  - Coordinator: `src/cameras/pipeline_coordinator.py`
  - GPU: NVIDIA RTX 4060 Laptop GPU (8GB VRAM) / CUDA 12.x
  - Frontend/Dashboard: React SOC Dashboard with WebSocket live telemetry

---

## 3. Verified Hardware Inventory
| Component | Quantity Available | Status / Verification |
|---|---|---|
| Arduino Nano (ATmega328P variant) | 1 Board | Connected via USB, Port detected, Upload tested & VERIFIED |
| Mini-USB / Micro-USB Cable | 1 Cable | Verified working (Code uploaded successfully) |
| Breadboard | 1 | Confirmed AVAILABLE by user |
| Male-to-Female (MF) Jumper Wires (20cm) | Multiple | Available in kit |
| Male-to-Male (MM) Jumper Wires (20cm) | Multiple | Available in kit |
| Red LED (5mm) | 1 | Verified in photo, inserted in Breadboard Rows 10 & 11 |
| White LED (5mm) | 1+ | Available in kit |
| 220-ohm Resistors | Multiple | Available in kit |
| 5V Active Buzzer | 1 | Confirmed ACTIVE BUZZER ("Remove seal after washing" sticker) |

*Note: In the final sample physical model, a 3-LED panel (Green, Amber, Red) and Buzzer are displayed. In this initial phase, we will validate the complete end-to-end electrical & serial pipeline using the currently available White LED, 220Ω resistor, and 5V buzzer, without requiring immediate purchases.*

---

## 4. Current Hardware Specifications
- **Board:** Arduino Nano (ATmega328P, 5V logic, 16MHz)
- **Buzzer:** 5V Active Buzzer with protective wash seal (internal oscillator, direct HIGH/LOW trigger)
- **Prototyping:** Breadboard confirmed present
- **Upload Status:** VERIFIED DONE (Onboard 'L' LED rapidly blinking at 200ms confirmed by user)

---

## 5. Architectural Integration Strategy
1. **Physical Actuator Layer:** Arduino Nano firmware running non-blocking serial command listener.
2. **Serial Protocol:** 115200 baud USB-UART, newline-terminated ASCII command protocol:
   - `OK\n`: Normal perimeter status (Green LED / Idle).
   - `WARN\n`: Warning / suspicious activity (Amber LED / Strobe).
   - `ALERT\n`: Critical breach / unauthorized intrusion (Red / White LED + Buzzer chirp).
   - `SILENCE\n`: Mute buzzer / manual override.
3. **Python Bridge Layer:** Lightweight, non-blocking asynchronous hardware dispatcher (`src/hardware/arduino_controller.py`) connected to `pipeline_coordinator.py` and `alert_engine.py`.

---

## 6. Pin Assignments (Full Model Specification)
| Pin Label | Function | Connected Component | Current Workbench Status | Final Model Target |
|---|---|---|---|---|
| `D10` | Normal / All Clear Indicator | Green 5mm LED via 220Ω | Planned for 3-LED panel expansion | GREEN (OK) on front panel |
| `D9` | Warning / Suspicious Indicator | Amber/Yellow 5mm LED via 220Ω | Planned for 3-LED panel expansion | AMBER (WARNING) on front panel |
| `D12` | Critical Alert Indicator | Red 5mm LED via 220Ω | **VERIFIED & OPERATIONAL** | RED (ALERT) on front panel |
| `D11` | Audio Alarm | 5V Active Buzzer | **VERIFIED & OPERATIONAL** | BUZZER on front panel |
| `GND` | Common Ground Reference | Common Negative Rail | **VERIFIED WORKING** | Breadboard Ground bus |
| `LED_BUILTIN` (D13)| System Link / Heartbeat | Onboard Nano LED | **VERIFIED** | Firmware status blink |

---

## 7. Progress & Milestone Tracker
- **Stage 1 (Inspect & Document):** DONE
- **Stage 2 (Arduino IDE & Upload Verification):** DONE (Board + Port + Blink verified)
- **Stage 3 (LED Circuit Wiring & Test):** DONE (LED + 220Ω Resistor verified)
- **Stage 4 (Buzzer Verification & Test):** DONE (Simultaneous Buzzer + LED verified with photo)
- **Stage 5 (Python Serial Communication Bridge):** DONE (Firmware, Python controller, and test script created)
- **Stage 6 (AI Perimeter Alert Integration):** DONE (Python controller verified via USB Serial on COM3, all states tested)
- **Stage 7 (End-to-End Live Validation):** IN_PROGRESS (Live pipeline with recorded video / webcam)
- **Stage 8 (Physical Diorama & 3-LED Panel Expansion):** DONE (All 3 LEDs + Buzzer operational on soldered male headers)
- **Completed Milestone:** `HW-008` — Soldered male header migration & full front panel hardware verification passed 100%!

---

## 8. Verified Hardware Baseline (All 8 Wires Active)
| Wire # | Color | From | To | Purpose | Status |
|:---|:---|:---|:---|:---|:---|
| **Wire 1** | **Black** | Arduino Nano `GND` (Pin 4) | Breadboard `Row 11` (a-e) | Master Ground Bus | **VERIFIED** |
| **Wire 2** | **Red / White** | Arduino Nano `D12` (Pin 15) | Breadboard `Row 16` (a-e) | Red Alert LED Signal (via 220Ω to Row 10) | **VERIFIED** |
| **Wire 3** | **Brown** | Arduino Nano `D11` (Pin 14) | Breadboard `Row 22` (a-e) | 5V Buzzer Positive (+) Signal | **VERIFIED** |
| **Wire 4** | **Orange** | Breadboard `Row 11` (GND) | Breadboard `Row 25` (a-e) | Buzzer Negative (-) Ground Bridge | **VERIFIED** |
| **Wire 5** | **Blue** | Arduino Nano `D10` (Pin 13) | Breadboard `Row 7` (a-e) | Blue OK / All Clear LED Signal (via 220Ω to Row 1) | **VERIFIED** |
| **Wire 6** | **Red** | Breadboard `Row 2` | Breadboard `Row 11` (a-e) | Blue LED Ground Bridge | **VERIFIED** |
| **Wire 7** | **Yellow** | Arduino Nano `D9` (Pin 12) | Breadboard `Row 20` (f-j) | Yellow Warning LED Signal (via 220Ω to Row 12) | **VERIFIED** |
| **Wire 8** | **Green** | Breadboard `Row 13` (f-j) | Breadboard `Row 11` (a-e) | Yellow LED Ground Bridge across trough | **VERIFIED** |

- **Port & Baud:** `COM3` @ `115200`
- **Firmware:** `firmware/perimeter_nano/perimeter_nano.ino` (Non-blocking millis timer with watchdog timeout)
- **Status:** 100% READY for Live Tactical AI Computer Vision Alerts!
