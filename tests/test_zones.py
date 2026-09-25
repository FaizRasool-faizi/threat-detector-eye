"""Comprehensive unit tests for polygon zones, geometry tests, and ZoneManager."""

import numpy as np
import pytest

from src.tracking.tracker import TrackedObject
from src.zones.zone import Zone
from src.zones.zone_manager import ZoneManager


@pytest.fixture
def sample_convex_zone_abs() -> Zone:
    """Rectangular absolute coordinate zone: [100, 100] to [300, 300]."""
    return Zone(
        zone_id="zone_abs_rect",
        name="Absolute Rectangle",
        description="Testing absolute coordinates",
        coordinate_mode="absolute",
        raw_polygon=[(100.0, 100.0), (300.0, 100.0), (300.0, 300.0), (100.0, 300.0)],
        color=(0, 255, 0),
        active=True,
    )


@pytest.fixture
def sample_non_convex_zone() -> Zone:
    """Non-convex (L-shaped) absolute coordinate polygon."""
    return Zone(
        zone_id="zone_l_shape",
        name="L-Shaped Zone",
        description="Non-convex polygon testing",
        coordinate_mode="absolute",
        raw_polygon=[
            (100.0, 100.0),
            (300.0, 100.0),
            (300.0, 200.0),
            (200.0, 200.0),
            (200.0, 300.0),
            (100.0, 300.0),
        ],
        color=(0, 0, 255),
        active=True,
    )


@pytest.fixture
def sample_normalized_zone() -> Zone:
    """Normalized coordinate zone [0.2, 0.2] to [0.8, 0.8]."""
    return Zone(
        zone_id="zone_norm",
        name="Normalized Zone",
        description="Testing normalized coordinates",
        coordinate_mode="normalized",
        raw_polygon=[(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)],
        color=(255, 0, 0),
        active=True,
    )


def test_clearly_inside_point(sample_convex_zone_abs: Zone) -> None:
    """1. Test point clearly inside the polygon."""
    assert sample_convex_zone_abs.contains_point((200.0, 200.0), 1000, 1000)


def test_clearly_outside_point(sample_convex_zone_abs: Zone) -> None:
    """2. Test point clearly outside the polygon."""
    assert not sample_convex_zone_abs.contains_point((50.0, 50.0), 1000, 1000)
    assert not sample_convex_zone_abs.contains_point((350.0, 200.0), 1000, 1000)


def test_boundary_point(sample_convex_zone_abs: Zone) -> None:
    """3. Test point exactly on the boundary edge (must be considered inside: >= 0)."""
    # Edge between (100, 100) and (300, 100) -> (200, 100)
    assert sample_convex_zone_abs.contains_point((200.0, 100.0), 1000, 1000)
    # Vertex (100, 100)
    assert sample_convex_zone_abs.contains_point((100.0, 100.0), 1000, 1000)
    # Edge between (300, 100) and (300, 300) -> (300, 200)
    assert sample_convex_zone_abs.contains_point((300.0, 200.0), 1000, 1000)


def test_convex_polygon(sample_convex_zone_abs: Zone) -> None:
    """4. Test standard convex polygon properties."""
    assert sample_convex_zone_abs.coordinate_mode == "absolute"
    poly = sample_convex_zone_abs.get_pixel_polygon(1000, 1000)
    assert poly.shape == (4, 1, 2)


def test_non_convex_polygon(sample_non_convex_zone: Zone) -> None:
    """5. Test non-convex (L-shaped) polygon correctly discriminates cutout region."""
    # Point inside the base of the L
    assert sample_non_convex_zone.contains_point((150.0, 150.0), 1000, 1000)
    assert sample_non_convex_zone.contains_point((150.0, 250.0), 1000, 1000)
    assert sample_non_convex_zone.contains_point((250.0, 150.0), 1000, 1000)

    # Point in the cutout notch of the L (250, 250) should be OUTSIDE
    assert not sample_non_convex_zone.contains_point((250.0, 250.0), 1000, 1000)


def test_invalid_polygon_fewer_than_three_vertices() -> None:
    """6. Test validation failure when polygon has fewer than 3 vertices."""
    with pytest.raises(ValueError, match="must have at least 3 vertices"):
        Zone(
            zone_id="invalid_line",
            name="Line Zone",
            description="",
            coordinate_mode="absolute",
            raw_polygon=[(0.0, 0.0), (10.0, 10.0)],
        )


def test_invalid_normalized_coordinates() -> None:
    """7. Test validation failure when normalized coordinates exceed [0, 1]."""
    with pytest.raises(ValueError, match="outside \\[0.0, 1.0\\] range"):
        Zone(
            zone_id="invalid_norm",
            name="Invalid Normalized",
            description="",
            coordinate_mode="normalized",
            raw_polygon=[(0.1, 0.1), (1.2, 0.5), (0.5, 0.9)],
        )


def test_absolute_coordinate_polygon(sample_convex_zone_abs: Zone) -> None:
    """8. Test absolute-coordinate polygon pixel mapping."""
    poly = sample_convex_zone_abs.get_pixel_polygon(800, 600)
    pts = poly.reshape((-1, 2))
    np.testing.assert_array_equal(
        pts,
        np.array([[100, 100], [300, 100], [300, 300], [100, 300]]),
    )


def test_normalized_coordinate_conversion_multiple_resolutions(
    sample_normalized_zone: Zone,
) -> None:
    """9. Test normalized coordinate scaling across various video resolutions."""
    # At 1000x500: [0.2*1000, 0.2*500] = [200, 100]
    p1 = sample_normalized_zone.get_pixel_polygon(1000, 500).reshape((-1, 2))
    assert p1[0, 0] == 200 and p1[0, 1] == 100
    assert p1[1, 0] == 800 and p1[1, 1] == 100
    assert p1[2, 0] == 800 and p1[2, 1] == 400
    assert p1[3, 0] == 200 and p1[3, 1] == 400

    # At 1920x1080
    p2 = sample_normalized_zone.get_pixel_polygon(1920, 1080).reshape((-1, 2))
    assert p2[0, 0] == 384 and p2[0, 1] == 216
    assert p2[2, 0] == 1536 and p2[2, 1] == 864


def test_multiple_zones_and_occupancy(
    sample_convex_zone_abs: Zone, sample_non_convex_zone: Zone
) -> None:
    """10, 11, 12. Test ZoneManager managing multiple zones and evaluating multiple objects."""
    manager = ZoneManager([sample_convex_zone_abs, sample_non_convex_zone])
    assert len(manager.zones) == 2
    assert len(manager.active_zones) == 2

    # Track 1: inside both zones at (150, 150)
    t1 = TrackedObject(
        track_id=1,
        class_id=0,
        class_name="person",
        confidence=0.9,
        box=(130.0, 100.0, 170.0, 150.0),
        bottom_center=(150.0, 150.0),
    )

    # Track 2: inside convex zone only at (250, 250) (cutout of L-shape)
    t2 = TrackedObject(
        track_id=2,
        class_id=0,
        class_name="person",
        confidence=0.85,
        box=(230.0, 200.0, 270.0, 250.0),
        bottom_center=(250.0, 250.0),
    )

    # Track 3: outside both at (500, 500)
    t3 = TrackedObject(
        track_id=3,
        class_id=0,
        class_name="person",
        confidence=0.8,
        box=(480.0, 450.0, 520.0, 500.0),
        bottom_center=(500.0, 500.0),
    )

    eval_res = manager.evaluate([t1, t2, t3], frame_width=1000, frame_height=1000)

    # Occupancy counts
    assert eval_res.get_occupancy("zone_abs_rect") == 2  # t1 and t2
    assert eval_res.get_occupancy("zone_l_shape") == 1  # t1 only

    # Track mapping
    assert set(eval_res.object_to_zones[1]) == {"zone_abs_rect", "zone_l_shape"}
    assert eval_res.object_to_zones[2] == ["zone_abs_rect"]
    assert eval_res.object_to_zones[3] == []


def test_disabled_inactive_zone_behavior() -> None:
    """13. Test disabled zone is excluded from occupancy evaluation."""
    inactive_zone = Zone(
        zone_id="zone_inactive",
        name="Inactive Zone",
        description="",
        coordinate_mode="absolute",
        raw_polygon=[(0.0, 0.0), (500.0, 0.0), (500.0, 500.0), (0.0, 500.0)],
        active=False,
    )
    manager = ZoneManager([inactive_zone])
    assert len(manager.active_zones) == 0

    t1 = TrackedObject(
        track_id=1,
        class_id=0,
        class_name="person",
        confidence=0.9,
        box=(10.0, 10.0, 50.0, 50.0),
        bottom_center=(30.0, 50.0),
    )

    eval_res = manager.evaluate([t1], frame_width=1000, frame_height=1000)
    assert eval_res.get_occupancy("zone_inactive") == 0
    assert not eval_res.is_object_in_zone(1, "zone_inactive")


def test_rendering_output_validation(sample_convex_zone_abs: Zone) -> None:
    """14. Test zone rendering modifies frame pixels and preserves dimensions."""
    frame = np.zeros((400, 400, 3), dtype=np.uint8)
    annotated = sample_convex_zone_abs.render(frame, occupancy_count=2, alpha=0.3)

    assert annotated.shape == (400, 400, 3)
    assert annotated.dtype == np.uint8
    # Pixels inside the polygon should now be non-zero due to the green fill (BGR: 0, 255, 0)
    assert np.any(annotated[200, 200] > 0)


def test_real_video_zones_integration() -> None:
    """Real-video integration test running YOLO, ByteTrack, ZoneManager, and video export."""
    from pathlib import Path
    import cv2
    from src.detection.detector import YOLODetector
    from src.input.video_stream import VideoStream
    from src.tracking.tracker import ByteTracker
    from src.utils.config_loader import get_project_root, load_settings

    root = get_project_root()
    video_source = root / "recordings" / "input" / "sample_short.mp4"
    output_path = root / "outputs" / "videos" / "test_zones_output.mp4"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    detector = YOLODetector.from_config(load_settings())
    tracker = ByteTracker.from_config(frame_rate=10)
    zone_manager = ZoneManager.from_config(root / "configs" / "zones.yaml")

    with VideoStream(video_source) as stream:
        meta = stream.get_metadata()
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(output_path), fourcc, meta.fps, (meta.width, meta.height))

        frames_processed = 0
        total_occupants_recorded = 0

        for frame_idx, frame in stream:
            # 1. Detection
            detections = detector.detect(frame)

            # 2. Tracking
            tracks = tracker.update(detections, frame_idx=frame_idx)

            # 3. Zone evaluation
            eval_res = zone_manager.evaluate(
                tracks, frame_width=meta.width, frame_height=meta.height, frame_idx=frame_idx
            )

            for occ in eval_res.zone_occupancies.values():
                total_occupants_recorded += occ.occupancy_count

            # 4. Render zones first (underlay), then tracking overlays (boxes, trails, IDs)
            annotated = zone_manager.annotate(frame, eval_res, alpha=0.22)
            annotated = tracker.annotate(annotated, tracks)

            # Add header status
            cv2.putText(
                annotated,
                f"Zone Pipeline | Frame: {frame_idx} | Tracks: {len(tracks)}",
                (15, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (0, 255, 255),
                2,
                cv2.LINE_AA,
            )

            writer.write(annotated)
            frames_processed += 1

        writer.release()

    # Verification assertions
    assert frames_processed == 50
    assert total_occupants_recorded > 0, "No zone occupancy detected during test clip"
    assert output_path.exists()
    assert output_path.stat().st_size > 10000

    # OpenCV readability verification
    cap = cv2.VideoCapture(str(output_path))
    assert cap.isOpened(), "Generated zone video could not be opened by OpenCV"
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    f_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()

    assert w == meta.width
    assert h == meta.height
    assert f_count == 50

