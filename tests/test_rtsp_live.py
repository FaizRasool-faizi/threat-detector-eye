"""TASK-14 Mobile Phone IP/RTSP Stream Live Integration Tests (Mocked/Automated).

Validates:
1. RTSP configuration parsing
2. RTSP source creation
3. Invalid RTSP URL handling
4. Mock successful stream opening
5. Frame validation (None, empty, 3-channel BGR)
6. Disconnect handling mid-stream
7. Bounded reconnect behavior
8. Resource cleanup and idempotent close
9. Dashboard source state for RTSP
10. Pipeline integration with mocked RTSP frames
"""

from unittest.mock import MagicMock, patch
import cv2
import numpy as np
import pytest

from dashboard.services.dashboard_state import DashboardState
from dashboard.services.pipeline_service import PipelineService
from src.input.video_stream import VideoStream


# ---------------------------------------------------------------------------
# 1. RTSP Configuration Parsing
# ---------------------------------------------------------------------------


def test_1_rtsp_config_parsing():
    """Verify that RTSP and mobile HTTP stream configurations resolve with is_live=True."""
    stream_obj = VideoStream.__new__(VideoStream)

    # Standard RTSP dict
    res, is_live = stream_obj._resolve_source({
        "type": "rtsp",
        "url": "rtsp://192.168.1.100:8554/live",
    })
    assert res == "rtsp://192.168.1.100:8554/live"
    assert is_live is True

    # Mobile HTTP / MJPEG stream dict
    res, is_live = stream_obj._resolve_source({
        "type": "http",
        "url": "http://192.168.1.100:8080/video",
    })
    assert res == "http://192.168.1.100:8080/video"
    assert is_live is True

    # Raw RTSP string
    res, is_live = stream_obj._resolve_source("rtsp://192.168.1.100:8554/live")
    assert res == "rtsp://192.168.1.100:8554/live"
    assert is_live is True

    # Empty URL dict raises ValueError
    with pytest.raises(ValueError, match="non-empty 'url'"):
        stream_obj._resolve_source({"type": "rtsp", "url": "  "})


# ---------------------------------------------------------------------------
# 2. RTSP Source Creation via from_config()
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_2_rtsp_source_creation(mock_cap_cls):
    """Verify VideoStream.from_config() instantiates RTSP stream with reconnect params."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.get.side_effect = lambda prop: {
        cv2.CAP_PROP_FPS: 25.0,
        cv2.CAP_PROP_FRAME_WIDTH: 1280.0,
        cv2.CAP_PROP_FRAME_HEIGHT: 720.0,
        cv2.CAP_PROP_FRAME_COUNT: -1.0,
    }.get(prop, 0.0)
    mock_cap_cls.return_value = mock_cap

    settings = {
        "input": {
            "source": {"type": "rtsp", "url": "rtsp://192.168.1.100:8554/live"},
            "fps_limit": 25.0,
            "reconnect_attempts": 3,
            "reconnect_delay_seconds": 1.5,
        },
        "mobile_camera": {
            "reconnect": {"enabled": True, "max_attempts": 4, "delay_seconds": 2.0}
        },
    }

    stream = VideoStream.from_config(settings)
    try:
        assert stream.is_live is True
        assert stream.resolved_source == "rtsp://192.168.1.100:8554/live"
        assert stream.width == 1280
        assert stream.height == 720
        assert stream.fps == 25.0
        assert stream.reconnect_attempts == 4
        assert stream.reconnect_delay_seconds == 2.0
    finally:
        stream.release()


# ---------------------------------------------------------------------------
# 3. Invalid RTSP URL Handling
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_3_invalid_rtsp_url_handling(mock_cap_cls):
    """Verify that an unreachable/invalid RTSP stream raises RuntimeError and cleans up."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = False
    mock_cap_cls.return_value = mock_cap

    with pytest.raises(RuntimeError, match="Failed to open video source"):
        VideoStream(source="rtsp://unreachable-host:8554/live")

    mock_cap.release.assert_called_once()


# ---------------------------------------------------------------------------
# 4. Mock Successful Stream Opening
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_4_mock_successful_stream_opening(mock_cap_cls):
    """Verify that a successful RTSP stream establishes metadata and initial open state."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.get.side_effect = lambda prop: {
        cv2.CAP_PROP_FPS: 30.0,
        cv2.CAP_PROP_FRAME_WIDTH: 1920.0,
        cv2.CAP_PROP_FRAME_HEIGHT: 1080.0,
        cv2.CAP_PROP_FRAME_COUNT: -1.0,
    }.get(prop, 0.0)
    mock_cap_cls.return_value = mock_cap

    stream = VideoStream(source="rtsp://192.168.1.100:8554/live")
    try:
        assert stream.is_opened is True
        meta = stream.get_metadata()
        assert meta.width == 1920
        assert meta.height == 1080
        assert meta.fps == 30.0
        assert meta.is_live is True
    finally:
        stream.release()


# ---------------------------------------------------------------------------
# 5. Frame Validation (None, Empty, 3-Channel)
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_5_frame_validation(mock_cap_cls):
    """Verify that None, empty, or wrong-channel frames are rejected gracefully."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.get.side_effect = lambda prop: 30.0 if prop == cv2.CAP_PROP_FPS else 0.0
    mock_cap_cls.return_value = mock_cap

    stream = VideoStream(source="rtsp://192.168.1.100:8554/live")
    try:
        # 1. Driver returns ret=True but None frame
        mock_cap.read.return_value = (True, None)
        ok, frame = stream.read()
        assert ok is False
        assert frame is None

        # 2. Driver returns empty frame
        mock_cap.read.return_value = (True, np.array([]))
        ok, frame = stream.read()
        assert ok is False
        assert frame is None

        # 3. Driver returns single channel (grayscale) when 3-channel BGR is expected
        mock_cap.read.return_value = (True, np.zeros((480, 640), dtype=np.uint8))
        ok, frame = stream.read()
        assert ok is False
        assert frame is None

        # 4. Driver returns valid 3-channel BGR frame
        valid_bgr = np.zeros((480, 640, 3), dtype=np.uint8)
        mock_cap.read.return_value = (True, valid_bgr)
        ok, frame = stream.read()
        assert ok is True
        assert frame is not None
        assert frame.shape == (480, 640, 3)
    finally:
        stream.release()


# ---------------------------------------------------------------------------
# 6. Disconnect Handling Mid-Stream
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_6_disconnect_handling(mock_cap_cls):
    """Verify that a mid-stream network drop halts frame iteration cleanly without error."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.get.side_effect = lambda prop: 30.0 if prop == cv2.CAP_PROP_FPS else 0.0

    valid_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    # Stream yields 3 frames, then network disconnects (False, None)
    mock_cap.read.side_effect = [
        (True, valid_frame),
        (True, valid_frame),
        (True, valid_frame),
        (False, None),
    ]
    mock_cap_cls.return_value = mock_cap

    stream = VideoStream(source="rtsp://192.168.1.100:8554/live", reconnect_attempts=0)
    try:
        frames = list(stream)
        assert len(frames) == 3
        assert frames[0][0] == 0
        assert frames[2][0] == 2
    finally:
        stream.release()


# ---------------------------------------------------------------------------
# 7. Bounded Reconnect Behavior
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_7_reconnect_behavior(mock_cap_cls):
    """Verify that bounded reconnection attempts up to max_attempts then terminates."""
    initial_cap = MagicMock()
    initial_cap.isOpened.return_value = True
    initial_cap.get.side_effect = lambda prop: 30.0 if prop == cv2.CAP_PROP_FPS else 0.0
    # First read fails
    initial_cap.read.return_value = (False, None)

    # Next 2 reconnect attempts fail to open
    reconnect_fail = MagicMock()
    reconnect_fail.isOpened.return_value = False

    mock_cap_cls.side_effect = [initial_cap, reconnect_fail, reconnect_fail]

    stream = VideoStream(
        source="rtsp://192.168.1.100:8554/live",
        reconnect_attempts=2,
        reconnect_delay_seconds=0.01,
    )
    try:
        ok, frame = stream.read()
        assert ok is False
        assert frame is None
        # VideoCapture should have been instantiated 3 times (initial + 2 reconnect attempts)
        assert mock_cap_cls.call_count == 3
    finally:
        stream.release()


# ---------------------------------------------------------------------------
# 8. Cleanup and Idempotent Close
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_8_cleanup_idempotent_close(mock_cap_cls):
    """Verify that release() and close() are safe to call repeatedly on RTSP streams."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap_cls.return_value = mock_cap

    stream = VideoStream(source="rtsp://192.168.1.100:8554/live")
    assert stream.is_opened is True

    stream.release()
    assert stream.is_opened is False
    assert stream._cap is None

    # Repeated calls should not raise
    stream.release()
    stream.close()

    mock_cap.release.assert_called_once()


# ---------------------------------------------------------------------------
# 9. Dashboard Source State for RTSP
# ---------------------------------------------------------------------------


def test_9_dashboard_source_state_rtsp():
    """Verify DashboardState properly tracks RTSP source specifications and status."""
    state = DashboardState()
    state.source_type = "rtsp"
    state.source_val = "rtsp://192.168.1.100:8554/live"
    state.connection_status = "CONNECTED"

    assert state.source_type == "rtsp"
    assert state.source_val == "rtsp://192.168.1.100:8554/live"
    assert state.connection_status == "CONNECTED"

    # Simulate network disconnect transition
    state.connection_status = "DISCONNECTED"
    state.add_error("RTSP stream disconnected")
    assert state.connection_status == "DISCONNECTED"
    assert len(state.pipeline_errors) == 1


# ---------------------------------------------------------------------------
# 10. Pipeline Integration with Mocked RTSP Frames
# ---------------------------------------------------------------------------


@patch("cv2.VideoCapture")
def test_10_pipeline_integration_mock_rtsp(mock_cap_cls):
    """Verify full PipelineService execution using mocked RTSP frames."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.get.side_effect = lambda prop: {
        cv2.CAP_PROP_FPS: 25.0,
        cv2.CAP_PROP_FRAME_WIDTH: 640.0,
        cv2.CAP_PROP_FRAME_HEIGHT: 480.0,
        cv2.CAP_PROP_FRAME_COUNT: -1.0,
    }.get(prop, 0.0)

    synthetic_frame = np.full((480, 640, 3), 100, dtype=np.uint8)
    mock_cap.read.return_value = (True, synthetic_frame)
    mock_cap_cls.return_value = mock_cap

    service = PipelineService(
        source="rtsp://192.168.1.100:8554/live",
        source_type="rtsp",
        logging_enabled=False,
    )
    service.initialize()
    assert service.is_initialized is True

    try:
        # Process 3 frames
        res1 = service.process_frame()
        assert res1 is not None
        assert res1.frame_idx == 0
        assert res1.fps > 0

        res2 = service.process_frame()
        assert res2 is not None
        assert res2.frame_idx == 1

        assert service.stream.is_live is True
    finally:
        service.close()
        assert service.is_initialized is False
        assert service.stream.is_opened is False
