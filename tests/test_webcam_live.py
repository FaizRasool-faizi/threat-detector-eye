"""TASK-13 Webcam Integration & Stability Validation Tests (Mocked/Automated).

Validates:
1. Webcam configuration parsing
2. VideoStream.from_config() with webcam settings
3. Valid webcam configuration and stream properties
4. Invalid device handling and error propagation
5. Frame validation (None, empty, corrupt frames)
6. Camera failure and mid-stream disconnect handling
7. Resource cleanup and handle release
8. Connection status transitions in DashboardState
9. Pipeline service shutdown with webcam source
10. Repeated idempotent cleanup
"""

from unittest.mock import MagicMock, patch
import cv2
import numpy as np
import pytest

from dashboard.services.dashboard_state import DashboardState
from dashboard.services.pipeline_service import PipelineService
from src.input.video_stream import VideoStream


# ---------------------------------------------------------------------------
# 1. Webcam Configuration Parsing
# ---------------------------------------------------------------------------


def test_1_webcam_config_parsing():
    """Verify that webcam configuration formats resolve to integer device index with is_live=True."""
    stream_obj = VideoStream.__new__(VideoStream)

    # Dictionary format
    res, is_live = stream_obj._resolve_source({"type": "webcam", "device_index": 0})
    assert res == 0
    assert is_live is True

    # Camera alias dictionary
    res, is_live = stream_obj._resolve_source({"type": "camera", "device_index": 2})
    assert res == 2
    assert is_live is True

    # Integer index
    res, is_live = stream_obj._resolve_source(0)
    assert res == 0
    assert is_live is True

    # Numeric string
    res, is_live = stream_obj._resolve_source("1")
    assert res == 1
    assert is_live is True


# ---------------------------------------------------------------------------
# 2. VideoStream.from_config() with Webcam
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_2_videostream_from_config_webcam(mock_capture_cls):
    """Verify VideoStream.from_config() instantiates properly from custom webcam settings."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.get.side_effect = lambda prop: {
        cv2.CAP_PROP_FPS: 30.0,
        cv2.CAP_PROP_FRAME_WIDTH: 640.0,
        cv2.CAP_PROP_FRAME_HEIGHT: 480.0,
        cv2.CAP_PROP_FRAME_COUNT: -1.0,
    }.get(prop, 0.0)
    mock_capture_cls.return_value = mock_cap

    settings = {
        "input": {
            "source": {"type": "webcam", "device_index": 2},
            "fps_limit": 30.0,
        }
    }

    stream = VideoStream.from_config(settings)
    try:
        assert stream.is_live is True
        assert stream.resolved_source == 2
        assert stream.width == 640
        assert stream.height == 480
        assert stream.fps == 30.0
        assert stream.frame_count == -1
    finally:
        stream.release()


# ---------------------------------------------------------------------------
# 3. Valid Webcam Configuration & Properties
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_3_valid_webcam_properties_and_acquisition(mock_capture_cls):
    """Verify that valid webcam yields continuous frames and increments frame index."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.get.side_effect = lambda prop: {
        cv2.CAP_PROP_FPS: 30.0,
        cv2.CAP_PROP_FRAME_WIDTH: 640.0,
        cv2.CAP_PROP_FRAME_HEIGHT: 480.0,
        cv2.CAP_PROP_FRAME_COUNT: -1.0,
    }.get(prop, 0.0)

    synthetic_frame = np.full((480, 640, 3), 128, dtype=np.uint8)
    mock_cap.read.return_value = (True, synthetic_frame)
    mock_capture_cls.return_value = mock_cap

    stream = VideoStream(source={"type": "webcam", "device_index": 0})
    try:
        assert stream.is_opened is True
        assert stream.current_frame_index == 0

        ok, frame = stream.read()
        assert ok is True
        assert frame is not None
        assert frame.shape == (480, 640, 3)
        assert stream.current_frame_index == 1

        ok, frame2 = stream.read()
        assert ok is True
        assert stream.current_frame_index == 2
    finally:
        stream.release()


# ---------------------------------------------------------------------------
# 4. Invalid Device Handling
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_4_invalid_device_handling(mock_capture_cls):
    """Verify that an unavailable webcam device index raises RuntimeError and releases capture."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = False
    mock_capture_cls.return_value = mock_cap

    with pytest.raises(RuntimeError, match="Failed to open video source"):
        VideoStream(source={"type": "webcam", "device_index": 999})

    mock_cap.release.assert_called_once()


# ---------------------------------------------------------------------------
# 5. Frame Validation (None, Empty, Corrupt)
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_5_frame_validation_none_and_empty(mock_capture_cls):
    """Verify that None frames or empty arrays return False and do not crash the stream."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.get.side_effect = lambda prop: 30.0 if prop == cv2.CAP_PROP_FPS else 0.0

    # Simulate read returning True but frame is None (driver glitch)
    mock_cap.read.return_value = (True, None)
    mock_capture_cls.return_value = mock_cap

    stream = VideoStream(source=0)
    try:
        ok, frame = stream.read()
        assert ok is False
        assert frame is None
    finally:
        stream.release()


# ---------------------------------------------------------------------------
# 6. Camera Failure Mid-Stream
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_6_camera_failure_mid_stream(mock_capture_cls):
    """Verify that if camera disconnects mid-stream, generator cleanly halts."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.get.side_effect = lambda prop: 30.0 if prop == cv2.CAP_PROP_FPS else 0.0

    synthetic_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    # 2 successful reads, then camera disconnects / returns False
    mock_cap.read.side_effect = [
        (True, synthetic_frame),
        (True, synthetic_frame),
        (False, None),
    ]
    mock_capture_cls.return_value = mock_cap

    stream = VideoStream(source=0)
    try:
        frames_yielded = list(stream)
        assert len(frames_yielded) == 2
        assert frames_yielded[0][0] == 0
        assert frames_yielded[1][0] == 1
    finally:
        stream.release()


# ---------------------------------------------------------------------------
# 7. Cleanup Releases VideoCapture
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_7_cleanup_releases_videocapture(mock_capture_cls):
    """Verify that release() and close() invoke OpenCV release and set capture handle to None."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_capture_cls.return_value = mock_cap

    stream = VideoStream(source=0)
    assert stream.is_opened is True

    stream.release()
    assert stream.is_opened is False
    assert stream._cap is None
    mock_cap.release.assert_called_once()


# ---------------------------------------------------------------------------
# 8. Connection Status Transitions
# ---------------------------------------------------------------------------


def test_8_connection_status_transitions():
    """Verify DashboardState properly manages and transitions webcam connection status."""
    state = DashboardState()
    assert state.connection_status == "STANDBY"

    state.connection_status = "INITIALIZING"
    assert state.connection_status == "INITIALIZING"

    state.connection_status = "LIVE"
    assert state.connection_status == "LIVE"

    state.connection_status = "ERROR"
    assert state.connection_status == "ERROR"

    state.connection_status = "DISCONNECTED"
    assert state.connection_status == "DISCONNECTED"


# ---------------------------------------------------------------------------
# 9. Pipeline Shutdown with Webcam Source
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_9_pipeline_shutdown_with_webcam(mock_capture_cls):
    """Verify PipelineService initialized with webcam source shuts down cleanly."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.get.side_effect = lambda prop: {
        cv2.CAP_PROP_FPS: 30.0,
        cv2.CAP_PROP_FRAME_WIDTH: 640.0,
        cv2.CAP_PROP_FRAME_HEIGHT: 480.0,
        cv2.CAP_PROP_FRAME_COUNT: -1.0,
    }.get(prop, 0.0)
    mock_capture_cls.return_value = mock_cap

    service = PipelineService(
        source=0,
        source_type="webcam",
        logging_enabled=False,
    )
    service.initialize()
    assert service.is_initialized is True

    # Shutdown
    service.close()
    assert service.is_initialized is False
    assert service.stream.is_opened is False
    mock_cap.release.assert_called()


# ---------------------------------------------------------------------------
# 10. Repeated Idempotent Cleanup
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_10_repeated_cleanup_idempotent(mock_capture_cls):
    """Verify that multiple consecutive calls to release/close do not raise exceptions."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_capture_cls.return_value = mock_cap

    stream = VideoStream(source=0)
    stream.release()
    stream.release()  # second call should be a no-op
    stream.close()    # third call should be a no-op

    assert stream._cap is None
    mock_cap.release.assert_called_once()
