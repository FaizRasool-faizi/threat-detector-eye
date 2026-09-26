"""TASK-12 End-to-End System Integration, Configuration Hardening & Failure Recovery Tests.

Validates:
- Configuration validation and boundary error detection
- Source abstraction and switching (Recorded MP4, Webcam mock, RTSP mock)
- Resource management and leak prevention (context managers, cleanup handlers)
- Failure handling and recovery (missing files, unopenable streams, corrupt frames)
- Performance metrics and latency profiling
- Complete end-to-end pipeline execution and artifact generation
"""

from pathlib import Path
import tempfile
from unittest.mock import MagicMock, patch
import cv2
import numpy as np
import pytest

from dashboard.services.dashboard_state import DashboardState
from dashboard.services.pipeline_service import PipelineService
from src.detection.detector import YOLODetector
from src.input.video_stream import VideoStream
from src.utils.config_loader import (
    get_project_root,
    load_events_config,
    load_settings,
    load_zones_config,
    validate_all_configs,
    validate_events_config,
    validate_settings,
    validate_zones_config,
)


# ---------------------------------------------------------------------------
# 1. Configuration Validation & Hardening Tests
# ---------------------------------------------------------------------------


def test_config_validation_success():
    """1. Verify that all project YAML configuration files pass validation with 0 issues."""
    report = validate_all_configs(strict=False)
    assert len(report["settings"]) == 0, f"Settings issues: {report['settings']}"
    assert len(report["zones"]) == 0, f"Zones issues: {report['zones']}"
    assert len(report["events"]) == 0, f"Events issues: {report['events']}"


def test_config_validation_invalid_confidence():
    """2. Detection confidence out of range (0, 1] is detected."""
    invalid_settings = {
        "detection": {"confidence_threshold": 1.5, "iou_threshold": 0.45, "imgsz": 640},
    }
    issues = validate_settings(invalid_settings)
    assert len(issues) >= 1
    assert "confidence_threshold" in issues[0]


def test_config_validation_invalid_zone():
    """3. Zone with fewer than 3 vertices or out-of-bounds normalized coordinates is detected."""
    invalid_zones = {
        "zones": [
            {
                "id": "bad_zone",
                "coordinate_mode": "normalized",
                "polygon": [[0.1, 0.1], [1.5, 0.9]],  # only 2 points, 1.5 > 1.0
            }
        ]
    }
    issues = validate_zones_config(invalid_zones)
    assert len(issues) >= 1
    assert any("at least 3 vertices" in iss or "out of bounds" in iss for iss in issues)


def test_config_validation_invalid_event():
    """4. Event rule with invalid severity or negative cooldown is detected."""
    invalid_events = {
        "alerts": {"snapshots": {"jpeg_quality": 150}},  # > 100
        "events": {
            "TEST_EVENT": {"severity": "CRITICAL_SUPER", "cooldown_seconds": -5.0},
        },
    }
    issues = validate_events_config(invalid_events)
    assert len(issues) >= 2


# ---------------------------------------------------------------------------
# 2. Source Abstraction & Switching Tests
# ---------------------------------------------------------------------------


def test_source_abstraction_file():
    """5. VideoStream supports file source string and dict abstractions."""
    root = get_project_root()
    video_path = root / "recordings" / "input" / "sample_perimeter.mp4"

    # String source
    with VideoStream(video_path) as stream:
        assert stream.is_opened is True
        assert stream.is_live is False
        assert stream.frame_count > 0

    # Dictionary source abstraction
    dict_source = {"type": "file", "path": str(video_path)}
    with VideoStream(dict_source) as stream:
        assert stream.is_opened is True
        assert stream.is_live is False


@patch("cv2.VideoCapture")
def test_source_abstraction_webcam_mock(mock_cap_cls):
    """6. VideoStream supports webcam index abstraction and handles live mode (mocked)."""
    mock_instance = MagicMock()
    mock_instance.isOpened.return_value = True
    mock_instance.get.side_effect = lambda prop: 30.0 if prop == cv2.CAP_PROP_FPS else (640 if prop == cv2.CAP_PROP_FRAME_WIDTH else 480)
    mock_cap_cls.return_value = mock_instance

    stream = VideoStream(source=0)
    assert stream.is_live is True
    assert stream.resolved_source == 0
    assert stream.fps == 30.0
    stream.release()

    # Dictionary format
    stream_dict = VideoStream(source={"type": "webcam", "device_index": 1})
    assert stream_dict.is_live is True
    assert stream_dict.resolved_source == 1
    stream_dict.release()


@patch("cv2.VideoCapture")
def test_source_abstraction_rtsp_mock(mock_cap_cls):
    """7. VideoStream supports RTSP URL abstraction and handles network live stream (mocked)."""
    mock_instance = MagicMock()
    mock_instance.isOpened.return_value = True
    mock_instance.get.side_effect = lambda prop: 25.0 if prop == cv2.CAP_PROP_FPS else (1280 if prop == cv2.CAP_PROP_FRAME_WIDTH else 720)
    mock_cap_cls.return_value = mock_instance

    rtsp_url = "rtsp://192.168.1.100:8554/live"
    stream = VideoStream(source=rtsp_url)
    assert stream.is_live is True
    assert stream.resolved_source == rtsp_url
    stream.release()


def test_source_switching_pipeline_service():
    """8. PipelineService configures seamlessly for all three source modalities."""
    root = get_project_root()
    video_path = root / "recordings" / "input" / "sample_perimeter.mp4"

    svc_recorded = PipelineService.from_source(source_type="recorded", source_val=video_path)
    assert svc_recorded.source_type == "recorded"

    svc_webcam = PipelineService.from_source(source_type="webcam", source_val=0)
    assert svc_webcam.source_type == "webcam"

    svc_rtsp = PipelineService.from_source(source_type="rtsp", source_val="rtsp://192.168.1.1:8554/feed")
    assert svc_rtsp.source_type == "rtsp"


# ---------------------------------------------------------------------------
# 3. Failure Handling & Recovery Tests
# ---------------------------------------------------------------------------


def test_failure_handling_missing_video():
    """9. Non-existent video path raises FileNotFoundError with explicit message."""
    with pytest.raises(FileNotFoundError) as exc_info:
        VideoStream("recordings/non_existent_stream.mp4")
    assert "Video file not found" in str(exc_info.value)


@patch("cv2.VideoCapture")
def test_failure_handling_unopenable_device(mock_cap_cls):
    """10. Unopenable stream device raises RuntimeError and ensures release is called."""
    mock_instance = MagicMock()
    mock_instance.isOpened.return_value = False
    mock_cap_cls.return_value = mock_instance

    with pytest.raises(RuntimeError) as exc_info:
        VideoStream(source=99)
    assert "Failed to open video source" in str(exc_info.value)
    mock_instance.release.assert_called()


def test_failure_handling_corrupt_frame_stream():
    """11. Pipeline safely handles corrupted / None frame reads without crashing."""
    root = get_project_root()
    video_path = root / "recordings" / "input" / "sample_perimeter.mp4"

    service = PipelineService(source=video_path, source_type="recorded")
    service.initialize()

    # Simulate read failure
    service.stream.read = MagicMock(return_value=(False, None))
    res = service.process_frame()

    assert res is None
    assert service.is_completed is True
    service.close()


def test_failure_handling_model_not_found():
    """12. Missing YOLO model file raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        YOLODetector(model_path="models/pretrained/non_existent_yolo.pt")


# ---------------------------------------------------------------------------
# 4. Resource Management Tests
# ---------------------------------------------------------------------------


def test_resource_cleanup_videostream_context_manager():
    """13. VideoStream context manager automatically releases VideoCapture on block exit."""
    root = get_project_root()
    video_path = root / "recordings" / "input" / "sample_perimeter.mp4"

    with VideoStream(video_path) as stream:
        assert stream.is_opened is True
        cap_ref = stream._cap

    # Exited context
    assert stream.is_opened is False
    assert stream._cap is None


def test_resource_cleanup_pipeline_close():
    """14. PipelineService.close() releases all underlying hardware streams and logs."""
    root = get_project_root()
    video_path = root / "recordings" / "input" / "sample_perimeter.mp4"

    service = PipelineService(source=video_path, source_type="recorded")
    service.initialize()
    assert service.is_initialized is True

    service.close()
    assert service.is_initialized is False
    assert service.is_completed is True
    assert service.stream._cap is None or not service.stream.is_opened


# ---------------------------------------------------------------------------
# 5. Performance Telemetry & Granular Latency Profiling
# ---------------------------------------------------------------------------


def test_performance_metrics_breakdown():
    """15. PipelineFrameResult exposes complete granular latency telemetry."""
    root = get_project_root()
    video_path = root / "recordings" / "input" / "sample_perimeter.mp4"

    service = PipelineService(source=video_path, source_type="recorded")
    service.initialize()

    res = service.process_frame()
    service.close()

    assert res is not None
    assert res.fps > 0.0
    assert res.inference_latency_ms >= 0.0
    assert res.tracking_latency_ms >= 0.0
    assert res.zone_latency_ms >= 0.0
    assert res.event_latency_ms >= 0.0
    assert res.alert_latency_ms >= 0.0
    assert res.total_frame_latency_ms > 0.0


# ---------------------------------------------------------------------------
# 6. End-to-End Pipeline & Dashboard State Integration
# ---------------------------------------------------------------------------


def test_end_to_end_pipeline_integration():
    """16. End-to-end integration verifies detections, tracks, zones, alerts, and snapshots."""
    root = get_project_root()
    video_path = root / "recordings" / "input" / "sample_perimeter.mp4"

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_p = Path(tmp_dir)
        snap_dir = tmp_p / "snapshots"
        csv_p = tmp_p / "events.csv"
        json_p = tmp_p / "events.json"

        settings = load_settings()
        settings["outputs"]["snapshot_output_dir"] = str(snap_dir)
        settings["logging"]["events_csv"] = str(csv_p)
        settings["logging"]["events_json"] = str(json_p)
        settings["logging"]["append"] = False

        service = PipelineService(
            source=video_path,
            source_type="recorded",
            settings=settings,
        )
        service.initialize()
        state = DashboardState()

        # Run 25 frames
        for _ in range(25):
            res = service.process_frame()
            if res is None:
                break
            state.update_from_pipeline_result(res)

        service.close()

        assert state.frame_index == 24
        assert state.total_events > 0
        assert state.total_alerts > 0
        assert state.current_frame is not None
        assert csv_p.exists() and csv_p.stat().st_size > 0
        assert json_p.exists() and json_p.stat().st_size > 0
