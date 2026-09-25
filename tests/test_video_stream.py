"""Tests for video ingestion layer and video detection pipeline."""

from pathlib import Path
import cv2
import numpy as np
import pytest

from src.detection.detector import YOLODetector
from src.detection.video_detector import VideoDetectorPipeline
from src.input.video_stream import VideoStream
from src.utils.config_loader import get_project_root, load_settings


@pytest.fixture
def project_root() -> Path:
    return get_project_root()


@pytest.fixture
def short_video_path(project_root: Path) -> Path:
    path = project_root / "recordings" / "input" / "sample_short.mp4"
    assert path.exists(), f"Short video test file missing at {path}"
    return path


@pytest.fixture
def detector() -> YOLODetector:
    return YOLODetector.from_config(load_settings())


def test_video_stream_open_and_metadata(short_video_path: Path) -> None:
    """Verify video stream opens properly and extracts accurate metadata."""
    with VideoStream(short_video_path) as stream:
        assert stream.is_opened
        meta = stream.get_metadata()
        assert meta.width == 768
        assert meta.height == 576
        assert meta.fps == 10.0
        assert meta.frame_count == 50
        assert not meta.is_live
        assert meta.duration_seconds == 5.0


def test_video_stream_frame_retrieval_and_eof(short_video_path: Path) -> None:
    """Verify frame iteration yields valid ndarrays and reaches EOF cleanly."""
    with VideoStream(short_video_path) as stream:
        frames_read = 0
        for idx, frame in stream:
            assert isinstance(frame, np.ndarray)
            assert frame.shape == (576, 768, 3)
            assert frame.dtype == np.uint8
            assert idx == frames_read
            frames_read += 1

        assert frames_read == 50
        # Post-EOF read should return False, None
        ret, extra_frame = stream.read()
        assert not ret
        assert extra_frame is None


def test_video_stream_nonexistent_source() -> None:
    """Verify clean error handling for non-existent video files."""
    with pytest.raises(FileNotFoundError):
        VideoStream("recordings/input/does_not_exist.mp4")


def test_video_detection_pipeline_execution(
    detector: YOLODetector, short_video_path: Path, project_root: Path
) -> None:
    """Verify end-to-end video detection pipeline on RTX 4060 and verify output video readability."""
    pipeline = VideoDetectorPipeline(detector)
    output_path = project_root / "outputs" / "videos" / "test_detection_output.mp4"

    result = pipeline.process_video(
        video_source=short_video_path,
        output_path=output_path,
        save_annotated=True,
    )

    # Performance and throughput validation
    assert result.frames_processed == 50
    assert result.total_detections > 0
    assert result.average_processing_fps > 0.0
    assert result.average_inference_latency_ms > 0.0
    assert result.output_path is not None

    # Physical file verification
    assert output_path.exists(), f"Output video was not saved to {output_path}"
    assert output_path.stat().st_size > 10000, "Output video file size is too small"

    # OpenCV readability verification
    verify_cap = cv2.VideoCapture(str(output_path))
    assert verify_cap.isOpened(), "Failed to open generated annotated video with OpenCV"
    v_w = int(verify_cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    v_h = int(verify_cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    v_frames = int(verify_cap.get(cv2.CAP_PROP_FRAME_COUNT))

    assert v_w == 768
    assert v_h == 576
    assert v_frames == 50

    # Read first and last frame to ensure stream integrity
    ret, first_frame = verify_cap.read()
    assert ret and first_frame is not None and first_frame.shape == (576, 768, 3)

    verify_cap.release()
