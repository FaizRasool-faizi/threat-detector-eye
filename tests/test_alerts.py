"""Comprehensive tests for AlertEngine and SnapshotManager."""

from pathlib import Path
import shutil
import cv2
import numpy as np
import pytest

from src.alerts.alert_engine import AlertDecision, AlertEngine
from src.alerts.snapshot_manager import SnapshotManager, SnapshotResult
from src.events.event_engine import PerimeterEvent


@pytest.fixture
def temp_snapshot_dir(tmp_path: Path) -> Path:
    """Isolated temporary directory for test snapshots."""
    snap_dir = tmp_path / "test_snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    yield snap_dir
    shutil.rmtree(snap_dir, ignore_errors=True)


@pytest.fixture
def alert_config() -> dict:
    return {
        "alerts": {
            "enabled": True,
            "audio": {"enabled": False},
            "snapshots": {
                "enabled": True,
                "jpeg_quality": 90,
                "max_files": 10,
            },
            "severity_colors": {
                "HIGH": [0, 0, 255],
                "MEDIUM": [0, 165, 255],
                "LOW": [255, 191, 0],
            },
        },
        "events": {
            "OBJECT_ENTERED_ZONE": {
                "enabled": True,
                "severity": "MEDIUM",
                "trigger_alert": True,
                "capture_snapshot": True,
            },
            "OBJECT_LEFT_ZONE": {
                "enabled": True,
                "severity": "LOW",
                "trigger_alert": False,
                "capture_snapshot": False,
            },
            "OBJECT_PRESENT_TOO_LONG": {
                "enabled": True,
                "severity": "HIGH",
                "trigger_alert": True,
                "capture_snapshot": True,
            },
        },
    }


@pytest.fixture
def sample_frame() -> np.ndarray:
    """Deterministic synthetic test frame (640x480)."""
    frame = np.full((480, 640, 3), 120, dtype=np.uint8)
    cv2.putText(frame, "TEST FRAME", (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
    return frame


def test_1_alert_enabled(alert_config: dict) -> None:
    """Test 1: Configured event with trigger_alert: true produces alert_triggered == True."""
    engine = AlertEngine(alert_config)
    ev = PerimeterEvent(
        timestamp=10.0,
        frame_idx=100,
        event_type="OBJECT_ENTERED_ZONE",
        severity="MEDIUM",
        zone_id="zone_gate",
        zone_name="Main Gate",
        track_id=1,
    )
    decision = engine.process_event(ev)
    assert decision.alert_triggered is True
    assert decision.snapshot_requested is True


def test_2_alert_disabled(alert_config: dict) -> None:
    """Test 2: Configured event with trigger_alert: false produces alert_triggered == False."""
    engine = AlertEngine(alert_config)
    ev = PerimeterEvent(
        timestamp=10.0,
        frame_idx=100,
        event_type="OBJECT_LEFT_ZONE",
        severity="LOW",
        zone_id="zone_gate",
        zone_name="Main Gate",
        track_id=1,
    )
    decision = engine.process_event(ev)
    assert decision.alert_triggered is False
    assert decision.snapshot_requested is False


def test_3_and_4_snapshot_enabled_vs_disabled(
    alert_config: dict, temp_snapshot_dir: Path, sample_frame: np.ndarray
) -> None:
    """Tests 3 & 4: Snapshot is captured only when capture_snapshot: true."""
    sm = SnapshotManager(output_dir=temp_snapshot_dir, max_files=10)
    engine = AlertEngine(alert_config, snapshot_manager=sm)

    # 3. Snapshot Enabled
    ev_enter = PerimeterEvent(
        timestamp=5.0,
        frame_idx=50,
        event_type="OBJECT_ENTERED_ZONE",
        severity="MEDIUM",
        zone_id="zone_gate",
        zone_name="Main Gate",
        track_id=2,
    )
    dec1 = engine.process_event(ev_enter, frame=sample_frame)
    assert dec1.snapshot_requested is True
    assert dec1.snapshot_path is not None
    assert Path(dec1.snapshot_path).exists()

    # 4. Snapshot Disabled
    ev_left = PerimeterEvent(
        timestamp=8.0,
        frame_idx=80,
        event_type="OBJECT_LEFT_ZONE",
        severity="LOW",
        zone_id="zone_gate",
        zone_name="Main Gate",
        track_id=2,
    )
    dec2 = engine.process_event(ev_left, frame=sample_frame)
    assert dec2.snapshot_requested is False
    assert dec2.snapshot_path is None


def test_5_severity_mapping(alert_config: dict) -> None:
    """Test 5: HIGH, MEDIUM, LOW severity map to expected BGR colors."""
    engine = AlertEngine(alert_config)

    ev_high = PerimeterEvent(0, 0, "OBJECT_PRESENT_TOO_LONG", "HIGH", "z1", "Z1", 1)
    ev_med = PerimeterEvent(0, 0, "OBJECT_ENTERED_ZONE", "MEDIUM", "z1", "Z1", 1)
    ev_low = PerimeterEvent(0, 0, "OBJECT_LEFT_ZONE", "LOW", "z1", "Z1", 1)

    assert engine.process_event(ev_high).severity_color == (0, 0, 255)  # Red
    assert engine.process_event(ev_med).severity_color == (0, 165, 255)  # Orange
    assert engine.process_event(ev_low).severity_color == (255, 191, 0)  # Blue


def test_6_message_generation(alert_config: dict) -> None:
    """Test 6: Human-readable message contains zone name and details without personal identity."""
    engine = AlertEngine(alert_config)

    ev_dwell = PerimeterEvent(
        timestamp=15.0,
        frame_idx=150,
        event_type="OBJECT_PRESENT_TOO_LONG",
        severity="HIGH",
        zone_id="zone_vault",
        zone_name="Secure Vault",
        track_id=7,
        details={"dwell_duration_seconds": 12.5, "threshold_seconds": 10.0},
    )
    msg = engine.process_event(ev_dwell).message
    assert "Secure Vault" in msg
    assert "Track 07" in msg
    assert "12.5s" in msg


def test_7_snapshot_creation_and_decoding(temp_snapshot_dir: Path, sample_frame: np.ndarray) -> None:
    """Test 7: Snapshot file is created, non-empty, and OpenCV can decode it with matching shape."""
    sm = SnapshotManager(output_dir=temp_snapshot_dir, jpeg_quality=95)
    ev = PerimeterEvent(1.0, 10, "OBJECT_ENTERED_ZONE", "MEDIUM", "z1", "Perimeter", 3)

    res = sm.save_snapshot(sample_frame, ev)
    assert res.success is True
    assert res.filepath is not None

    path = Path(res.filepath)
    assert path.exists()
    assert res.file_size_bytes > 1000

    # OpenCV decode
    img = cv2.imread(res.filepath)
    assert img is not None
    assert img.shape == sample_frame.shape


def test_8_and_9_filename_format_and_collision_handling(
    temp_snapshot_dir: Path, sample_frame: np.ndarray
) -> None:
    """Tests 8 & 9: Filenames are descriptive and multiple snapshots do not overwrite each other."""
    sm = SnapshotManager(output_dir=temp_snapshot_dir)
    ev = PerimeterEvent(2.0, 20, "OBJECT_PRESENT_TOO_LONG", "HIGH", "zone_gate", "Gate", 5)

    # Generate 3 snapshots with identical metadata
    res1 = sm.save_snapshot(sample_frame, ev)
    res2 = sm.save_snapshot(sample_frame, ev)
    res3 = sm.save_snapshot(sample_frame, ev)

    assert res1.success and res2.success and res3.success
    # Filename structure validation
    assert "OBJECT_PRESENT_TOO_LONG" in res1.filepath
    assert "track_5" in res1.filepath
    assert "zone_gate" in res1.filepath

    # Distinct collision-proof paths
    paths = {res1.filepath, res2.filepath, res3.filepath}
    assert len(paths) == 3
    for p in paths:
        assert Path(p).exists()


def test_10_disk_bloat_retention(temp_snapshot_dir: Path, sample_frame: np.ndarray) -> None:
    """Test 10: Retention prunes oldest snapshots when max_files is exceeded."""
    sm = SnapshotManager(output_dir=temp_snapshot_dir, max_files=3)

    created_paths = []
    for i in range(5):
        ev = PerimeterEvent(float(i), i, "OBJECT_ENTERED_ZONE", "MEDIUM", "z", "Z", i)
        res = sm.save_snapshot(sample_frame, ev)
        created_paths.append(res.filepath)

    remaining_files = list(temp_snapshot_dir.glob("*.jpg"))
    # Exactly max_files (3) must remain
    assert len(remaining_files) == 3

    # Newest files (indices 2, 3, 4) should remain, oldest (0, 1) pruned
    assert Path(created_paths[-1]).exists()
    assert Path(created_paths[-2]).exists()
    assert Path(created_paths[-3]).exists()
    assert not Path(created_paths[0]).exists()


def test_11_invalid_frame_handling(temp_snapshot_dir: Path) -> None:
    """Test 11: Invalid or None frame returns structured failure rather than crashing."""
    sm = SnapshotManager(output_dir=temp_snapshot_dir)
    ev = PerimeterEvent(0, 0, "OBJECT_ENTERED_ZONE", "MEDIUM", "z", "Z", 1)

    res_none = sm.save_snapshot(None, ev)
    assert res_none.success is False
    assert "Invalid or empty frame" in res_none.error_message

    empty_frame = np.zeros((0, 0, 3), dtype=np.uint8)
    res_empty = sm.save_snapshot(empty_frame, ev)
    assert res_empty.success is False


def test_12_event_snapshot_association(
    alert_config: dict, temp_snapshot_dir: Path, sample_frame: np.ndarray
) -> None:
    """Test 12: Generated snapshot path is attached to both AlertDecision and PerimeterEvent details."""
    sm = SnapshotManager(output_dir=temp_snapshot_dir)
    engine = AlertEngine(alert_config, snapshot_manager=sm)

    ev = PerimeterEvent(
        timestamp=3.0,
        frame_idx=30,
        event_type="OBJECT_ENTERED_ZONE",
        severity="MEDIUM",
        zone_id="z_east",
        zone_name="East Gate",
        track_id=9,
    )
    decision = engine.process_event(ev, frame=sample_frame)

    assert decision.snapshot_path is not None
    assert ev.details["snapshot_path"] == decision.snapshot_path
    assert Path(decision.snapshot_path).exists()


def test_13_visual_alert_banner_rendering(alert_config: dict, sample_frame: np.ndarray) -> None:
    """Test 13: Visual alert banner renders without modifying original frame dimensions."""
    engine = AlertEngine(alert_config)
    ev = PerimeterEvent(0, 0, "OBJECT_PRESENT_TOO_LONG", "HIGH", "z1", "Vault", 4)
    decision = engine.process_event(ev)

    annotated = engine.render_alerts(sample_frame, [decision])
    assert annotated.shape == sample_frame.shape
    assert annotated.dtype == sample_frame.dtype
    # The banner modifies pixels in the top right quadrant
    assert not np.array_equal(annotated, sample_frame)
