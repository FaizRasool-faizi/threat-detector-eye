"""Comprehensive unit and integration tests for virtual directional tripwires."""

import time
import numpy as np
import pytest

from src.storage.models import TripwireRecord
from src.tracking.tracker import TrackedObject
from src.zones.tripwire import (
    DirectionalVector,
    Tripwire,
    TripwireCrossingResult,
    calculate_traversal_direction,
    compute_segment_intersection,
)
from src.zones.zone import Zone
from src.zones.zone_manager import ZoneManager


# =============================================================================
# 1. MATHEMATICAL SEGMENT INTERSECTION TESTS
# =============================================================================


def test_segment_intersection_orthogonal():
    """Test orthogonal intersection between horizontal wire and vertical motion."""
    wire_p1 = (100.0, 200.0)
    wire_p2 = (500.0, 200.0)

    # Motion from (300, 100) down to (300, 300)
    motion_p1 = (300.0, 100.0)
    motion_p2 = (300.0, 300.0)

    res = compute_segment_intersection(wire_p1, wire_p2, motion_p1, motion_p2)
    assert res is not None
    ix, iy, u, v = res
    assert pytest.approx(ix, 0.01) == 300.0
    assert pytest.approx(iy, 0.01) == 200.0
    assert pytest.approx(u, 0.01) == 0.5  # Midpoint of wire
    assert pytest.approx(v, 0.01) == 0.5  # Midpoint of motion


def test_segment_intersection_oblique():
    """Test oblique non-perpendicular line crossing."""
    wire_p1 = (0.0, 0.0)
    wire_p2 = (200.0, 200.0)

    motion_p1 = (0.0, 200.0)
    motion_p2 = (200.0, 0.0)

    res = compute_segment_intersection(wire_p1, wire_p2, motion_p1, motion_p2)
    assert res is not None
    ix, iy, u, v = res
    assert pytest.approx(ix, 0.01) == 100.0
    assert pytest.approx(iy, 0.01) == 100.0


def test_segment_intersection_parallel_no_cross():
    """Test that parallel segments return None."""
    wire_p1 = (100.0, 100.0)
    wire_p2 = (500.0, 100.0)

    motion_p1 = (100.0, 150.0)
    motion_p2 = (500.0, 150.0)

    assert compute_segment_intersection(wire_p1, wire_p2, motion_p1, motion_p2) is None


def test_segment_intersection_near_miss():
    """Test that trajectories that fall short do not intersect."""
    wire_p1 = (100.0, 200.0)
    wire_p2 = (500.0, 200.0)

    # Motion stops just short of the wire (y=199)
    motion_p1 = (300.0, 100.0)
    motion_p2 = (300.0, 199.0)

    assert compute_segment_intersection(wire_p1, wire_p2, motion_p1, motion_p2) is None


# =============================================================================
# 2. DIRECTIONAL TRAVERSAL VECTOR TESTS
# =============================================================================


def test_directional_vector_horizontal_wire():
    """Test crossing direction calculation on a horizontal tripwire."""
    # Wire going from Left to Right: (100, 300) -> (500, 300)
    # Wire vector W = (400, 0)
    # Normal to left of W is pointing UP: (-wy, wx) = (0, 400) -> pointing down in screen coordinates
    # Let's verify top-to-bottom vs bottom-to-top
    wire_p1 = (100.0, 300.0)
    wire_p2 = (500.0, 300.0)

    # Motion from Top to Bottom: (300, 100) -> (300, 500)
    # W=(400, 0), M=(0, 400) -> cross = 400*400 - 0 = +160000 -> INBOUND
    dir_down = calculate_traversal_direction(wire_p1, wire_p2, (300.0, 100.0), (300.0, 500.0))
    assert dir_down == "INBOUND"

    # Motion from Bottom to Top: (300, 500) -> (300, 100)
    # W=(400, 0), M=(0, -400) -> cross = 400*(-400) = -160000 -> OUTBOUND
    dir_up = calculate_traversal_direction(wire_p1, wire_p2, (300.0, 500.0), (300.0, 100.0))
    assert dir_up == "OUTBOUND"


def test_directional_vector_vertical_wire():
    """Test crossing direction calculation on a vertical tripwire."""
    # Wire going from Top to Bottom: (300, 100) -> (300, 500)
    # W = (0, 400)
    wire_p1 = (300.0, 100.0)
    wire_p2 = (300.0, 500.0)

    # Motion from Right to Left: (500, 300) -> (100, 300)
    # M = (-400, 0) -> cross = 0*0 - 400*(-400) = +160000 -> INBOUND
    dir_left = calculate_traversal_direction(wire_p1, wire_p2, (500.0, 300.0), (100.0, 300.0))
    assert dir_left == "INBOUND"

    # Motion from Left to Right: (100, 300) -> (500, 300)
    # M = (400, 0) -> cross = 0*0 - 400*(400) = -160000 -> OUTBOUND
    dir_right = calculate_traversal_direction(wire_p1, wire_p2, (100.0, 300.0), (500.0, 300.0))
    assert dir_right == "OUTBOUND"


# =============================================================================
# 3. TRIPWIRE CLASS & BREACH POLICY TESTS
# =============================================================================


def test_tripwire_inbound_breach_policy():
    """Test that INBOUND tripwire breaches only on inbound traversal, not outbound."""
    tw = Tripwire(
        tripwire_id="tw_fence",
        name="Perimeter Fence",
        coordinate_mode="absolute",
        line_coordinates=[(100.0, 300.0), (500.0, 300.0)],
        directional_vector=DirectionalVector.INBOUND,
        severity="CRITICAL",
        debounce_seconds=0.1,
    )

    # 1. Inbound crossing (top to bottom) -> Breach!
    r1 = tw.check_crossing(
        track_id=1,
        prev_pos=(300.0, 200.0),
        curr_pos=(300.0, 400.0),
        frame_width=640,
        frame_height=480,
        object_class="person",
        timestamp=100.0,
    )
    assert r1 is not None
    assert r1.is_breach is True
    assert r1.traversal_direction == "INBOUND"
    assert r1.severity == "CRITICAL"
    assert pytest.approx(r1.intersection_point[0], 0.1) == 300.0
    assert pytest.approx(r1.intersection_point[1], 0.1) == 300.0

    # 2. Outbound crossing for track 2 (bottom to top) -> Crossing detected but is_breach=False
    r2 = tw.check_crossing(
        track_id=2,
        prev_pos=(350.0, 400.0),
        curr_pos=(350.0, 200.0),
        frame_width=640,
        frame_height=480,
        object_class="person",
        timestamp=101.0,
    )
    assert r2 is not None
    assert r2.is_breach is False
    assert r2.traversal_direction == "OUTBOUND"


def test_tripwire_bidirectional_breach_policy():
    """Test that BIDIRECTIONAL tripwire triggers breach for both directions."""
    tw = Tripwire(
        tripwire_id="tw_gate",
        name="Gate Line",
        coordinate_mode="absolute",
        line_coordinates=[(100.0, 300.0), (500.0, 300.0)],
        directional_vector="BIDIRECTIONAL",
        debounce_seconds=0.1,
    )

    r_in = tw.check_crossing(
        track_id=10,
        prev_pos=(300.0, 100.0),
        curr_pos=(300.0, 500.0),
        frame_width=640,
        frame_height=480,
        timestamp=10.0,
    )
    assert r_in is not None
    assert r_in.is_breach is True

    r_out = tw.check_crossing(
        track_id=11,
        prev_pos=(300.0, 500.0),
        curr_pos=(300.0, 100.0),
        frame_width=640,
        frame_height=480,
        timestamp=11.0,
    )
    assert r_out is not None
    assert r_out.is_breach is True


def test_tripwire_high_speed_running_vs_walking():
    """Test crossing detection across diverse velocities (walking vs sprinting)."""
    tw = Tripwire(
        tripwire_id="tw_speed",
        name="Speed Test Wire",
        coordinate_mode="normalized",
        line_coordinates=[(0.1, 0.5), (0.9, 0.5)],
        directional_vector="INBOUND",
        debounce_seconds=0.0,
    )

    # 1. Slow walk (moved 10px across wire)
    # Wire at y = 0.5 * 1000 = 500px
    r_walk = tw.check_crossing(
        track_id=101,
        prev_pos=(500.0, 495.0),
        curr_pos=(500.0, 505.0),
        frame_width=1000,
        frame_height=1000,
        fps=25.0,
        timestamp=1.0,
    )
    assert r_walk is not None
    assert r_walk.speed_px_per_sec == pytest.approx(10.0 * 25.0, 1.0)

    # 2. Fast sprint (jumped 200px across wire in 1 frame)
    r_run = tw.check_crossing(
        track_id=102,
        prev_pos=(500.0, 400.0),
        curr_pos=(500.0, 600.0),
        frame_width=1000,
        frame_height=1000,
        fps=25.0,
        timestamp=2.0,
    )
    assert r_run is not None
    assert r_run.speed_px_per_sec == pytest.approx(200.0 * 25.0, 1.0)


def test_tripwire_multi_segment_polyline():
    """Test tripwire with multiple connected segments (L-shaped perimeter)."""
    tw = Tripwire(
        tripwire_id="tw_polyline",
        name="L-Shaped Perimeter",
        coordinate_mode="absolute",
        line_coordinates=[(100.0, 100.0), (400.0, 100.0), (400.0, 400.0)],
        directional_vector="BIDIRECTIONAL",
        debounce_seconds=0.0,
    )

    # Cross horizontal segment (segment 0)
    r_seg0 = tw.check_crossing(
        track_id=201,
        prev_pos=(250.0, 50.0),
        curr_pos=(250.0, 150.0),
        frame_width=640,
        frame_height=480,
    )
    assert r_seg0 is not None
    assert pytest.approx(r_seg0.intersection_point[0], 0.1) == 250.0
    assert pytest.approx(r_seg0.intersection_point[1], 0.1) == 100.0

    # Cross vertical segment (segment 1)
    r_seg1 = tw.check_crossing(
        track_id=202,
        prev_pos=(350.0, 250.0),
        curr_pos=(450.0, 250.0),
        frame_width=640,
        frame_height=480,
    )
    assert r_seg1 is not None
    assert pytest.approx(r_seg1.intersection_point[0], 0.1) == 400.0
    assert pytest.approx(r_seg1.intersection_point[1], 0.1) == 250.0


def test_tripwire_debounce_prevents_duplicate_spam():
    """Test that debouncing prevents repeated spam alerts for the same track."""
    tw = Tripwire(
        tripwire_id="tw_deb",
        name="Debounce Wire",
        coordinate_mode="absolute",
        line_coordinates=[(100.0, 200.0), (500.0, 200.0)],
        directional_vector="BIDIRECTIONAL",
        debounce_seconds=2.0,
    )

    # First crossing at t=10.0 -> Allowed
    r1 = tw.check_crossing(
        track_id=99,
        prev_pos=(300.0, 150.0),
        curr_pos=(300.0, 250.0),
        frame_width=640,
        frame_height=480,
        timestamp=10.0,
    )
    assert r1 is not None

    # Immediate second crossing at t=10.5 -> Debounced
    r2 = tw.check_crossing(
        track_id=99,
        prev_pos=(305.0, 150.0),
        curr_pos=(305.0, 250.0),
        frame_width=640,
        frame_height=480,
        timestamp=10.5,
    )
    assert r2 is None

    # Crossing after debounce window at t=12.1 -> Allowed
    r3 = tw.check_crossing(
        track_id=99,
        prev_pos=(310.0, 150.0),
        curr_pos=(310.0, 250.0),
        frame_width=640,
        frame_height=480,
        timestamp=12.1,
    )
    assert r3 is not None


def test_tripwire_breach_strobe_and_rendering():
    """Test breach flash state and frame rendering with arrows and badges."""
    tw = Tripwire(
        tripwire_id="tw_render",
        name="Gate Bravo",
        coordinate_mode="absolute",
        line_coordinates=[(100.0, 200.0), (500.0, 200.0)],
        directional_vector="INBOUND",
        breach_flash_duration=1.5,
    )

    frame = np.zeros((480, 640, 3), dtype=np.uint8)

    # Render in normal state
    rendered = tw.render(frame.copy(), current_time=50.0)
    assert rendered.shape == (480, 640, 3)

    # Trigger breach
    tw.check_crossing(
        track_id=5,
        prev_pos=(300.0, 100.0),
        curr_pos=(300.0, 300.0),
        frame_width=640,
        frame_height=480,
        timestamp=100.0,
    )
    assert tw.is_currently_breached(current_time=100.5) is True
    assert tw.is_currently_breached(current_time=102.0) is False

    # Render in breach state
    breach_rendered = tw.render(frame.copy(), current_time=100.5)
    # Should have drawn breach color (red)
    assert np.any(breach_rendered[:, :, 2] > 0)


def test_tripwire_serialization_and_db_model_roundtrip():
    """Test serialization to dict and database TripwireRecord."""
    tw = Tripwire(
        tripwire_id="tw_db",
        name="South Perimeter Wall",
        camera_id="CAM-SOUTH-01",
        description="South boundary tripwire",
        coordinate_mode="normalized",
        line_coordinates=[(0.1, 0.4), (0.9, 0.4)],
        directional_vector="INBOUND",
        severity="HIGH",
        active=True,
    )

    # To/From Dict
    d = tw.to_dict()
    tw2 = Tripwire.from_dict(d)
    assert tw2.tripwire_id == tw.tripwire_id
    assert tw2.name == tw.name
    assert tw2.directional_vector == "INBOUND"

    # To/From Database Record
    rec = tw.to_record()
    assert isinstance(rec, TripwireRecord)
    assert rec.id == "tw_db"
    assert rec.camera_id == "CAM-SOUTH-01"

    tw3 = Tripwire.from_record(rec)
    assert tw3.tripwire_id == "tw_db"
    assert len(tw3.line_coordinates) == 2


# =============================================================================
# 4. ZONEMANAGER INTEGRATION TESTS
# =============================================================================


def test_zone_manager_simultaneous_zone_and_tripwire_evaluation():
    """Test ZoneManager evaluating both polygon occupancies and tripwire breaches."""
    zone = Zone(
        zone_id="restricted_inner",
        name="Inner Sanctum",
        description="Inner restricted perimeter",
        coordinate_mode="absolute",
        raw_polygon=[(200.0, 200.0), (400.0, 200.0), (400.0, 400.0), (200.0, 400.0)],
        active=True,
    )

    wire = Tripwire(
        tripwire_id="wire_fence",
        name="Perimeter Boundary Wire",
        coordinate_mode="absolute",
        line_coordinates=[(100.0, 200.0), (500.0, 200.0)],
        directional_vector="INBOUND",
        active=True,
    )

    zm = ZoneManager(zones=[zone], tripwires=[wire])
    assert len(zm.zones) == 1
    assert len(zm.tripwires) == 1

    # Track 1 crosses tripwire and enters polygon zone
    track1 = TrackedObject(
        track_id=1,
        class_id=0,
        class_name="person",
        confidence=0.92,
        box=(280.0, 210.0, 320.0, 270.0),
        bottom_center=(300.0, 270.0),  # Inside zone and across wire
        previous_bottom_center=(300.0, 150.0),  # Outside wire
    )

    eval_result = zm.evaluate(
        tracks=[track1],
        frame_width=640,
        frame_height=480,
        frame_idx=1,
    )

    # 1. Polygon zone check
    assert eval_result.get_occupancy("restricted_inner") == 1
    assert eval_result.is_object_in_zone(1, "restricted_inner") is True

    # 2. Tripwire breach check
    assert eval_result.has_tripwire_breach is True
    assert len(eval_result.tripwire_breaches) == 1
    breach = eval_result.tripwire_breaches[0]
    assert breach.tripwire_id == "wire_fence"
    assert breach.track_id == 1
    assert breach.traversal_direction == "INBOUND"

    # 3. Annotation test
    canvas = np.zeros((480, 640, 3), dtype=np.uint8)
    annotated = zm.annotate(canvas, eval_result)
    assert annotated.shape == (480, 640, 3)
    assert np.any(annotated > 0)


def test_zone_manager_from_config_loads_tripwires():
    """Test ZoneManager.from_config successfully loads both zones and tripwires."""
    zm = ZoneManager.from_config("configs/zones.yaml")
    assert len(zm.zones) >= 2
    assert len(zm.tripwires) >= 2

    # Check tripwire loaded correctly
    fence = zm.get_tripwire("tripwire_perimeter_fence")
    assert fence is not None
    assert fence.directional_vector == "INBOUND"
    assert fence.severity == "HIGH"
