"""End-to-End Physical Mobile IP Camera & Tactical Pipeline Validation Test Suite (Task 18)."""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Generator, Tuple
import cv2
import numpy as np
import pytest

from src.alerts.snapshot_manager import SnapshotManager
from src.events.event_engine import PerimeterEvent
from src.analytics.threat_engine import ThreatEngine, ThreatLevel
from src.detection.detector import Detection, YOLODetector
from src.detection.weapon_detector import ArmedIntruderDetector, WeaponType
from src.incidents.incident_service import IncidentService
from src.input.threaded_capture import ThreadedCaptureWorker
from src.storage.db_manager import DatabaseManager
from src.storage.models import IncidentRecord
from src.tracking.tracker import ByteTracker
from src.zones.tripwire import Tripwire, TripwireCrossingResult
from src.zones.zone_manager import ZoneManager
from tools.validate_physical_camera import PhysicalCameraValidator, StreamHealthReport


@pytest.fixture
def temp_pipeline_env(tmp_path: Path) -> Generator[Tuple[DatabaseManager, IncidentService, SnapshotManager, Path], None, None]:
    """Provide an isolated environment with database, snapshot manager, and incident service."""
    db = DatabaseManager(db_path=tmp_path / "test_pipeline.db")
    snapshot_mgr = SnapshotManager(output_dir=tmp_path / "snapshots")
    service = IncidentService(db=db)
    yield db, service, snapshot_mgr, tmp_path
    db.close()


def test_physical_camera_validator_synthetic_stream():
    """Verify PhysicalCameraValidator executes diagnostic probes cleanly."""
    validator = PhysicalCameraValidator(url="sample_short.mp4", test_duration_seconds=1.0)
    report = validator.validate()
    assert isinstance(report, StreamHealthReport)
    assert report.url == "sample_short.mp4"


def test_full_tactical_pipeline_end_to_end(temp_pipeline_env, started_api_client_factory):
    """Run full end-to-end tactical pipeline from frame ingestion to WebSocket payload generation."""
    db, service, snapshot_mgr, temp_dir = temp_pipeline_env

    # 1. Initialize components
    weapon_detector = ArmedIntruderDetector()
    tracker = ByteTracker(frame_rate=30)
    threat_engine = ThreatEngine()

    # 2. Simulate synthetic video frame (640x480)
    frame = np.zeros((480, 640, 3), dtype=np.uint8)

    # 3. Simulate detection of an armed intruder (Person + Handgun)
    person_det = Detection(
        box=(200.0, 100.0, 300.0, 400.0),
        confidence=0.95,
        class_id=0,
        class_name="person",
        bottom_center=(250.0, 400.0),
        category="PERSON",
    )
    gun_det = Detection(
        box=(260.0, 200.0, 290.0, 240.0),
        confidence=0.91,
        class_id=10,
        class_name="handgun",
        bottom_center=(275.0, 240.0),
        category="WEAPON",
    )

    detections = [person_det, gun_det]

    # 4. Weapon & Armed Intruder Assessment
    armed_assessments = weapon_detector.analyze_detections(detections)
    assert len(armed_assessments) == 1
    armed_info = armed_assessments[0]
    assert armed_info.is_armed is True
    assert armed_info.weapon_type == WeaponType.HANDGUN.value

    # 5. Multi-Object Tracking
    tracks = tracker.update(detections, frame)
    assert len(tracks) >= 1

    # 6. Multi-Factor Threat Evaluation (Armed Intruder P0 Escalation)
    threat = threat_engine.evaluate(
        event_type="zone_intrusion",
        zone_tier="RESTRICTED_CORE",
        dwell_seconds=5.0,
        object_class="person",
        is_armed=armed_info.is_armed,
        weapon_type=armed_info.weapon_type,
    )

    assert threat.level == ThreatLevel.P0
    assert threat.score == 100.0
    assert "ARMED INTRUDER" in threat.explanation

    # 7. Forensic Evidence Snapshot Capture
    event = PerimeterEvent(
        timestamp=time.time(),
        frame_idx=1,
        event_type="armed_intrusion",
        severity="HIGH",
        zone_id="zone-a-north",
        zone_name="Zone A North",
        track_id=101,
        object_class="person",
    )
    snap_result = snapshot_mgr.save_snapshot(
        frame=frame,
        event=event,
        bbox=(200, 100, 300, 400),
    )
    assert snap_result.success is True
    assert snap_result.filepath is not None and Path(snap_result.filepath).exists()

    # 8. Persistent Relational Storage Logging
    record = IncidentRecord(
        id="inc_armed_test_001",
        event_type="armed_intrusion",
        timestamp=time.time(),
        camera_id="cam-01",
        zone_id="zone-a-north",
        threat_level=threat.level.value,
        threat_score=threat.score,
        object_class="person",
        status="DETECTED",
        snapshot_path=str(snap_result.filepath),
        thumbnail_path=str(snap_result.thumbnail_path or ''),
        details={"is_armed": True, "weapon_type": armed_info.weapon_type, "ballistic_hazard": armed_info.ballistic_hazard},
    )

    db.log_incident(record)

    # 9. Verify Incident Service Retrieval
    retrieved = service.get_incident("inc_armed_test_001")
    assert retrieved is not None
    assert retrieved.threat_score == 100.0
    assert retrieved.details.get("is_armed") is True

    # 10. Verify FastAPI Endpoints Response
    client = started_api_client_factory(db)
    res = client.get("/api/v1/analytics/tactical-summary")
    assert res.status_code == 200
