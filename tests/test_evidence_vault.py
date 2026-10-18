"""Comprehensive tests for Forensic Evidence Vault & Short Video Clip Recorder.

Covers:
1. Circular RollingVideoBuffer (memory buffering, overflow pruning, temporal slicing, thread safety)
2. Dual-image snapshot capture (full scene + 20% margin padded intruder portrait crop)
3. Snapshot & crop retention policies and sub-50ms latency validation
4. Asynchronous and synchronous VideoEvidenceRecorder MP4 clip generation and validation
5. Video retention policy and forensic watermark overlays
6. AlertEngine evidence bundle creation and SQLite WAL IncidentRecord persistence
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import time
from typing import List
import cv2
import numpy as np
import pytest

from src.alerts.alert_engine import AlertDecision, AlertEngine
from src.alerts.snapshot_manager import SnapshotManager, SnapshotResult
from src.alerts.video_recorder import (
    BufferedFrame,
    EvidenceBundle,
    RollingVideoBuffer,
    VideoEvidenceRecorder,
)
from src.events.event_engine import PerimeterEvent
from src.storage.db_manager import DatabaseManager
from src.storage.models import IncidentRecord


@pytest.fixture
def temp_vault_dir(tmp_path: Path) -> Path:
    """Isolated temporary directory for test evidence artifacts."""
    vault_dir = tmp_path / "test_evidence_vault"
    vault_dir.mkdir(parents=True, exist_ok=True)
    yield vault_dir
    shutil.rmtree(vault_dir, ignore_errors=True)


@pytest.fixture
def synthetic_frame() -> np.ndarray:
    """Deterministic synthetic test frame (640x480)."""
    frame = np.full((480, 640, 3), 90, dtype=np.uint8)
    # Draw a simulated intruder figure in the center
    cv2.rectangle(frame, (250, 150), (350, 380), (0, 0, 220), -1)
    cv2.circle(frame, (300, 180), 30, (200, 180, 150), -1)
    return frame


@pytest.fixture
def frame_sequence(synthetic_frame: np.ndarray) -> List[np.ndarray]:
    """Generate a sequence of 25 distinct synthetic frames."""
    frames = []
    for i in range(25):
        f = synthetic_frame.copy()
        cv2.putText(f, f"F:{i:03d}", (30, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        frames.append(f)
    return frames


# =============================================================================
# 1. ROLLING VIDEO BUFFER TESTS
# =============================================================================

def test_rolling_buffer_append_and_retrieve(synthetic_frame: np.ndarray) -> None:
    """Test buffer append, length tracking, and frame retrieval."""
    buf = RollingVideoBuffer(max_frames=10, max_duration_seconds=5.0)
    assert len(buf) == 0
    assert buf.get_latest_frame() is None

    for i in range(5):
        buf.append(synthetic_frame, timestamp=float(i), frame_idx=i)

    assert len(buf) == 5
    latest = buf.get_latest_frame()
    assert latest is not None
    assert latest.frame_idx == 4
    assert latest.timestamp == 4.0

    frames = buf.get_frames(count=3)
    assert len(frames) == 3
    assert frames[0].frame_idx == 2
    assert frames[-1].frame_idx == 4


def test_rolling_buffer_max_frames_constraint(synthetic_frame: np.ndarray) -> None:
    """Test that buffer strictly enforces max_frames and drops oldest frames."""
    max_cap = 8
    buf = RollingVideoBuffer(max_frames=max_cap, max_duration_seconds=10.0)

    for i in range(20):
        buf.append(synthetic_frame, timestamp=float(i), frame_idx=i)

    assert len(buf) == max_cap
    frames = buf.get_frames()
    assert len(frames) == max_cap
    assert frames[0].frame_idx == 12
    assert frames[-1].frame_idx == 19


def test_rolling_buffer_temporal_slice(synthetic_frame: np.ndarray) -> None:
    """Test extracting a specific time window from buffer."""
    buf = RollingVideoBuffer(max_frames=50, max_duration_seconds=10.0)
    for i in range(20):
        buf.append(synthetic_frame, timestamp=10.0 + (i * 0.1), frame_idx=i)

    # Slice between 10.5s and 11.2s
    sliced = buf.get_slice(start_time=10.5, end_time=11.2)
    assert len(sliced) == 8
    assert sliced[0].frame_idx == 5
    assert sliced[-1].frame_idx == 12


def test_rolling_buffer_thread_safety(synthetic_frame: np.ndarray) -> None:
    """Test that concurrent multi-threaded appends and reads do not cause race conditions."""
    buf = RollingVideoBuffer(max_frames=50, max_duration_seconds=5.0)

    def writer(thread_id: int):
        for i in range(50):
            buf.append(synthetic_frame, timestamp=time.time(), frame_idx=(thread_id * 100) + i)
            time.sleep(0.001)

    def reader():
        for _ in range(50):
            _ = buf.get_frames(10)
            time.sleep(0.001)

    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = [
            executor.submit(writer, 1),
            executor.submit(writer, 2),
            executor.submit(writer, 3),
            executor.submit(reader),
            executor.submit(reader),
        ]
        for f in futures:
            f.result()

    assert len(buf) <= 50
    assert len(buf) > 0


# =============================================================================
# 2. DUAL-IMAGE SNAPSHOT & INTRUDER CROP TESTS
# =============================================================================

def test_crop_extraction_with_20_percent_margin(synthetic_frame: np.ndarray) -> None:
    """Test crop extraction applies 20% margin padding and clamps properly."""
    sm = SnapshotManager(crop_padding_pct=0.20)
    # Box: width=100 (250 to 350), height=230 (150 to 380)
    box = [250.0, 150.0, 350.0, 380.0]
    crop = sm.extract_crop(synthetic_frame, box, padding_pct=0.20)

    assert crop is not None
    ch, cw = crop.shape[:2]
    # Expected pad_x = 100 * 0.20 = 20 -> width = 100 + 40 = 140
    # Expected pad_y = 230 * 0.20 = 46 -> height = 230 + 92 = 322
    assert cw == 140
    assert ch == 322


def test_crop_extraction_edge_clamping(synthetic_frame: np.ndarray) -> None:
    """Test crop bounding boxes touching frame borders are safely clamped."""
    sm = SnapshotManager(crop_padding_pct=0.25)
    # Box near top-left: [5, 5, 80, 80]
    box = [5.0, 5.0, 80.0, 80.0]
    crop = sm.extract_crop(synthetic_frame, box)
    assert crop is not None
    # x1 and y1 should clamp at 0
    assert crop.shape[0] > 0
    assert crop.shape[1] > 0


def test_dual_snapshot_capture_files_and_speed(temp_vault_dir: Path, synthetic_frame: np.ndarray) -> None:
    """Test dual-image capture creates both full snapshot and crop, within 50ms."""
    snap_dir = temp_vault_dir / "snapshots"
    crop_dir = snap_dir / "crops"
    sm = SnapshotManager(output_dir=snap_dir, crop_output_dir=crop_dir, jpeg_quality=90)

    ev = PerimeterEvent(
        timestamp=100.0,
        frame_idx=500,
        event_type="OBJECT_ENTERED_ZONE",
        severity="HIGH",
        zone_id="zone_sterile",
        zone_name="Sterile Fence",
        track_id=4,
        details={"box": [250, 150, 350, 380]},
    )

    t0 = time.perf_counter()
    result = sm.save_snapshot(synthetic_frame, ev)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert result.success is True
    assert result.filepath is not None
    assert result.thumbnail_path is not None
    assert Path(result.filepath).exists()
    assert Path(result.thumbnail_path).exists()
    assert "_crop.jpg" in result.thumbnail_path

    # Verify OpenCV decode on both
    full_img = cv2.imread(result.filepath)
    crop_img = cv2.imread(result.thumbnail_path)
    assert full_img is not None
    assert crop_img is not None
    assert full_img.shape == synthetic_frame.shape
    assert crop_img.shape[0] < full_img.shape[0]
    assert crop_img.shape[1] < full_img.shape[1]

    # Performance constraint: sub-50ms execution
    assert elapsed_ms < 50.0, f"Dual snapshot took {elapsed_ms:.2f}ms (expected < 50ms)"


def test_snapshot_and_crop_retention_policy(temp_vault_dir: Path, synthetic_frame: np.ndarray) -> None:
    """Test retention policy prunes both full snapshots and cropped thumbnails."""
    snap_dir = temp_vault_dir / "retention_snaps"
    crop_dir = snap_dir / "crops"
    max_retention = 5
    sm = SnapshotManager(
        output_dir=snap_dir,
        crop_output_dir=crop_dir,
        max_files=max_retention,
    )

    for i in range(12):
        ev = PerimeterEvent(
            timestamp=float(i),
            frame_idx=i,
            event_type="OBJECT_PRESENT_TOO_LONG",
            severity="HIGH",
            zone_id="z1",
            zone_name="Perimeter Fence",
            track_id=i,
            details={"box": [100, 100, 200, 200]},
        )
        sm.save_snapshot(synthetic_frame, ev)

    full_snaps = list(snap_dir.glob("*.jpg"))
    crops = list(crop_dir.glob("*.jpg"))

    assert len(full_snaps) <= max_retention
    assert len(crops) <= max_retention


# =============================================================================
# 3. VIDEO EVIDENCE RECORDER TESTS
# =============================================================================

def test_video_recorder_sync_clip_generation(
    temp_vault_dir: Path, frame_sequence: List[np.ndarray]
) -> None:
    """Test synchronous MP4 evidence clip encoding and OpenCV validity."""
    clips_dir = temp_vault_dir / "clips"
    recorder = VideoEvidenceRecorder(output_dir=clips_dir, target_fps=25.0, burn_watermark=True)

    ev = PerimeterEvent(
        timestamp=50.0,
        frame_idx=125,
        event_type="APPROACH_VELOCITY_CRITICAL",
        severity="HIGH",
        zone_id="fence_north",
        zone_name="North Fence",
        track_id=8,
        details={"threat_level": "P0", "threat_score": 92.5},
    )

    clip_path = recorder.record_clip_sync(ev, frame_sequence)
    assert clip_path is not None
    assert Path(clip_path).exists()
    assert clip_path.endswith(".mp4")

    # Validate with OpenCV VideoCapture
    cap = cv2.VideoCapture(clip_path)
    assert cap.isOpened()
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()

    assert total_frames == len(frame_sequence)
    assert fps == pytest.approx(25.0, abs=1.0)
    assert w == 640
    assert h == 480
    recorder.shutdown()


def test_video_recorder_async_non_blocking(
    temp_vault_dir: Path, frame_sequence: List[np.ndarray]
) -> None:
    """Test asynchronous clip recording returns Future immediately and finishes in background."""
    clips_dir = temp_vault_dir / "async_clips"
    recorder = VideoEvidenceRecorder(output_dir=clips_dir, target_fps=25.0)

    ev = PerimeterEvent(
        timestamp=60.0,
        frame_idx=200,
        event_type="PERIMETER_RECON_PACING",
        severity="MEDIUM",
        zone_id="zone_buffer",
        zone_name="Sterile Buffer",
        track_id=3,
        details={"threat_level": "P2", "threat_score": 62.0},
    )

    callback_called = []

    def on_complete(path: str):
        callback_called.append(path)

    t0 = time.perf_counter()
    future = recorder.record_clip_async(ev, frame_sequence, callback=on_complete)
    dispatch_time_ms = (time.perf_counter() - t0) * 1000.0

    # Dispatching async task must be practically instantaneous (< 15ms)
    assert dispatch_time_ms < 15.0

    # Wait for completion
    saved_path = future.result(timeout=5.0)
    assert saved_path is not None
    assert Path(saved_path).exists()
    assert len(callback_called) == 1
    assert callback_called[0] == saved_path
    recorder.shutdown()


def test_video_recorder_from_buffer(
    temp_vault_dir: Path, frame_sequence: List[np.ndarray]
) -> None:
    """Test recording an evidence clip directly from RollingVideoBuffer."""
    clips_dir = temp_vault_dir / "buffer_clips"
    recorder = VideoEvidenceRecorder(output_dir=clips_dir, target_fps=25.0)
    buf = RollingVideoBuffer(max_frames=100)

    for i, frm in enumerate(frame_sequence):
        buf.append(frm, timestamp=10.0 + (i * 0.04), frame_idx=i)

    ev = PerimeterEvent(
        timestamp=11.0,
        frame_idx=25,
        event_type="OBJECT_ENTERED_ZONE",
        severity="HIGH",
        zone_id="sterile_zone",
        zone_name="Sterile Buffer Zone",
        track_id=1,
    )

    clip_path = recorder.record_from_buffer(ev, buf, total_duration=1.0, async_mode=False)
    assert clip_path is not None
    assert Path(clip_path).exists()
    recorder.shutdown()


def test_video_recorder_retention_policy(
    temp_vault_dir: Path, frame_sequence: List[np.ndarray]
) -> None:
    """Test that max_clips constraint auto-purges oldest video clips."""
    clips_dir = temp_vault_dir / "retention_clips"
    max_clips = 3
    recorder = VideoEvidenceRecorder(output_dir=clips_dir, target_fps=25.0, max_clips=max_clips)

    for i in range(6):
        ev = PerimeterEvent(
            timestamp=float(i),
            frame_idx=i * 10,
            event_type="OBJECT_PRESENT_TOO_LONG",
            severity="HIGH",
            zone_id="z_core",
            zone_name="Inner Core",
            track_id=i,
        )
        recorder.record_clip_sync(ev, frame_sequence[:10])

    clips = list(clips_dir.glob("*.mp4"))
    assert len(clips) <= max_clips
    recorder.shutdown()


# =============================================================================
# 4. END-TO-END ALERT ENGINE & EVIDENCE VAULT INTEGRATION
# =============================================================================

def test_alert_engine_evidence_vault_integration(
    temp_vault_dir: Path, frame_sequence: List[np.ndarray]
) -> None:
    """Test AlertEngine produces full snapshot, crop, video clip, and EvidenceBundle."""
    snap_dir = temp_vault_dir / "ae_snaps"
    clips_dir = temp_vault_dir / "ae_clips"

    sm = SnapshotManager(output_dir=snap_dir, crop_output_dir=snap_dir / "crops")
    recorder = VideoEvidenceRecorder(output_dir=clips_dir, target_fps=25.0)
    buf = RollingVideoBuffer(max_frames=50)

    for i, frm in enumerate(frame_sequence):
        buf.append(frm, timestamp=float(i), frame_idx=i)

    config = {
        "alerts": {"enabled": True},
        "events": {
            "APPROACH_VELOCITY_CRITICAL": {
                "enabled": True,
                "severity": "HIGH",
                "trigger_alert": True,
                "capture_snapshot": True,
            }
        },
    }

    engine = AlertEngine(
        config=config,
        snapshot_manager=sm,
        video_recorder=recorder,
        video_buffer=buf,
    )

    ev = PerimeterEvent(
        timestamp=20.0,
        frame_idx=20,
        event_type="APPROACH_VELOCITY_CRITICAL",
        severity="HIGH",
        zone_id="zone_perimeter",
        zone_name="Perimeter Boundary",
        track_id=9,
        details={"box": [250, 150, 350, 380], "speed_px_per_sec": 420.0},
    )

    current_frame = frame_sequence[-1]
    decision: AlertDecision = engine.process_event(ev, frame=current_frame)

    assert decision.alert_triggered is True
    assert decision.snapshot_requested is True
    assert decision.snapshot_path is not None
    assert decision.thumbnail_path is not None
    assert decision.video_clip_path is not None
    assert decision.evidence_bundle is not None

    bundle = decision.evidence_bundle
    assert isinstance(bundle, EvidenceBundle)
    assert bundle.snapshot_path == decision.snapshot_path
    assert bundle.thumbnail_path == decision.thumbnail_path
    assert bundle.video_clip_path == decision.video_clip_path

    # Verify files on disk
    assert Path(decision.snapshot_path).exists()
    assert Path(decision.thumbnail_path).exists()
    # Video writing is async, wait up to 2 seconds for worker completion
    t_end = time.time() + 2.0
    while time.time() < t_end and not Path(decision.video_clip_path).exists():
        time.sleep(0.05)
    assert Path(decision.video_clip_path).exists()

    recorder.shutdown()


def test_sqlite_incident_record_evidence_persistence(
    temp_vault_dir: Path, synthetic_frame: np.ndarray
) -> None:
    """Test that IncidentRecord links evidence paths and persists into SQLite WAL database."""
    db_path = temp_vault_dir / "test_evidence.db"
    db_manager = DatabaseManager(db_path=db_path)

    ev = PerimeterEvent(
        timestamp=1700000000.0,
        frame_idx=750,
        event_type="APPROACH_VELOCITY_CRITICAL",
        severity="HIGH",
        zone_id="zone_core",
        zone_name="Core Security Area",
        track_id=15,
        details={"box": [200, 100, 300, 250], "camera_id": "cam_01"},
    )

    decision = AlertDecision(
        event=ev,
        alert_triggered=True,
        snapshot_requested=True,
        severity="HIGH",
        severity_color=(0, 0, 255),
        message="Intruder sprinting toward boundary",
        snapshot_path=str(temp_vault_dir / "snapshots" / "snap_01.jpg"),
        thumbnail_path=str(temp_vault_dir / "snapshots" / "crops" / "snap_01_crop.jpg"),
        video_clip_path=str(temp_vault_dir / "clips" / "clip_01.mp4"),
        timestamp=ev.timestamp,
        frame_idx=ev.frame_idx,
        threat_level="P0",
        threat_score=94.0,
        primary_threat_driver="Approach Velocity Sprint",
    )

    incident = IncidentRecord.from_alert_decision(decision, camera_id="cam_01")
    assert incident.id.startswith("inc_")
    assert incident.threat_level == "P0"
    assert incident.threat_score == 94.0
    assert incident.snapshot_path == decision.snapshot_path
    assert incident.thumbnail_path == decision.thumbnail_path
    assert incident.video_clip_path == decision.video_clip_path

    # Log to SQLite
    db_manager.log_incident(incident)

    # Fetch from SQLite
    fetched = db_manager.get_incident(incident.id)
    assert fetched is not None
    assert fetched.id == incident.id
    assert fetched.threat_level == "P0"
    assert fetched.snapshot_path == decision.snapshot_path
    assert fetched.thumbnail_path == decision.thumbnail_path
    assert fetched.video_clip_path == decision.video_clip_path
