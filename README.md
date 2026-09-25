# AI-Powered Perimeter Situational Awareness System

## 1. Executive Overview
The **AI-Powered Perimeter Situational Awareness System** is a real-time, non-identifying Computer Vision situational-awareness research and monitoring framework. It ingests video streams (recorded MP4, local webcam, or IP cameras), detects objects using deep learning, tracks object continuity, evaluates spatial relationships against configurable polygon zones, and triggers automated events and visual alerts.

> **Privacy & Ethics Mandate:** This system is strictly non-identifying. It does **not** employ facial recognition, face matching, person re-identification, or biometric profiling. Track IDs represent temporary spatial-temporal continuity for zone calculations only.

---

## 2. Approved System Architecture
```text
Video Source (MP4 / Camera)
         ↓
    OpenCV Frame Ingestion
         ↓
  Pretrained YOLO Detector (GPU)
         ↓
       ByteTrack
         ↓
   Polygon Zone Engine
         ↓
     Event Engine (Entry, Exit, Dwell, Count)
         ↓
     Alert Engine & Snapshot Capture
         ↓
   Structured Logger (CSV / JSON)
         ↓
 Streamlit Operational Dashboard
```

---

## 3. Directory Structure
```text
perimeter-awareness/
├── .gitignore
├── README.md
├── requirements.txt
├── configs/
│   ├── settings.yaml          # Core hardware, detection, and tracking settings
│   ├── zones.yaml             # Configurable polygon coordinates and zone definitions
│   └── events.yaml            # Thresholds, cooldowns, and event rules
├── data/
│   ├── raw/                   # Raw input data
│   ├── processed/             # Processed datasets
│   └── samples/               # Deterministic test images / video clips
├── models/
│   ├── pretrained/            # Pretrained YOLO weights (e.g. yolov8n.pt)
│   └── custom/                # Fine-tuned weights (if future need is verified)
├── src/
│   ├── input/                 # Video stream & camera ingestion
│   ├── detection/             # Object detection wrappers & inferences
│   ├── tracking/              # ByteTrack continuity tracking
│   ├── zones/                 # Polygon zone math (Point-in-Polygon)
│   ├── events/                # Event state machine (Entry, Exit, Dwell, Count)
│   ├── alerts/                # Visual alerts and snapshot dispatch
│   ├── logging/               # Structured CSV / JSON / File logger
│   └── utils/                 # Visualizers, geometry, and config loaders
├── dashboard/                 # Streamlit situational awareness dashboard
├── recordings/
│   ├── input/                 # Source video recordings
│   └── demo/                  # Prepared demo clips
├── outputs/
│   ├── videos/                # Exported annotated videos
│   ├── snapshots/             # Event-triggered image snapshots
│   └── reports/               # Generated situational summaries
├── logs/                      # System logs & event log streams
├── tests/                     # Unit and integration test suites
└── notebooks/                 # Investigative and analysis notebooks
```

---

## 4. Hardware & Runtime Environment
- **Platform:** Windows 11 Pro 64-bit
- **Python Runtime:** Python 3.11.9 Virtual Environment (`.venv`)
- **Acceleration:** NVIDIA GeForce RTX 4060 Laptop GPU (8GB VRAM)
- **NVIDIA Driver:** 580.97 (CUDA 13.0 compatible)
- **Inference Engine:** PyTorch CUDA + Ultralytics YOLO

---

## 5. Implementation Roadmap
1. [x] **TASK-01:** Workspace Initialization, Git Repository, Directory Skeleton, Python 3.11 `.venv`.
2. [ ] **TASK-02:** Dependency Specification & CUDA-enabled PyTorch Verification.
3. [ ] **TASK-03:** Pretrained YOLO Model Ingestion & Image Detection Verification.
4. [ ] **TASK-04:** Video Stream Pipeline & Real-Time Frame Detection.
5. [ ] **TASK-05:** ByteTrack Object Tracking & ID Continuity Verification.
6. [ ] **TASK-06:** Configurable Polygon Zones & Point-in-Polygon Engine.
7. [ ] **TASK-07:** Event Engine (Zone Entry, Zone Exit, Dwell Time, Crowd Count).
8. [ ] **TASK-08:** Alert Engine & Event Snapshot Automation.
9. [ ] **TASK-09:** Structured Event Logging (CSV & JSON).
10. [ ] **TASK-10:** End-to-End Pipeline Integration & Benchmark.
11. [ ] **TASK-11:** Streamlit Situational Awareness Dashboard.
12. [ ] **TASK-12:** Test Suite, Validation, Optimization & Final Demo.
