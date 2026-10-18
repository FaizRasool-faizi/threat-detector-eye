# AUTONOMOUS AGENTIC PERIMETER DEFENSE & WIRELESS DISPATCH SYSTEM
## Master Implementation Roadmap & Step-by-Step Plan
**Prepared for:** Faiz Boss  
**Date:** October 1, 2026  
**System:** Perimeter Awareness Tactical SOC Console (v2.5)  
**Status:** Ready for Execution (Morning Kickoff)

---

## 1. Executive Vision & Architecture

The objective of this milestone is to transform the **Perimeter Awareness System** from an alert-display dashboard into a **Fully Autonomous, Closed-Loop Multi-Agent Defense Platform**.

Under this system, AI agents autonomously monitor camera feeds, evaluate threat severity, resolve proximity to active patrol squads, dispatch authentic military-grade wireless radio transmissions with audio callouts, prompt on-duty guards for field status updates, and compile automated After-Action Reports (AAR).

```text
[ COMPUTER VISION PIPELINE ]
  YOLO11 Detection + ByteTrack + Polygon Zone & Tripwire Engine
                    │
                    ▼
[ AGENT 1: PERIMETER OBSERVER AGENT ]
  Filters routine transit; flags weapon, vehicle, pacing, or sterile zone breach
                    │
                    ▼
[ AGENT 2: TACTICAL DISPATCHER AGENT (GUARDIAN-7) ]
  Evaluates threat matrix, checks roster, resolves closest on-duty squad, manages cooldown
                    │
                    ▼
[ AGENT 3: WIRELESS RADIO COMMS AGENT ]
  Broadcasts tactical radio chirp, speaks voice dispatch (TTS), dispatches encrypted digital payload
                    │
                    ▼
[ ON-DUTY FIELD PATROL SQUAD (Alpha, Bravo, Delta) ]
  Squad intercepts target at sector coordinates, neutralizes threat
                    │
                    ▼
[ AGENT 4: POST-INCIDENT DEBRIEF & REPORTING AGENT ]
  Prompts squad lead for report; ingests voice/text resolution; compiles After-Action Report (AAR)
```

---

## 2. Existing Foundation (What is already built)

- **`src/agents/tactical_soc_agent.py`:**
  - `DutyTeam` dataclass with callsigns, frequencies, lead officers, and sector assignments.
  - Default roster: `UNIT-ALPHA` (Sgt. Tariq Khan), `UNIT-BRAVO` (Officer Bilal Raza), `UNIT-DELTA-AIR` (Operator Hamza Malik).
  - Threat categorization (`WEAPON`, `TRIPWIRE_BREACH`, `RESTRICTED_ZONE`, `VEHICLE`, `OBJECT`).
  - 25-second intelligent deduplication and cooldown mechanism.
  - Tactical military transmission generator (`ALL STATIONS BREAK-BREAK...`).
- **`src/api/routers/agents.py`:**
  - REST endpoints for status, duty roster, dispatches, and manual drill simulations.
- **`src/utils/audio.ts`:**
  - Web Audio API synthesizer for critical sirens, target lock, and drone scrambles.

---

## 3. Step-by-Step Implementation Milestones

### Phase 1: Real-Time Event-to-Agent Pipeline Linkage
*Goal: Wire the Computer Vision pipeline directly to the Tactical Dispatcher Agent so real breaches trigger autonomous evaluation without manual clicks.*

- [ ] **Step 1.1:** Connect `PipelineCoordinator._process_camera_step` to `tactical_agent.evaluate_and_dispatch()`.
- [ ] **Step 1.2:** Map live YOLO detections (weapon detected, tripwire crossed, sterile zone entry) into structured agent evaluation inputs.
- [ ] **Step 1.3:** Broadcast `AGENT_WIRELESS_DISPATCH` payloads across FastAPI WebSockets (`/api/v1/ws/telemetry`).
- [ ] **Step 1.4:** Ensure background sample demo videos remain suppressed from firing live radio dispatches.

---

### Phase 2: Tactical Wireless Comms & Radio Audio Engine
*Goal: Give the AI Agent an authentic voice and tactical radio audio presence on both frontend and backend.*

- [ ] **Step 2.1:** **Tactical PTT Radio Chirp:** Add realistic walkie-talkie start/end squelch and chirp tones using Web Audio API in `audio.ts`.
- [ ] **Step 2.2:** **Text-to-Speech (TTS) Voice Dispatch:** Integrate browser `speechSynthesis` or edge TTS with radio static/bandpass filter effect so the agent speaks the dispatch aloud:
  > *"All stations break-break. This is Guardian-7 SOC AI. Unit-Alpha, confirm red box intrusion at Sector North. Intercept immediately on VHF Channel 04."*
- [ ] **Step 2.3:** **Digital Webhook Uplink (Optional):** Provide outbound webhook bridge (Telegram / WhatsApp / Discord / Push Notification) to send target photo snapshot, timestamp, and GPS coordinates to guard devices.

---

### Phase 3: Tactical Wireless Comms HUD on Frontend
*Goal: Provide a state-of-the-art Command & Control interface for monitoring live radio channels and patrol squads.*

- [ ] **Step 3.1:** Create `TacticalRadioCommsBar.tsx` or slide-over drawer showing:
  - Active Radio Channel Frequency indicator (e.g. `VHF 154.250 MHz [LIVE]`).
  - Radio Waveform Visualizer reacting to agent speech.
  - Live Duty Roster cards showing officer photos, sector status, and current assignment (`ON_PATROL`, `ENGAGED`, `RESPONDING`).
- [ ] **Step 3.2:** Build **Live Radio Transmission Log** displaying rolling chronological transcripts of agent callouts.
- [ ] **Step 3.3:** Add manual Radio Broadcast Drill button allowing the SOC operator to manually key the mic.

---

### Phase 4: Post-Incident Debrief & Guard Reporting Flow
*Goal: Close the loop after an interception—collect the guard's field report and log an official After-Action Report (AAR).*

- [ ] **Step 4.1:** **Automated Guard Query Prompt:** 30 seconds after dispatch, the agent prompts:
  > *"Unit-Alpha, Guardian-7. Confirm target apprehension status and sector integrity."*
- [ ] **Step 4.2:** **Guard Response Modal & Audio Input:**
  - Create `GuardDebriefModal.tsx` allowing the operator or guard to select resolution:
    - `TARGET_APPREHENDED`
    - `FALSE_ALARM_VERIFIED` (wildlife, weather, authorized personnel)
    - `SUSPECT_FLED_PERIMETER`
    - `ESCALATION_REQUIRED`
  - Support text notes and optional voice-to-text input.
- [ ] **Step 4.3:** **After-Action Report (AAR) Generator:**
  - Agent compiles intruder speed, dwell duration, entry/exit timestamp, snapshot image, radio dispatch transcript, and guard resolution notes into a structured JSON/PDF incident dossier.
  - Automatically transitions incident state to `RESOLVED` or `FALSE_ALARM` in SQLite.

---

### Phase 5: End-to-End Verification & Field Drills
*Goal: Rigorous testing to ensure 100% reliability, zero audio glitching, and accurate logging.*

- [ ] **Step 5.1:** Unit tests for `TacticalSOCAgent` evaluation and cooldown logic (`tests/test_tactical_agent.py`).
- [ ] **Step 5.2:** Test full automated flow: Camera Breach → Agent Evaluation → Radio Chirp & Voice Dispatch → Roster Update → Guard Debrief → Closed Incident.
- [ ] **Step 5.3:** Validate on live physical webcam / mobile RTSP stream.

---

## 4. Morning Kickoff Quick-Start Commands

When you return in the morning, Faiz Boss, we will execute in this order:

```bash
# 1. Start Backend Tactical Gateway
.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 0.0.0.0 --port 8001

# 2. Start Frontend Tactical Console
cd frontend && npm run dev

# 3. We will begin directly with Phase 1 & Phase 2 implementation
```

---
*Plan created and locked for Faiz Boss. Rest well tonight—everything is structured and ready for action in the morning!*
