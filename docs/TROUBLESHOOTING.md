# Troubleshooting Guide — Perimeter Situational Awareness System

This document provides diagnosis and resolution procedures for common issues across the ingestion, detection, tracking, spatial evaluation, logging, and dashboard layers.

---

## 1. Hardware & GPU Acceleration

### Issue: `CUDA available = False` or PyTorch falls back to CPU
- **Symptoms**: Inference latency increases from ~30ms to >150ms; GPU name shows as `N/A (CPU Only)`.
- **Diagnosis**:
  ```powershell
  .venv\Scripts\python.exe -c "import torch; print('CUDA:', torch.cuda.is_available()); print('Device:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'None')"
  ```
- **Resolution**:
  1. Ensure NVIDIA GeForce RTX drivers are installed and up to date (`nvidia-smi` in terminal).
  2. Verify that PyTorch was installed with CUDA 12.4 support (`torch 2.6.0+cu124`).
  3. Verify `configs/settings.yaml` sets `hardware.device: "cuda:0"`.

---

## 2. Video Ingestion & Camera Feeds

### Issue: `RuntimeError: Failed to open video source: 0`
- **Symptoms**: Pipeline fails to initialize webcam.
- **Resolution**:
  1. Check if another program (e.g. Teams, Zoom, Chrome, Camera app) is currently using the camera. Only one application can access the webcam device simultaneously on Windows.
  2. Check if the camera device index is `1` or `2` instead of `0` (common when an external USB webcam is connected alongside an integrated laptop webcam).
  3. Ensure camera privacy access is enabled under Windows Settings -> Privacy & Security -> Camera.

### Issue: `FileNotFoundError: Video file not found at: ...`
- **Symptoms**: Pipeline cannot locate recorded video.
- **Resolution**:
  1. Verify the file exists under `recordings/input/sample_perimeter.mp4`.
  2. Use forward slashes or raw strings for Windows file paths.

### Issue: RTSP / Mobile Stream Connection Timeout or Drop
- **Symptoms**: Mobile phone camera feed cannot be opened, or disconnects during operation.
- **Resolution**:
  1. Verify that the mobile device and workstation are on the same Wi-Fi network and subnet.
  2. Run the diagnostic tool to identify connection and frame issues:
     ```powershell
     .venv\Scripts\python.exe scripts/test_mobile_stream.py --url rtsp://<mobile-ip>:<port>/live --duration 10
     ```
  3. Test TCP reachability using `Test-NetConnection -ComputerName <mobile-ip> -Port <port>`.
  4. Ensure Windows Defender Firewall allows inbound traffic on the selected port.
  5. The pipeline uses bounded retry logic (`reconnect_attempts` in `configs/settings.yaml`). If Wi-Fi briefly drops, `VideoStream` will attempt bounded reconnects before emitting an EOF/Error.
  6. If latency is high, reduce the mobile app streaming resolution to 720p and set target bitrate to 2 Mbps.
  7. If your mobile RTSP server requires authentication, specify credentials directly in the stream URL: `rtsp://<username>:<password>@<mobile-ip>:<port>/<path>`. Credentials are automatically masked as `rtsp://***:***@...` in all UI cards, logs, and generated validation reports.
  8. For close-up or desk-mounted mobile camera setups, a standing or walking person's feet naturally fall near the bottom edge of the frame (Y ≈ 0.95–0.99). Ensure floor-level polygon zones extend to Y = 0.99 so bottom-center reference points reliably register zone transitions.

---

## 3. Polygon Zones & Spatial Evaluation

### Issue: Detections are visually inside a zone but no events trigger
- **Symptoms**: Persons are in the zone area, but occupancy remains 0.
- **Diagnosis**: The system evaluates zone membership using the **bottom-center** footprint of the bounding box (`(x1 + x2) / 2, y2`), rather than the box center or top-left.
- **Resolution**:
  1. Ensure the bottom edge of the person's feet touches the polygon.
  2. For normalized polygons, ensure coordinates are properly enclosed in `[0.0, 1.0]`.

---

## 4. Logging & Snapshot Evidence

### Issue: `PermissionError` when writing to logs or snapshots
- **Symptoms**: EventLogger fails to write to `logs/events.csv` or `logs/events.json`.
- **Resolution**:
  1. Verify that `logs/events.csv` is not open in Microsoft Excel with an exclusive write lock.
  2. Close Excel or external file viewers while running the live pipeline.

---

## 5. Streamlit Dashboard

### Issue: Streamlit port conflict (`Port 8501 is already in use`)
- **Symptoms**: Streamlit dashboard fails to bind to port 8501.
- **Resolution**:
  ```powershell
  # Find process occupying port 8501
  netstat -ano | findstr 8501
  # Stop process by PID if necessary
  taskkill /PID <PID> /F
  # Or run on alternate port
  .venv\Scripts\streamlit.exe run dashboard/app.py --server.port 8502
  ```
