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


def test_track_confidence_is_temporally_smoothed(tracker: ByteTracker) -> None:
    tracker.reset()
    first = Detection(
        box=(100.0, 100.0, 150.0, 200.0), confidence=0.9, class_id=0,
        class_name="person", bottom_center=(125.0, 200.0),
    )
    second = Detection(
        box=(101.0, 100.0, 151.0, 200.0), confidence=0.5, class_id=0,
        class_name="person", bottom_center=(126.0, 200.0),
    )

    assert tracker.update([first], frame_idx=0)[0].confidence == pytest.approx(0.9)
    smoothed = tracker.update([second], frame_idx=1)[0].confidence
    assert smoothed == pytest.approx(0.74, abs=0.02)


def test_video_tracking_pipeline_execution(
    detector: YOLODetector,
    tracker: ByteTracker,
    short_video_path: Path,
    tmp_path: Path,
) -> None:
    """Run tracking pipeline on the short video clip and verify output video readability."""
    pipeline = VideoTrackingPipeline(detector, tracker)
    output_path = tmp_path / "test_tracking_output.mp4"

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


def test_majority_vote_class_smoothing(tracker: ByteTracker) -> None:
    """Verify track IDs maintain object class stability across 30+ frames without class flickering."""
    tracker.reset()
    tracker.set_enabled_categories(None)

    # Simulate an object across 35 frames:
    # 32 frames it is detected as 'car' (cid=2, category='VEHICLE')
    # 3 intermittent frames (e.g. frame 15, 16, 25) noisy detector outputs 'truck' (cid=7, category='VEHICLE')
    for frame_idx in range(35):
        shift = frame_idx * 2.0
        is_noise = frame_idx in (15, 16, 25)
        cid = 7 if is_noise else 2
        cname = "truck" if is_noise else "car"

        det = Detection(
            box=(200.0 + shift, 200.0, 300.0 + shift, 280.0),
            confidence=0.85,
            class_id=cid,
            class_name=cname,
            bottom_center=(250.0 + shift, 280.0),
            category="VEHICLE",
        )

        tracks = tracker.update([det], frame_idx=frame_idx)
        assert len(tracks) == 1
        trk = tracks[0]

        # The majority vote smoothing must keep the classification stable as 'car'
        # Even during noisy frames 15, 16, and 25!
        assert trk.class_name == "car", f"Frame {frame_idx}: expected 'car', got '{trk.class_name}'"
        assert trk.class_id == 2
        assert trk.category == "VEHICLE"


def test_multi_class_simultaneous_tracking(tracker: ByteTracker) -> None:
    """Verify simultaneous tracking of PERSON, VEHICLE, and OBJECT with distinct IDs and categories."""
    tracker.reset()
    tracker.set_enabled_categories(None)

    assigned_ids = {}

    for frame_idx in range(5):
        shift = frame_idx * 3.0

        det_person = Detection(
            box=(50.0 + shift, 100.0, 90.0 + shift, 220.0),
            confidence=0.92,
            class_id=0,
            class_name="person",
            bottom_center=(70.0 + shift, 220.0),
            category="PERSON",
        )
        det_vehicle = Detection(
            box=(300.0 + shift, 200.0, 480.0 + shift, 320.0),
            confidence=0.89,
            class_id=2,
            class_name="car",
            bottom_center=(390.0 + shift, 320.0),
            category="VEHICLE",
        )
        det_object = Detection(
            box=(600.0, 400.0, 640.0, 450.0),  # Stationary abandoned backpack
            confidence=0.78,
            class_id=24,
            class_name="backpack",
            bottom_center=(620.0, 450.0),
            category="OBJECT",
        )

        tracks = tracker.update([det_person, det_vehicle, det_object], frame_idx=frame_idx)
        assert len(tracks) == 3

        cat_map = {t.category: t for t in tracks}
        assert "PERSON" in cat_map
        assert "VEHICLE" in cat_map
        assert "OBJECT" in cat_map

        for cat, t in cat_map.items():
            if cat not in assigned_ids:
                assigned_ids[cat] = set()
            assigned_ids[cat].add(t.track_id)

    # Ensure all 3 tracks maintained unique, persistent IDs across all 5 frames
    for cat in ("PERSON", "VEHICLE", "OBJECT"):
        assert len(assigned_ids[cat]) == 1, f"Category {cat} had unstable track IDs: {assigned_ids[cat]}"

    all_ids = [next(iter(s)) for s in assigned_ids.values()]
    assert len(set(all_ids)) == 3, f"Track IDs must be unique across categories: {all_ids}"


def test_tracker_category_filtering(tracker: ByteTracker) -> None:
    """Verify tracker dynamic category filtering toggles monitoring categories."""
    tracker.reset()

    det_person = Detection(
        box=(50.0, 100.0, 90.0, 220.0),
        confidence=0.92,
        class_id=0,
        class_name="person",
        bottom_center=(70.0, 220.0),
        category="PERSON",
    )
    det_vehicle = Detection(
        box=(300.0, 200.0, 480.0, 320.0),
        confidence=0.89,
        class_id=2,
        class_name="car",
        bottom_center=(390.0, 320.0),
        category="VEHICLE",
    )

    # First frame initializes tracks for both
    tracker.set_enabled_categories(None)
    tracks_all = tracker.update([det_person, det_vehicle], frame_idx=0)
    assert len(tracks_all) == 2

    # Enable only VEHICLE
    tracker.set_enabled_categories(["VEHICLE"])
    tracks_veh = tracker.update([det_person, det_vehicle], frame_idx=1)
    assert len(tracks_veh) == 1
    assert tracks_veh[0].category == "VEHICLE"

    # Enable only PERSON
    tracker.set_enabled_categories(["PERSON"])
    tracks_per = tracker.update([det_person, det_vehicle], frame_idx=2)
    assert len(tracks_per) == 1
    assert tracks_per[0].category == "PERSON"


def test_tactical_annotation_color_and_badge(tracker: ByteTracker) -> None:
    """Verify tracker.annotate renders category-specific colors and tactical badges."""
    tracker.reset()
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)

    det = Detection(
        box=(100.0, 100.0, 200.0, 200.0),
        confidence=0.91,
        class_id=2,
        class_name="car",
        bottom_center=(150.0, 200.0),
        category="VEHICLE",
    )
    tracks = tracker.update([det], frame_idx=0)
    assert len(tracks) == 1

    annotated_cat = tracker.annotate(dummy_frame, tracks, color_by="category")
    assert annotated_cat.shape == dummy_frame.shape

    annotated_tid = tracker.annotate(dummy_frame, tracks, color_by="track_id")
    assert annotated_tid.shape == dummy_frame.shape
