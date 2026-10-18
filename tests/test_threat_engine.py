"""Comprehensive unit and integration tests for the dynamic threat prioritization matrix."""

import time
import numpy as np
import pytest

from src.alerts.alert_engine import AlertDecision, AlertEngine
from src.analytics.motion_analytics import MotionState, TrackMotionProfile
from src.analytics.threat_engine import ThreatAssessment, ThreatEngine, ThreatLevel
from src.events.event_engine import PerimeterEvent
from src.zones.zone import ZoneTier


# =============================================================================
# 1. THREAT PRIORITY TIER TESTS (P0 to P4)
# =============================================================================


def test_threat_level_p4_routine_authorized_transit():
    """Test that routine authorized pedestrian movement in transit corridor results in P4 (INFO)."""
    engine = ThreatEngine()

    motion = TrackMotionProfile(
        track_id=1,
        object_class="person",
        speed_px_per_sec=40.0,
        velocity_vector=(40.0, 0.0),
        heading_deg=0.0,
        motion_state=MotionState.NORMAL_WALK,
        distance_to_nearest_boundary=300.0,
        nearest_boundary_name="None",
        approach_velocity=0.0,
        approach_angle_deg=90.0,
    )

    assessment = engine.evaluate(
        event_type="OBJECT_ENTERED_ZONE",
        zone_tier=ZoneTier.TRANSIT_CORRIDOR,
        dwell_seconds=2.0,
        max_dwell_seconds=15.0,
        motion_profile=motion,
        object_class="person",
        is_authorized=True,
    )

    assert assessment.level == ThreatLevel.P4
    assert assessment.score < 30.0
    assert "P4" in assessment.explanation


def test_threat_level_p3_warning_off_hours_transit():
    """Test that off-hours presence in transit corridor elevates to P3 (WARNING)."""
    engine = ThreatEngine()

    assessment = engine.evaluate(
        event_type="OBJECT_ENTERED_ZONE",
        zone_tier=ZoneTier.TRANSIT_CORRIDOR,
        dwell_seconds=5.0,
        max_dwell_seconds=15.0,
        object_class="person",
        is_authorized=True,
        is_off_hours=True,  # Lockdown modifier
    )

    assert assessment.level in (ThreatLevel.P3, ThreatLevel.P2)
    assert assessment.score >= 30.0


def test_threat_level_p2_elevated_fence_pacing_reconnaissance():
    """Test that perimeter fence pacing/reconnaissance elevates threat to P2 (ELEVATED)."""
    engine = ThreatEngine()

    motion_pacing = TrackMotionProfile(
        track_id=5,
        object_class="person",
        speed_px_per_sec=50.0,
        velocity_vector=(50.0, 0.0),
        heading_deg=0.0,
        motion_state=MotionState.NORMAL_WALK,
        distance_to_nearest_boundary=40.0,
        nearest_boundary_name="North Perimeter Fence",
        approach_velocity=5.0,
        approach_angle_deg=80.0,
        pacing_reversals=4,
        pacing_score=1.0,
        is_pacing=True,
    )

    assessment = engine.evaluate(
        event_type="PERIMETER_RECON_PACING",
        zone_tier=ZoneTier.EARLY_WARNING,
        dwell_seconds=12.0,
        max_dwell_seconds=30.0,
        motion_profile=motion_pacing,
        object_class="person",
    )

    assert assessment.level in (ThreatLevel.P2, ThreatLevel.P1)
    assert assessment.score >= 50.0
    assert "Reconnaissance Pacing" in assessment.primary_threat_driver


def test_threat_level_p1_high_critical_approach_velocity():
    """Test that sprinting toward perimeter boundary triggers P1 (HIGH)."""
    engine = ThreatEngine()

    motion_sprint = TrackMotionProfile(
        track_id=12,
        object_class="person",
        speed_px_per_sec=250.0,
        velocity_vector=(0.0, 250.0),
        heading_deg=90.0,
        motion_state=MotionState.SPRINT,
        distance_to_nearest_boundary=90.0,
        nearest_boundary_name="South Boundary Wall",
        approach_velocity=250.0,
        approach_angle_deg=5.0,
        time_to_boundary_sec=0.36,
        is_critical_approach=True,
    )

    assessment = engine.evaluate(
        event_type="APPROACH_VELOCITY_CRITICAL",
        zone_tier=ZoneTier.EARLY_WARNING,
        dwell_seconds=2.0,
        max_dwell_seconds=30.0,
        motion_profile=motion_sprint,
        object_class="person",
    )

    assert assessment.level in (ThreatLevel.P1, ThreatLevel.P0)
    assert assessment.score >= 70.0
    assert "Critical Sprinting Approach" in assessment.primary_threat_driver


def test_threat_level_p0_critical_tripwire_breach():
    """Test that physical tripwire line crossing triggers P0 (CRITICAL)."""
    engine = ThreatEngine()

    assessment = engine.evaluate(
        event_type="TRIPWIRE_BREACHED",
        zone_tier=ZoneTier.STERILE_BUFFER,
        dwell_seconds=1.0,
        max_dwell_seconds=0.0,
        is_tripwire_breach=True,
        object_class="person",
    )

    assert assessment.level == ThreatLevel.P0
    assert assessment.score >= 85.0
    assert "Tripwire Line-Crossing Breach" in assessment.primary_threat_driver
    assert "DISPATCH RAPID INTERVENTION" in assessment.tactical_recommendation


def test_threat_level_p0_critical_restricted_core_intrusion():
    """Test that entering high-security restricted interior core triggers P0 (CRITICAL)."""
    engine = ThreatEngine()

    assessment = engine.evaluate(
        event_type="OBJECT_ENTERED_ZONE",
        zone_tier=ZoneTier.RESTRICTED_CORE,
        dwell_seconds=3.0,
        max_dwell_seconds=5.0,
        object_class="person",
        is_authorized=False,
    )

    assert assessment.level == ThreatLevel.P0
    assert assessment.score >= 85.0
    assert "Restricted Core" in assessment.primary_threat_driver or "Interior Core" in assessment.primary_threat_driver


# =============================================================================
# 2. EXPLAINABILITY & COMPONENT FACTOR TESTS
# =============================================================================


def test_explainable_component_breakdown():
    """Test that component scores, explanation, and tactical recommendation are properly populated."""
    engine = ThreatEngine(weight_zone=30.0, weight_dwell=25.0, weight_motion=25.0, weight_class=20.0)

    assessment = engine.evaluate(
        event_type="OBJECT_PRESENT_TOO_LONG",
        zone_tier=ZoneTier.STERILE_BUFFER,
        dwell_seconds=20.0,
        max_dwell_seconds=10.0,
        object_class="truck",
        is_authorized=False,
    )

    # Check components exist
    comps = assessment.component_scores
    assert "zone_contribution" in comps
    assert "dwell_contribution" in comps
    assert "motion_contribution" in comps
    assert "class_contribution" in comps

    # Unauthorized vehicle in sterile buffer must produce high contributions
    assert comps["zone_contribution"] >= 20.0
    assert comps["dwell_contribution"] >= 20.0
    assert comps["class_contribution"] >= 15.0

    # Explanation and recommendation must be clear and non-empty
    assert len(assessment.explanation) > 30
    assert len(assessment.tactical_recommendation) > 20
    assert assessment.primary_threat_driver != ""


# =============================================================================
# 3. PERFORMANCE & SUB-MILLISECOND LATENCY BENCHMARK
# =============================================================================


def test_threat_engine_sub_millisecond_latency():
    """Benchmark threat evaluation speed to guarantee < 0.1ms per decision."""
    engine = ThreatEngine()

    # Warmup
    for _ in range(50):
        engine.evaluate(zone_tier="TRANSIT_CORRIDOR", dwell_seconds=5.0)

    start = time.perf_counter()
    iterations = 2000
    for _ in range(iterations):
        engine.evaluate(
            event_type="OBJECT_PRESENT_TOO_LONG",
            zone_tier=ZoneTier.STERILE_BUFFER,
            dwell_seconds=18.0,
            max_dwell_seconds=10.0,
            object_class="person",
            is_authorized=False,
        )
    elapsed = time.perf_counter() - start

    avg_ms = (elapsed / iterations) * 1000.0
    assert avg_ms < 0.10, f"Threat evaluation took {avg_ms:.4f}ms, expected < 0.10ms"


# =============================================================================
# 4. ALERT ENGINE INTEGRATION TESTS
# =============================================================================


def test_alert_engine_threat_prioritization_integration():
    """Test that AlertEngine enriches decisions with P0-P4 levels and renders badges."""
    alert_engine = AlertEngine.from_config("configs/events.yaml")

    # Critical breach event
    event_crit = PerimeterEvent(
        timestamp=100.0,
        frame_idx=10,
        event_type="TRIPWIRE_BREACHED",
        severity="HIGH",
        zone_id="fence_north",
        zone_name="North Perimeter Fence",
        track_id=8,
        object_class="person",
        details={"tier": "STERILE_BUFFER"},
    )

    decision = alert_engine.process_event(event_crit)

    assert isinstance(decision, AlertDecision)
    assert decision.threat_level == "P0"
    assert decision.threat_score >= 85.0
    assert decision.primary_threat_driver != ""
    assert decision.event.details["threat_level"] == "P0"

    # Test visual card rendering
    canvas = np.zeros((480, 640, 3), dtype=np.uint8)
    rendered = alert_engine.render_alerts(canvas, [decision])

    assert rendered.shape == (480, 640, 3)
    assert np.any(rendered > 0)
