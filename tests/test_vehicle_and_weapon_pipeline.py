"""Automated Verification Tests for Multi-Target Awareness: Vehicles, Number Plates, Vehicle Color, and Weapons."""

import numpy as np
import pytest

from src.alerts.alert_engine import AlertEngine
from src.analytics.threat_engine import ThreatEngine, ThreatLevel
from src.cameras.pipeline_coordinator import PipelineCoordinator
from src.detection.detector import Detection, YOLODetector
from src.detection.plate_reader import LivePlateReader
from src.events.event_engine import PerimeterEvent


def test_vehicle_color_estimator():
    """Verify HSV-based vehicle paint color extraction on synthetic vehicle crops."""
    # Create synthetic red car frame
    frame_red = np.zeros((200, 300, 3), dtype=np.uint8)
    frame_red[:, :] = (20, 20, 200)  # BGR Red
    color = PipelineCoordinator._estimate_vehicle_color(frame_red, (20, 20, 280, 180))
    assert color == "red"

    # Create synthetic white car frame
    frame_white = np.ones((200, 300, 3), dtype=np.uint8) * 240
    color_w = PipelineCoordinator._estimate_vehicle_color(frame_white, (20, 20, 280, 180))
    assert color_w == "white"

    # Create synthetic black car frame
    frame_black = np.ones((200, 300, 3), dtype=np.uint8) * 25
    color_b = PipelineCoordinator._estimate_vehicle_color(frame_black, (20, 20, 280, 180))
    assert color_b == "black"


def test_plate_matcher_to_vehicle():
    """Verify license plate bounding box matching to vehicle bounding box."""
    plate_results = [
        {"plate_number": "LEA-1234", "confidence": 0.94, "box": [120, 150, 220, 180]},
        {"plate_number": "ABC-9999", "confidence": 0.88, "box": [450, 350, 520, 380]},
    ]
    # Vehicle 1 box surrounding plate 1
    v1_box = (100, 80, 280, 220)
    matched = PipelineCoordinator._find_plate_for_vehicle(plate_results, v1_box)
    assert matched is not None
    assert matched["plate_number"] == "LEA-1234"

    # Vehicle 2 box far away
    v2_box = (600, 10, 800, 200)
    matched_none = PipelineCoordinator._find_plate_for_vehicle(plate_results, v2_box)
    assert matched_none is None


def test_weapon_detection_threat_override():
    """Verify weapon detection produces P0 lethal threat override."""
    threat_engine = ThreatEngine()
    assessment = threat_engine.evaluate(
        event_type="OBJECT_ENTERED_ZONE",
        zone_tier="RESTRICTED_CORE",
        object_class="gun",
        is_authorized=False,
    )
    assert assessment.level == ThreatLevel.P0
    assert assessment.score >= 95.0
    assert "ARMED_INTRUDER" in assessment.primary_threat_driver or "Weapon" in assessment.primary_threat_driver


def test_vehicle_intrusion_threat_override():
    """Verify vehicle intrusion in restricted core produces critical threat rating."""
    threat_engine = ThreatEngine()
    assessment = threat_engine.evaluate(
        event_type="OBJECT_ENTERED_ZONE",
        zone_tier="RESTRICTED_CORE",
        object_class="truck",
        is_authorized=False,
    )
    assert assessment.level in (ThreatLevel.P0, ThreatLevel.P1)
    assert "Unauthorized Vehicle" in assessment.primary_threat_driver


def test_detector_loads_weapon_model():
    """Verify YOLODetector loads firearm model and runs inference without errors."""
    det = YOLODetector.from_config()
    assert det.weapon_model is not None
    dummy = np.zeros((640, 640, 3), dtype=np.uint8)
    detections = det.detect(dummy)
    assert isinstance(detections, list)
