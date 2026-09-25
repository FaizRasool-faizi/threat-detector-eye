"""Automated unit and regression tests for ByteTrack object tracking."""

from pathlib import Path
import cv2
import numpy as np
import pytest

from src.detection.detector import Detection, YOLODetector
from src.tracking.tracker import ByteTracker, TrackedObject
from src.tracking.video_tracker import VideoTrackingPipeline
from src.utils.config_loader import get_project_root, load_settings


@pytest.fixture
def project_root() -> Path:
    return get_project_root()


@pytest.fixture
def tracker() -> ByteTracker:
    return ByteTracker.from_config(load_settings(), frame_rate=10)


@pytest.fixture
def detector() -> YOLODetector:
    return YOLODetector.from_config(load_settings())


@pytest.fixture
def short_video_path(project_root: Path) -> Path:
    path = project_root / "recordings" / "input" / "sample_short.mp4"
    assert path.exists(), f"Sample short video missing at: {path}"
    return path


def test_tracker_initialization(tracker: ByteTracker) -> None:
    """Verify tracker initializes with configuration parameters."""
    assert tracker is not None
    assert tracker.track_activation_threshold == 0.25
    assert tracker.lost_track_buffer == 30
    assert tracker.minimum_matching_threshold == 0.8
    assert tracker.minimum_consecutive_frames == 1


def test_track_id_continuity_and_trajectory(tracker: ByteTracker) -> None:
    """Verify positive integer Track ID, persistence across motion, and trajectory growth."""
    tracker.reset()

    # Simulate a single person moving smoothly across 5 frames: [x1, y1, x2, y2]
    # Frame 0: (100, 100, 150, 200) -> bottom_center = (125, 200)
    # Frame 1: (105, 100, 155, 200) -> bottom_center = (130, 200)
    # Frame 2: (110, 100, 160, 200) -> bottom_center = (135, 200)
    # Frame 3: (115, 100, 165, 200) -> bottom_center = (140, 200)
    # Frame 4: (120, 100, 170, 200) -> bottom_center = (145, 200)

    assigned_ids = []

    for frame_idx in range(5):
        shift = frame_idx * 5.0
        det = Detection(
            box=(100.0 + shift, 100.0, 150.0 + shift, 200.0),
            confidence=0.90,
            class_id=0,
            class_name="person",
            bottom_center=(125.0 + shift, 200.0),
        )

        active_tracks = tracker.update([det], frame_idx=frame_idx)
        assert len(active_tracks) == 1
        trk = active_tracks[0]

        # 1. Valid positive integer Track ID
        assert isinstance(trk.track_id, int)
        assert trk.track_id > 0
        assigned_ids.append(trk.track_id)

        # 2. Bottom-center coordinates validation
        expected_bc_x = 125.0 + shift
        assert abs(trk.bottom_center[0] - expected_bc_x) < 1.0
        assert abs(trk.bottom_center[1] - 200.0) < 1.0

        # 3. Trajectory growth
        assert len(trk.trajectory) == frame_idx + 1

    # 4. Continuity check: Track ID MUST remain identical across all 5 continuous frames
    assert len(set(assigned_ids)) == 1, f"Track ID switched unexpectedly: {assigned_ids}"


def test_multiple_objects_receive_separate_ids(tracker: ByteTracker) -> None:
    """Verify distinct objects receive different positive Track IDs."""
    tracker.reset()

    # Two clearly separated persons
    det1 = Detection(
        box=(50.0, 50.0, 100.0, 150.0),
        confidence=0.92,
        class_id=0,
        class_name="person",
        bottom_center=(75.0, 150.0),
    )
    det2 = Detection(
        box=(400.0, 50.0, 450.0, 150.0),
        confidence=0.88,
        class_id=0,
        class_name="person",
        bottom_center=(425.0, 150.0),
    )

    tracks = tracker.update([det1, det2], frame_idx=0)
    assert len(tracks) == 2

    id1, id2 = tracks[0].track_id, tracks[1].track_id
    assert id1 > 0 and id2 > 0
    assert id1 != id2, "Distinct objects must receive different Track IDs"


def test_empty_frame_handling(tracker: ByteTracker) -> None:
    """Verify tracker handles empty detection lists without crashing."""
    tracker.reset()
    tracks = tracker.update([], frame_idx=0)
    assert tracks == []


def test_video_tracking_pipeline_execution(
    detector: YOLODetector,
    tracker: ByteTracker,
    short_video_path: Path,
    project_root: Path,
) -> None:
    """Run tracking pipeline on the short video clip and verify output video readability."""
    pipeline = VideoTrackingPipeline(detector, tracker)
    output_path = project_root / "outputs" / "videos" / "test_tracking_output.mp4"

    result = pipeline.process_video(
        video_source=short_video_path,
        output_path=output_path,
        save_annotated=True,
    )

    # Validate tracking metrics
    assert result.frames_processed == 50
    assert result.frames_with_detections > 0
    assert result.unique_track_ids > 0
    assert result.average_active_tracks > 0
    assert result.average_processing_fps > 0
    assert result.average_tracking_latency_ms >= 0

    # Verify physical file existence and size
    assert output_path.exists(), f"Output video missing at {output_path}"
    assert output_path.stat().st_size > 10000, "Output video is suspiciously small"

    # Verify OpenCV readability
    cap = cv2.VideoCapture(str(output_path))
    assert cap.isOpened(), "Generated tracking video could not be opened by OpenCV"
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    assert w == 768
    assert h == 576
    assert frames == 50

    ret, frame = cap.read()
    assert ret and frame is not None and frame.shape == (576, 768, 3)
    cap.release()
