"""Unit and integration tests for CameraManager multi-camera registry and lifecycle service."""

from pathlib import Path
import tempfile
import time
from unittest.mock import MagicMock, patch
import cv2
import numpy as np
import pytest

from src.cameras.camera_manager import CameraManager
from src.cameras.schemas import (
    CameraConnectionProbeResult,
    CameraCreateRequest,
    CameraUpdateRequest,
)
from src.storage.db_manager import DatabaseManager
from src.storage.models import CameraRecord
from src.utils.config_loader import get_project_root


@pytest.fixture
def temp_db():
    """Create an isolated, temporary SQLite database for testing."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        temp_path = Path(f.name)

    db = DatabaseManager(temp_path)
    db.init_db()
    yield db

    try:
        temp_path.unlink(missing_ok=True)
    except Exception:
        pass


@pytest.fixture
def camera_manager(temp_db: DatabaseManager) -> CameraManager:
    """Create CameraManager backed by clean temporary database."""
    manager = CameraManager(db=temp_db)
    yield manager
    manager.stop_all()


@pytest.fixture
def sample_video_path() -> str:
    path = get_project_root() / "recordings" / "input" / "sample_short.mp4"
    assert path.exists(), f"Sample video not found at: {path}"
    return str(path)


# ---------------------------------------------------------------------------
# 1. Camera Registration & CRUD Tests
# ---------------------------------------------------------------------------


def test_camera_registration_and_get(camera_manager: CameraManager, sample_video_path: str):
    """Verify camera registration via CameraCreateRequest and retrieval."""
    req = CameraCreateRequest(
        id="CAM-NORTH-01",
        name="North Perimeter Fence",
        location="Zone North - Sector 1",
        stream_url=sample_video_path,
        source_type="file",
        fps_target=30.0,
        is_enabled=True,
        configuration={"low_latency": True, "night_mode": False},
    )

    record = camera_manager.register_camera(req)
    assert record.id == "CAM-NORTH-01"
    assert record.name == "North Perimeter Fence"
    assert record.status == "STANDBY"

    fetched = camera_manager.get_camera("CAM-NORTH-01")
    assert fetched is not None
    assert fetched.id == "CAM-NORTH-01"
    assert fetched.location == "Zone North - Sector 1"
    assert fetched.configuration.get("low_latency") is True


def test_list_cameras_filtering(camera_manager: CameraManager, sample_video_path: str):
    """Verify listing cameras with enabled_only filtering."""
    camera_manager.register_camera(CameraCreateRequest(
        id="CAM-01", name="Gate 1", stream_url=sample_video_path, is_enabled=True
    ))
    camera_manager.register_camera(CameraCreateRequest(
        id="CAM-02", name="Gate 2 (Disabled)", stream_url=sample_video_path, is_enabled=False
    ))

    all_cams = camera_manager.list_cameras(enabled_only=False)
    assert len(all_cams) == 2

    enabled_cams = camera_manager.list_cameras(enabled_only=True)
    assert len(enabled_cams) == 1
    assert enabled_cams[0].id == "CAM-01"


def test_update_camera_configuration(camera_manager: CameraManager, sample_video_path: str):
    """Verify updating camera fields and metadata."""
    camera_manager.register_camera(CameraCreateRequest(
        id="CAM-EAST", name="East Gate", stream_url=sample_video_path
    ))

    updated = camera_manager.update_camera(
        "CAM-EAST",
        CameraUpdateRequest(name="East Main Gate", location="Sector E4", fps_target=15.0)
    )
    assert updated is not None
    assert updated.name == "East Main Gate"
    assert updated.location == "Sector E4"
    assert updated.fps_target == 15.0

    fetched = camera_manager.get_camera("CAM-EAST")
    assert fetched.name == "East Main Gate"


def test_delete_camera(camera_manager: CameraManager, sample_video_path: str):
    """Verify camera deletion removes record from database."""
    camera_manager.register_camera(CameraCreateRequest(
        id="CAM-TEMP", name="Temporary Feed", stream_url=sample_video_path
    ))

    assert camera_manager.get_camera("CAM-TEMP") is not None
    assert camera_manager.delete_camera("CAM-TEMP") is True
    assert camera_manager.get_camera("CAM-TEMP") is None


# ---------------------------------------------------------------------------
# 2. Connection Probe Tool Tests
# ---------------------------------------------------------------------------


def test_probe_valid_camera_connection(camera_manager: CameraManager, sample_video_path: str):
    """Verify test_camera_connection accurately probes online status and stream metrics."""
    result = camera_manager.test_camera_connection(sample_video_path)

    assert isinstance(result, CameraConnectionProbeResult)
    assert result.is_online is True
    assert result.width == 768
    assert result.height == 576
    assert result.native_fps > 0
    assert result.latency_ms >= 0.0
    assert result.error_message is None


def test_probe_invalid_camera_connection(camera_manager: CameraManager):
    """Verify probing an invalid/unreachable stream returns is_online=False without hanging."""
    result = camera_manager.test_camera_connection("rtsp://invalid-host-9999:8554/live", timeout_seconds=0.5)

    assert isinstance(result, CameraConnectionProbeResult)
    assert result.is_online is False
    assert result.error_message is not None


# ---------------------------------------------------------------------------
# 3. Lifecycle Worker & Multi-Stream Streaming Tests
# ---------------------------------------------------------------------------


def test_start_and_stop_camera_worker(camera_manager: CameraManager, sample_video_path: str):
    """Verify background capture worker lifecycle for an individual camera."""
    camera_manager.register_camera(CameraCreateRequest(
        id="CAM-ACTIVE", name="Active Watch", stream_url=sample_video_path, is_enabled=True
    ))

    # 1. Start camera worker
    assert camera_manager.start_camera("CAM-ACTIVE", buffer_size=2) is True
    assert camera_manager.is_camera_running("CAM-ACTIVE") is True
    assert camera_manager.active_worker_count == 1

    # Check status updated in DB
    cam_record = camera_manager.get_camera("CAM-ACTIVE")
    assert cam_record.status == "ONLINE"

    # Wait for frame acquisition
    time.sleep(0.2)

    # 2. Get frame from camera worker
    ret, frame = camera_manager.get_camera_frame("CAM-ACTIVE", timeout=0.5)
    assert ret is True
    assert frame is not None
    assert frame.shape == (576, 768, 3)

    # 3. Telemetry access
    telemetry = camera_manager.get_camera_telemetry("CAM-ACTIVE")
    assert telemetry is not None
    assert telemetry.frames_decoded > 0

    # 4. Record health snapshot to SQLite
    log_id = camera_manager.record_health_snapshot("CAM-ACTIVE")
    assert log_id is not None
    assert log_id > 0

    # 5. Stop camera worker
    assert camera_manager.stop_camera("CAM-ACTIVE") is True
    assert camera_manager.is_camera_running("CAM-ACTIVE") is False
    assert camera_manager.active_worker_count == 0

    cam_record = camera_manager.get_camera("CAM-ACTIVE")
    assert cam_record.status == "STANDBY"


def test_multi_camera_concurrent_streaming(camera_manager: CameraManager, sample_video_path: str):
    """Verify multiple cameras stream concurrently in parallel background workers."""
    camera_manager.register_camera(CameraCreateRequest(
        id="CAM-01", name="West Wall", stream_url=sample_video_path, is_enabled=True
    ))
    camera_manager.register_camera(CameraCreateRequest(
        id="CAM-02", name="East Wall", stream_url=sample_video_path, is_enabled=True
    ))

    # Start all enabled cameras simultaneously
    start_results = camera_manager.start_all_enabled(buffer_size=2)
    assert start_results["CAM-01"] is True
    assert start_results["CAM-02"] is True
    assert camera_manager.active_worker_count == 2

    time.sleep(0.2)

    # Both cameras should yield valid frames
    ret1, f1 = camera_manager.get_camera_frame("CAM-01", timeout=0.5)
    ret2, f2 = camera_manager.get_camera_frame("CAM-02", timeout=0.5)

    assert ret1 is True and f1 is not None
    assert ret2 is True and f2 is not None

    all_telemetry = camera_manager.get_all_telemetry()
    assert "CAM-01" in all_telemetry
    assert "CAM-02" in all_telemetry

    # Graceful stop all
    camera_manager.stop_all()
    assert camera_manager.active_worker_count == 0


def test_disabling_camera_automatically_stops_active_worker(
    camera_manager: CameraManager, sample_video_path: str
):
    """Verify updating is_enabled=False automatically terminates any active worker for that camera."""
    camera_manager.register_camera(CameraCreateRequest(
        id="CAM-AUTO-STOP", name="Auto Stop Test", stream_url=sample_video_path, is_enabled=True
    ))

    camera_manager.start_camera("CAM-AUTO-STOP")
    assert camera_manager.is_camera_running("CAM-AUTO-STOP") is True

    # Disable camera
    camera_manager.update_camera("CAM-AUTO-STOP", CameraUpdateRequest(is_enabled=False))

    # Worker must be stopped immediately
    assert camera_manager.is_camera_running("CAM-AUTO-STOP") is False
    assert camera_manager.active_worker_count == 0
