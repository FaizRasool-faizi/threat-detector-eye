"""Unit and integration tests for Perimeter Awareness Relational Storage Engine."""

from pathlib import Path
import sqlite3
import pytest

from src.alerts.alert_engine import AlertDecision
from src.events.event_engine import PerimeterEvent
from src.logging.event_logger import EventLogger
from src.storage.db_manager import DatabaseManager
from src.storage.models import (
    CameraHealthLog,
    CameraRecord,
    IncidentAuditLog,
    IncidentRecord,
    TripwireRecord,
    ZoneRecord,
)


@pytest.fixture
def temp_db(tmp_path: Path) -> DatabaseManager:
    """Provide an isolated, temporary DatabaseManager instance for testing."""
    db_file = tmp_path / "test_perimeter.db"
    return DatabaseManager(db_path=db_file)


class TestDatabaseManagerInitialization:
    """Verify database initialization, pragmas, and schema integrity."""

    def test_schema_creation_and_tables(self, temp_db: DatabaseManager):
        """Verify all required tables exist in the initialized database."""
        with temp_db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
            tables = {row[0] for row in cursor.fetchall()}

        expected_tables = {
            "cameras",
            "zones",
            "tripwires",
            "incidents",
            "incident_audit_logs",
            "camera_health_logs",
        }
        assert expected_tables.issubset(tables)

    def test_wal_mode_and_foreign_keys_enabled(self, temp_db: DatabaseManager):
        """Verify foreign keys and WAL mode are active on connections."""
        with temp_db.get_connection() as conn:
            fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
            journal = conn.execute("PRAGMA journal_mode;").fetchone()[0]

        assert fk == 1
        assert journal.upper() == "WAL"

    def test_transaction_rollback_on_error(self, temp_db: DatabaseManager):
        """Verify transactions are safely rolled back if an error occurs."""
        with pytest.raises(ValueError):
            with temp_db.get_connection() as conn:
                conn.execute(
                    "INSERT INTO cameras (id, name, stream_url) VALUES ('CAM-ROLLBACK', 'Rollback Cam', 'rtsp://test');"
                )
                raise ValueError("Simulated transaction failure")

        # Confirm camera was not inserted
        camera = temp_db.get_camera("CAM-ROLLBACK")
        assert camera is None


class TestCameraStorageCRUD:
    """Verify camera registration and query lifecycle."""

    def test_register_and_get_camera(self, temp_db: DatabaseManager):
        cam = CameraRecord(
            id="CAM-01",
            name="North Gate Inbound",
            location="Perimeter Fence Post 12",
            stream_url="rtsp://192.168.1.100:8554/live",
            sub_stream_url="rtsp://192.168.1.100:8554/sub",
            source_type="rtsp",
            status="ONLINE",
            fps_target=30.0,
            is_enabled=True,
            configuration={"codec": "h264", "bitrate_kbps": 2048},
        )
        cam_id = temp_db.register_camera(cam)
        assert cam_id == "CAM-01"

        fetched = temp_db.get_camera("CAM-01")
        assert fetched is not None
        assert fetched.name == "North Gate Inbound"
        assert fetched.location == "Perimeter Fence Post 12"
        assert fetched.fps_target == 30.0
        assert fetched.configuration.get("codec") == "h264"
        assert fetched.is_enabled is True

    def test_list_cameras_and_filter(self, temp_db: DatabaseManager):
        temp_db.register_camera(CameraRecord(id="CAM-A", name="Cam A", stream_url="rtsp://a", is_enabled=True))
        temp_db.register_camera(CameraRecord(id="CAM-B", name="Cam B", stream_url="rtsp://b", is_enabled=False))

        all_cams = temp_db.list_cameras(enabled_only=False)
        assert len(all_cams) == 2

        enabled_cams = temp_db.list_cameras(enabled_only=True)
        assert len(enabled_cams) == 1
        assert enabled_cams[0].id == "CAM-A"

    def test_update_camera_status(self, temp_db: DatabaseManager):
        temp_db.register_camera(CameraRecord(id="CAM-STATUS", name="Status Cam", stream_url="rtsp://test"))
        updated = temp_db.update_camera_status("CAM-STATUS", "DEGRADED")
        assert updated is True

        cam = temp_db.get_camera("CAM-STATUS")
        assert cam.status == "DEGRADED"

    def test_delete_camera(self, temp_db: DatabaseManager):
        temp_db.register_camera(CameraRecord(id="CAM-DEL", name="Delete Cam", stream_url="rtsp://del"))
        assert temp_db.delete_camera("CAM-DEL") is True
        assert temp_db.get_camera("CAM-DEL") is None


class TestZoneStorageCRUD:
    """Verify zone persistence and relationship with cameras."""

    def test_register_and_get_zone(self, temp_db: DatabaseManager):
        temp_db.register_camera(CameraRecord(id="CAM-ZONE", name="Zone Parent", stream_url="rtsp://test"))

        zone = ZoneRecord(
            id="zone_north_restricted",
            camera_id="CAM-ZONE",
            name="North Sterile Buffer",
            description="Sterile boundary zone along north fence",
            coordinate_mode="normalized",
            zone_type="restricted",
            security_level="CRITICAL",
            max_dwell_seconds=5.0,
            max_occupancy=0,
            polygon=[[0.1, 0.1], [0.9, 0.1], [0.9, 0.5], [0.1, 0.5]],
            color=[0, 0, 255],
            active=True,
        )
        z_id = temp_db.register_zone(zone)
        assert z_id == "zone_north_restricted"

        fetched = temp_db.get_zone("zone_north_restricted")
        assert fetched is not None
        assert fetched.name == "North Sterile Buffer"
        assert fetched.security_level == "CRITICAL"
        assert fetched.max_dwell_seconds == 5.0
        assert len(fetched.polygon) == 4
        assert fetched.color == [0, 0, 255]

    def test_list_zones_by_camera(self, temp_db: DatabaseManager):
        temp_db.register_camera(CameraRecord(id="CAM-1", name="C1", stream_url="rtsp://1"))
        temp_db.register_camera(CameraRecord(id="CAM-2", name="C2", stream_url="rtsp://2"))

        temp_db.register_zone(ZoneRecord(id="Z1", camera_id="CAM-1", name="Zone 1", polygon=[[0, 0], [1, 1]]))
        temp_db.register_zone(ZoneRecord(id="Z2", camera_id="CAM-2", name="Zone 2", polygon=[[0, 0], [1, 1]]))

        c1_zones = temp_db.list_zones(camera_id="CAM-1")
        assert len(c1_zones) == 1
        assert c1_zones[0].id == "Z1"

    def test_delete_zone(self, temp_db: DatabaseManager):
        temp_db.register_zone(ZoneRecord(id="Z-DEL", name="Delete Zone", polygon=[[0, 0], [1, 1]]))
        assert temp_db.delete_zone("Z-DEL") is True
        assert temp_db.get_zone("Z-DEL") is None


class TestTripwireStorageCRUD:
    """Verify virtual tripwire persistence and properties."""

    def test_register_and_get_tripwire(self, temp_db: DatabaseManager):
        temp_db.register_camera(CameraRecord(id="CAM-TW", name="Tripwire Cam", stream_url="rtsp://test"))

        tripwire = TripwireRecord(
            id="tripwire_east_wall",
            camera_id="CAM-TW",
            name="East Fence Virtual Tripwire",
            description="Crossing vector along east perimeter line",
            coordinate_mode="normalized",
            line_coordinates=[[0.15, 0.45], [0.85, 0.45]],
            directional_vector="INBOUND",
            severity="HIGH",
            active=True,
        )
        tw_id = temp_db.register_tripwire(tripwire)
        assert tw_id == "tripwire_east_wall"

        fetched = temp_db.get_tripwire("tripwire_east_wall")
        assert fetched is not None
        assert fetched.name == "East Fence Virtual Tripwire"
        assert fetched.directional_vector == "INBOUND"
        assert fetched.line_coordinates == [[0.15, 0.45], [0.85, 0.45]]

    def test_delete_tripwire(self, temp_db: DatabaseManager):
        temp_db.register_tripwire(
            TripwireRecord(id="TW-DEL", name="Delete Tripwire", line_coordinates=[[0, 0], [1, 1]])
        )
        assert temp_db.delete_tripwire("TW-DEL") is True
        assert temp_db.get_tripwire("TW-DEL") is None


class TestIncidentStorageAndLifecycle:
    """Verify incident logging, querying, and audit lifecycle transitions."""

    def test_log_and_get_incident(self, temp_db: DatabaseManager):
        temp_db.register_camera(CameraRecord(id="CAM-INC", name="Inc Cam", stream_url="rtsp://test"))
        temp_db.register_zone(ZoneRecord(id="ZONE-INC", name="Inc Zone", polygon=[[0, 0], [1, 1]]))

        incident = IncidentRecord(
            id="INC-2026-001",
            event_type="OBJECT_PRESENT_TOO_LONG",
            timestamp=124.5,
            camera_id="CAM-INC",
            zone_id="ZONE-INC",
            threat_level="P1",
            threat_score=82.5,
            object_class="person",
            track_id=42,
            confidence=0.94,
            status="DETECTED",
            snapshot_path="outputs/snapshots/inc_001.jpg",
            thumbnail_path="outputs/snapshots/crops/inc_001_thumb.jpg",
            video_clip_path="outputs/evidence_clips/inc_001.mp4",
            details={"dwell_seconds": 18.2, "max_allowed": 5.0},
        )
        inc_id = temp_db.log_incident(incident)
        assert inc_id == "INC-2026-001"

        fetched = temp_db.get_incident("INC-2026-001")
        assert fetched is not None
        assert fetched.event_type == "OBJECT_PRESENT_TOO_LONG"
        assert fetched.threat_level == "P1"
        assert fetched.threat_score == 82.5
        assert fetched.track_id == 42
        assert fetched.details.get("dwell_seconds") == 18.2

    def test_list_and_count_incidents(self, temp_db: DatabaseManager):
        for i in range(5):
            temp_db.log_incident(
                IncidentRecord(
                    id=f"INC-{i}",
                    event_type="OBJECT_ENTERED_ZONE",
                    timestamp=float(i),
                    threat_level="P0" if i == 0 else "P2",
                    status="DETECTED",
                )
            )

        assert temp_db.count_incidents() == 5
        assert temp_db.count_incidents(threat_level="P0") == 1
        assert temp_db.count_incidents(threat_level="P2") == 4

        p0_list = temp_db.list_incidents(threat_level="P0")
        assert len(p0_list) == 1
        assert p0_list[0].id == "INC-0"

    def test_incident_status_update_and_audit_trail(self, temp_db: DatabaseManager):
        """Verify lifecycle transition records a historical audit log."""
        temp_db.log_incident(
            IncidentRecord(
                id="INC-LIFECYCLE",
                event_type="TRIPWIRE_BREACH",
                timestamp=55.0,
                status="DETECTED",
            )
        )

        # Step 1: Verify incident
        ok = temp_db.update_incident_status(
            incident_id="INC-LIFECYCLE",
            new_status="VERIFIED",
            operator_id="operator_sarah",
            notes="Confirmed human intruder crossing north perimeter fence",
        )
        assert ok is True

        # Step 2: Dispatch guard
        temp_db.update_incident_status(
            incident_id="INC-LIFECYCLE",
            new_status="GUARD_DISPATCHED",
            operator_id="operator_sarah",
            notes="Patrol Unit 3 dispatched to sector 4",
        )

        # Step 3: Resolve
        temp_db.update_incident_status(
            incident_id="INC-LIFECYCLE",
            new_status="RESOLVED",
            operator_id="patrol_guard_3",
            notes="Perimeter secured. Subject escorted off premises.",
        )

        # Check final status
        inc = temp_db.get_incident("INC-LIFECYCLE")
        assert inc.status == "RESOLVED"

        # Check audit trail history
        audits = temp_db.list_incident_audits("INC-LIFECYCLE")
        assert len(audits) == 3
        assert audits[0].previous_status == "DETECTED"
        assert audits[0].new_status == "VERIFIED"
        assert audits[0].operator_id == "operator_sarah"
        assert audits[1].new_status == "GUARD_DISPATCHED"
        assert audits[2].new_status == "RESOLVED"


class TestCameraHealthLogging:
    """Verify camera stream telemetry and health records."""

    def test_log_and_get_camera_health(self, temp_db: DatabaseManager):
        temp_db.register_camera(CameraRecord(id="CAM-HEALTH", name="Health Cam", stream_url="rtsp://test"))

        temp_db.log_camera_health(
            CameraHealthLog(
                camera_id="CAM-HEALTH",
                status="ONLINE",
                fps=28.5,
                latency_ms=145.0,
                dropped_frames=2,
            )
        )
        temp_db.log_camera_health(
            CameraHealthLog(
                camera_id="CAM-HEALTH",
                status="DEGRADED",
                fps=14.0,
                latency_ms=320.0,
                dropped_frames=15,
                error_message="High network packet jitter detected",
            )
        )

        latest = temp_db.get_latest_camera_health("CAM-HEALTH")
        assert latest is not None
        assert latest.status == "DEGRADED"
        assert latest.fps == 14.0
        assert latest.error_message == "High network packet jitter detected"


class TestEventLoggerStorageIntegration:
    """Verify EventLogger concurrently logs to SQLite database and CSV/JSON."""

    def test_event_logger_writes_to_sqlite(self, tmp_path: Path):
        db_file = tmp_path / "event_log_test.db"
        csv_file = tmp_path / "events.csv"
        json_file = tmp_path / "events.json"

        db = DatabaseManager(db_path=db_file)
        logger = EventLogger(
            csv_path=csv_file,
            json_path=json_file,
            enabled=True,
            log_to_db=True,
            db_manager=db,
            flush_interval=1,
        )

        event = PerimeterEvent(
            timestamp=10.5,
            frame_idx=315,
            event_type="OBJECT_PRESENT_TOO_LONG",
            severity="HIGH",
            zone_id="zone_restricted_building",
            zone_name="Restricted Facility Boundary",
            track_id=7,
            object_class="person",
            confidence=0.88,
            details={"dwell_duration_seconds": 12.4, "camera_id": "CAM-TEST-01"},
        )
        decision = AlertDecision(
            event=event,
            alert_triggered=True,
            severity="HIGH",
            severity_color=(0, 0, 255),
            snapshot_requested=True,
            snapshot_path="outputs/snapshots/alert_315.jpg",
            message="Subject 7 exceeded dwell limit in Restricted Zone",
        )

        logger.log_event(event, decision)
        logger.close()

        # 1. Verify CSV wrote record
        assert csv_file.exists()
        assert "OBJECT_PRESENT_TOO_LONG" in csv_file.read_text(encoding="utf-8")

        # 2. Verify JSON wrote record
        assert json_file.exists()
        assert "zone_restricted_building" in json_file.read_text(encoding="utf-8")

        # 3. Verify SQLite wrote incident record
        incidents = db.list_incidents()
        assert len(incidents) == 1
        assert incidents[0].event_type == "OBJECT_PRESENT_TOO_LONG"
        assert incidents[0].threat_level in ("P0", "P1")
        assert incidents[0].track_id == 7
        assert incidents[0].snapshot_path == "outputs/snapshots/alert_315.jpg"
