# CHANGELOG: Arduino Integration

All notable changes, file additions, hardware validations, and firmware iterations will be recorded here.

---

## [0.1.0] - 2026-10-13

### Added
- **`DOC-001`**: Created comprehensive persistent documentation suite in `docs/arduino-integration/`:
  - `PROJECT_STATE.md`: Central source of truth for hardware specifications, pinouts, and project state.
  - `TASK_TRACKER.md`: Granular step-by-step checklist with test criteria and evidence tracking.
  - `SESSION_LOG.md`: Chronological log of decisions, tests, and actions.
  - `WIRING_GUIDE.md`: Pinouts, polarity rules, schematics, and safety checklists.
  - `ARDUINO_INTEGRATION_PLAN.md`: System dataflow, ASCII protocol specification, and non-blocking architecture.
  - `CHANGELOG.md`: Versioned log of all modifications.

### Verified
- **Workspace Verification**: Confirmed active workspace repository at `d:\Faiz\SMIT\compare\perimeter-awareness`.
- **Arduino IDE & Firmware Upload**: Verified code compilation and upload to Arduino Nano via USB (Flash usage: 922 bytes).
- **Stage 3 Verified (`HW-002`, `HW-003`, `HW-004`)**: 5mm LED circuit with 220Ω current-limiting resistor verified on breadboard. Digital Pin D12 control verified with photo evidence showing bright illumination.

---

## [0.2.0] - 2026-10-13

### Verified
- **Stage 4 Verified (`HW-005`, `HW-006`)**: 5V Active Buzzer wired on Pin D11 and common ground. Simultaneous operation with 5mm LED verified with photo evidence showing active synchronized alert audio and visual strobe.

---

## [0.3.0] - 2026-10-13

### Added
- **`SW-001`**: Production Arduino Nano firmware in `firmware/perimeter_nano/perimeter_nano.ino` implementing non-blocking `millis()` timing and ASCII serial protocol (`OK`, `WARN`, `ALERT`, `SILENCE`, `TEST`).
- **`SW-002`**: Asynchronous `ArduinoController` in `src/hardware/arduino_controller.py` with auto COM-port discovery, queue deduplication, and auto-reconnect.
- **`INT-001`**: Integrated `ArduinoController` into `pipeline_coordinator.py` frame telemetry and updated `configs/settings.yaml` with hardware settings. Created standalone verification script `scripts/test_arduino_alerts.py`.
