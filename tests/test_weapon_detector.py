"""Unit and Integration Tests for Armed Intruder & Weapon Detection Engine (Task 17-B)."""

from __future__ import annotations

import pytest

from src.analytics.threat_engine import ThreatEngine, ThreatLevel
from src.detection.detector import Detection
from src.detection.weapon_detector import (
    ArmedIntruderAssessment,
    ArmedIntruderDetector,
    BallisticHazardLevel,
    WeaponType,
)


def test_classify_weapon_types():
    """Verify classification of handguns, rifles, knives, and blades into ballistic hazard levels."""
    detector = ArmedIntruderDetector()

    w_type, hazard = detector.classify_weapon("handgun")
    assert w_type == WeaponType.HANDGUN
    assert hazard == BallisticHazardLevel.EXTREME

    w_type, hazard = detector.classify_weapon("assault_rifle")
    assert w_type == WeaponType.RIFLE
    assert hazard == BallisticHazardLevel.EXTREME

    w_type, hazard = detector.classify_weapon("combat_knife", class_id=43)
    assert w_type == WeaponType.KNIFE
    assert hazard == BallisticHazardLevel.HIGH

    w_type, hazard = detector.classify_weapon("razor_blade")
    assert w_type == WeaponType.BLADE
    assert hazard == BallisticHazardLevel.HIGH


def test_spatial_weapon_person_association():
    """Verify that a detected weapon is spatially associated with the closest person track."""
    detector = ArmedIntruderDetector(proximity_threshold_pixels=200.0)

    # Person 1 at (100, 100) -> (150, 300)
    person1 = Detection(
        box=(100.0, 100.0, 150.0, 300.0),
        confidence=0.92,
        class_id=0,
        class_name="person",
        bottom_center=(125.0, 300.0),
        category="PERSON",
    )
    person1.track_id = 101

    # Person 2 far away at (800, 800) -> (850, 950)
    person2 = Detection(
        box=(800.0, 800.0, 850.0, 950.0),
        confidence=0.88,
        class_id=0,
        class_name="person",
        bottom_center=(825.0, 950.0),
        category="PERSON",
    )
    person2.track_id = 202

    # Handgun detected right next to Person 1 at (130, 150) -> (160, 180)
    gun_det = Detection(
        box=(130.0, 150.0, 160.0, 180.0),
        confidence=0.89,
        class_id=10,
        class_name="handgun",
        bottom_center=(145.0, 180.0),
        category="WEAPON",
    )

    assessments = detector.analyze_detections([person1, person2, gun_det])

    assert len(assessments) == 1
    ass = assessments[0]
    assert ass.is_armed is True
    assert ass.weapon_type == WeaponType.HANDGUN.value
    assert ass.ballistic_hazard == BallisticHazardLevel.EXTREME.value
    assert ass.associated_person_track_id == 101
    assert "ARMED INTRUDER" in ass.summary


def test_threat_engine_armed_override():
    """Verify ThreatEngine forces P0 CRITICAL threat score of 100.0 for armed intruders."""
    engine = ThreatEngine()

    # Unarmed person in transit zone
    unarmed_ass = engine.evaluate(
        event_type="zone_entry",
        zone_tier="TRANSIT_CORRIDOR",
        dwell_seconds=2.0,
        object_class="person",
    )
    assert unarmed_ass.level != ThreatLevel.P0
    assert unarmed_ass.score < 50.0

    # Armed person (with handgun)
    armed_ass = engine.evaluate(
        event_type="zone_entry",
        zone_tier="TRANSIT_CORRIDOR",
        dwell_seconds=2.0,
        object_class="person",
        is_armed=True,
        weapon_type="HANDGUN",
    )
    assert armed_ass.level == ThreatLevel.P0
    assert armed_ass.score == 100.0
    assert "ARMED INTRUDER" in armed_ass.explanation

    # Knife detection via object_class
    knife_ass = engine.evaluate(
        event_type="zone_entry",
        zone_tier="TRANSIT_CORRIDOR",
        object_class="knife",
    )
    assert knife_ass.level == ThreatLevel.P0
    assert knife_ass.score == 100.0
