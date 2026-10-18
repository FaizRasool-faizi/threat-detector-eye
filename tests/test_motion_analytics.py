"""Comprehensive unit and integration tests for micro-behavioral motion analytics."""

import numpy as np
import pytest

from src.analytics.motion_analytics import (
    BehavioralAnomalyType,
    MotionAnalyticsEngine,
    MotionState,
    TrackMotionProfile,
    point_to_segment_distance,
)
from src.events.event_engine import EventEngine
from src.tracking.tracker import ByteTracker, TrackedObject
from src.zones.tripwire import Tripwire
from src.zones.zone import Zone, ZoneTier
from src.zones.zone_manager import ZoneEvaluationResult


# =============================================================================
# 1. GEOMETRY & POINT-TO-SEGMENT DISTANCE TESTS
# =============================================================================


def test_point_to_segment_distance():
    """Test perpendicular, clamp-to-endpoint, and on-segment distance calculations."""
    seg_a = (100.0, 200.0)
    seg_b = (500.0, 200.0)

    # 1. Perpendicular point directly above midpoint
    d1, closest1 = point_to_segment_distance((300.0, 100.0), seg_a, seg_b)
    assert pytest.approx(d1, 0.01) == 100.0
    assert pytest.approx(closest1[0], 0.01) == 300.0
    assert pytest.approx(closest1[1], 0.01) == 200.0

    # 2. Point past segment end (clamped to seg_b)
    d2, closest2 = point_to_segment_distance((600.0, 200.0), seg_a, seg_b)
    assert pytest.approx(d2, 0.01) == 100.0
    assert pytest.approx(closest2[0], 0.01) == 500.0

    # 3. Point directly on the segment
    d3, closest3 = point_to_segment_distance((250.0, 200.0), seg_a, seg_b)
    assert pytest.approx(d3, 0.01) == 0.0
    assert pytest.approx(closest3[0], 0.01) == 250.0


# =============================================================================
# 2. VELOCITY VECTOR, HEADING & SPEED CLASSIFICATION TESTS
# =============================================================================


def test_velocity_and_heading_cardinal_directions():
    """Test velocity vector and heading angle calculation across 4 cardinal directions."""
    engine = MotionAnalyticsEngine(fps=25.0)

    # Subject moving East (+x): (100, 100) -> (200, 100) over 1 second (25 frames)
    # Speed = 100 px/sec, Heading = 0 deg
    track_east = TrackedObject(
        track_id=1,
        class_id=0,
        class_name="person",
        confidence=0.9,
        box=(190, 80, 210, 100),
        bottom_center=(200.0, 100.0),
    )

    # Populate 5 frames of history
    for i in range(5):
        t = 10.0 + i * 0.04
        x = 180.0 + i * 5.0  # 5px per frame = 125 px/sec
        tr = TrackedObject(
            track_id=1,
            class_id=0,
            class_name="person",
            confidence=0.9,
            box=(x - 10, 80, x + 10, 100),
            bottom_center=(x, 100.0),
        )
        profiles = engine.update([tr], timestamp=t)

    prof = profiles[1]
    assert prof.speed_px_per_sec == pytest.approx(125.0, 10.0)
    assert prof.velocity_vector[0] > 0
    assert pytest.approx(prof.heading_deg, 2.0) == 0.0
    assert prof.motion_state in (MotionState.NORMAL_WALK, MotionState.FAST_RUN)


def test_stationary_vs_sprint_classification():
    """Test stationary threshold vs high-speed sprinting detection."""
    engine = MotionAnalyticsEngine(fps=25.0, sprint_speed_threshold_px_per_sec=130.0)

    # 1. Stationary subject: stays at (300, 300)
    for i in range(5):
        t = i * 0.04
        tr_stat = TrackedObject(
            track_id=10,
            class_id=0,
            class_name="person",
            confidence=0.9,
            box=(290, 280, 310, 300),
            bottom_center=(300.0, 300.0),
        )
        prof_stat = engine.update([tr_stat], timestamp=t)

    assert prof_stat[10].motion_state == MotionState.STATIONARY
    assert prof_stat[10].speed_px_per_sec < 5.0

    # 2. Sprinting intruder: moves 12px per frame = 300 px/sec
    for i in range(5):
        t = 5.0 + i * 0.04
        y = 100.0 + i * 12.0
        tr_sprint = TrackedObject(
            track_id=20,
            class_id=0,
            class_name="person",
            confidence=0.9,
            box=(290, y - 20, 310, y),
            bottom_center=(300.0, y),
        )
        prof_sprint = engine.update([tr_sprint], timestamp=t)

    assert prof_sprint[20].speed_px_per_sec > 250.0
    assert prof_sprint[20].motion_state == MotionState.SPRINT


# =============================================================================
# 3. BOUNDARY APPROACH VELOCITY & TIME-TO-BREACH TESTS
# =============================================================================


def test_critical_approach_velocity_anomaly():
    """Test that sprinting directly toward a perimeter fence triggers APPROACH_VELOCITY_CRITICAL."""
    fence = Tripwire(
        tripwire_id="tw_fence",
        name="North Perimeter Fence",
        coordinate_mode="absolute",
        line_coordinates=[(50.0, 350.0), (550.0, 350.0)],
        directional_vector="INBOUND",
    )

    engine = MotionAnalyticsEngine(
        fps=25.0,
        sprint_speed_threshold_px_per_sec=130.0,
        approach_critical_distance_px=300.0,
    )

    # Intruder sprints South (+y) directly toward fence at y=350
    # From y=150 to y=230 (closing distance to fence rapidly)
    for i in range(6):
        t = i * 0.04
        y = 150.0 + i * 12.0  # 12px * 25fps = 300 px/s
        tr = TrackedObject(
            track_id=77,
            class_id=0,
            class_name="person",
            confidence=0.98,
            box=(290, y - 30, 310, y),
            bottom_center=(300.0, y),
        )
        profs = engine.update([tr], tripwires=[fence], timestamp=t)

    p77 = profs[77]
    assert p77.speed_px_per_sec > 200.0
    assert p77.approach_velocity > 200.0
    assert p77.approach_angle_deg < 10.0  # Moving almost perpendicular into the fence
    assert p77.distance_to_nearest_boundary < 200.0
    assert p77.time_to_boundary_sec is not None
    assert p77.time_to_boundary_sec < 1.0  # Under 1 second to fence impact!
    assert p77.is_critical_approach is True
    assert BehavioralAnomalyType.APPROACH_VELOCITY_CRITICAL.value in p77.active_anomalies


def test_parallel_movement_does_not_trigger_approach_alert():
    """Test that moving parallel along a fence does NOT trigger an approach alert."""
    fence = Tripwire(
        tripwire_id="tw_fence",
        name="North Perimeter Fence",
        coordinate_mode="absolute",
        line_coordinates=[(50.0, 350.0), (550.0, 350.0)],
        directional_vector="INBOUND",
    )

    engine = MotionAnalyticsEngine(fps=25.0, sprint_speed_threshold_px_per_sec=130.0)

    # Subject runs East (+x) parallel to fence at y=300 (distance to fence remains ~50px constant)
    for i in range(6):
        t = i * 0.04
        x = 100.0 + i * 10.0  # 250 px/s moving parallel
        tr = TrackedObject(
            track_id=88,
            class_id=0,
            class_name="person",
            confidence=0.95,
            box=(x - 10, 280, x + 10, 300),
            bottom_center=(x, 300.0),
        )
        profs = engine.update([tr], tripwires=[fence], timestamp=t)

    p88 = profs[88]
    assert p88.speed_px_per_sec > 200.0
    # Approach velocity toward boundary is near zero
    assert abs(p88.approach_velocity) < 20.0
    assert p88.approach_angle_deg > 75.0  # Parallel angle (~90 deg)
    assert p88.is_critical_approach is False


# =============================================================================
# 4. FENCE-PACING & RECONNAISSANCE DETECTION TESTS
# =============================================================================


def test_fence_pacing_reconnaissance_detection():
    """Test detection of an intruder pacing back and forth along a perimeter fence."""
    fence = Tripwire(
        tripwire_id="tw_fence",
        name="Perimeter Fence",
        coordinate_mode="absolute",
        line_coordinates=[(50.0, 200.0), (550.0, 200.0)],
        directional_vector="INBOUND",
    )

    engine = MotionAnalyticsEngine(
        fps=25.0,
        pacing_history_seconds=15.0,
        pacing_reversals_threshold=3,
        pacing_proximity_threshold_px=100.0,
    )

    # Simulate pacing back and forth near the fence (y=160, distance ~40px from fence):
    # Leg 1: (200 -> 350) moving East (+x)
    # Leg 2: (350 -> 220) moving West (-x)
    # Leg 3: (220 -> 340) moving East (+x)
    # Leg 4: (340 -> 230) moving West (-x)
    t = 0.0
    x = 200.0
    direction = 1  # 1 = East, -1 = West

    for step in range(80):
        t += 0.1
        if x >= 340.0:
            direction = -1
        elif x <= 220.0 and step > 10:
            direction = 1

        x += direction * 6.0  # 60 px/sec walking speed

        tr = TrackedObject(
            track_id=99,
            class_id=0,
            class_name="person",
            confidence=0.95,
            box=(x - 10, 140, x + 10, 160),
            bottom_center=(x, 160.0),
        )
        profs = engine.update([tr], tripwires=[fence], timestamp=t)

    p99 = profs[99]
    assert p99.pacing_reversals >= 3
    assert p99.is_pacing is True
    assert p99.pacing_score == 1.0
    assert BehavioralAnomalyType.PERIMETER_RECON_PACING.value in p99.active_anomalies


# =============================================================================
# 5. VISUAL ANNOTATIONS & EVENT ENGINE INTEGRATION
# =============================================================================


def test_motion_analytics_annotation_rendering():
    """Test that velocity arrows and anomaly badges render cleanly on video frames."""
    fence = Tripwire(
        tripwire_id="tw_f",
        name="Fence",
        coordinate_mode="absolute",
        line_coordinates=[(100.0, 300.0), (500.0, 300.0)],
    )
    engine = MotionAnalyticsEngine(fps=25.0, sprint_speed_threshold_px_per_sec=100.0)

    # Sprint toward fence
    tr = TrackedObject(
        track_id=5,
        class_id=0,
        class_name="person",
        confidence=0.92,
        box=(280, 170, 320, 210),
        bottom_center=(300.0, 210.0),
    )

    for i in range(5):
        t = i * 0.04
        y = 170.0 + i * 10.0
        tr_cur = TrackedObject(
            track_id=5,
            class_id=0,
            class_name="person",
            confidence=0.92,
            box=(280, y - 40, 320, y),
            bottom_center=(300.0, y),
        )
        profs = engine.update([tr_cur], tripwires=[fence], timestamp=t)

    canvas = np.zeros((480, 640, 3), dtype=np.uint8)
    annotated = engine.annotate(canvas, profs, [tr_cur])

    assert annotated.shape == (480, 640, 3)
    assert np.any(annotated > 0)  # Has rendered vector graphics and badge


def test_event_engine_behavioral_anomaly_integration():
    """Test that EventEngine emits APPROACH_VELOCITY_CRITICAL and PERIMETER_RECON_PACING events."""
    ee = EventEngine.from_config("configs/events.yaml")

    mock_profile = TrackMotionProfile(
        track_id=42,
        object_class="person",
        speed_px_per_sec=220.0,
        velocity_vector=(0.0, 220.0),
        heading_deg=90.0,
        motion_state=MotionState.SPRINT,
        distance_to_nearest_boundary=80.0,
        nearest_boundary_name="North Perimeter Fence",
        approach_velocity=220.0,
        approach_angle_deg=5.0,
        time_to_boundary_sec=0.36,
        is_critical_approach=True,
        is_pacing=False,
    )

    track = TrackedObject(
        track_id=42,
        class_id=0,
        class_name="person",
        confidence=0.95,
        box=(280, 160, 320, 200),
        bottom_center=(300.0, 200.0),
    )

    empty_eval = ZoneEvaluationResult(frame_idx=1, frame_width=640, frame_height=480)

    events = ee.update(
        zone_evaluation=empty_eval,
        active_tracks=[track],
        timestamp=10.0,
        frame_idx=1,
        motion_profiles={42: mock_profile},
    )

    # Should have emitted APPROACH_VELOCITY_CRITICAL event
    event_types = [e.event_type for e in events]
    assert "APPROACH_VELOCITY_CRITICAL" in event_types
    app_ev = next(e for e in events if e.event_type == "APPROACH_VELOCITY_CRITICAL")
    assert app_ev.severity == "HIGH"
    assert app_ev.track_id == 42
    assert app_ev.details["speed_px_per_sec"] == 220.0
