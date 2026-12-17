"""Thread-Safe SQLite Database Manager for Perimeter Awareness.

Supports WAL mode, foreign key enforcement, connection pooling context,
and typed accessors for all perimeter defense entities.
"""

from __future__ import annotations

from contextlib import contextmanager
import json
import logging
from pathlib import Path
import sqlite3
import threading
import time
from src.dispatch import simulated_dispatch
from typing import Any, Dict, Generator, List, Optional, Tuple, Union

from src.storage.migrations import migrate
from src.storage.models import (
    CameraHealthLog,
    CameraRecord,
    IncidentAuditLog,
    IncidentRecord,
    TripwireRecord,
    ZoneRecord,
    utc_now_iso,
)
from src.utils.config_loader import get_project_root, load_settings

logger = logging.getLogger("Perimeter-Storage")
_SQLITE_BUSY_TIMEOUT_SECONDS = 5


def _enable_wal(connection: sqlite3.Connection) -> None:
    # A journal-mode change can return SQLITE_BUSY without using busy_timeout
    # when concurrent processes open a database still in rollback-journal mode.
    deadline = time.monotonic() + _SQLITE_BUSY_TIMEOUT_SECONDS
    while True:
        try:
            connection.execute("PRAGMA journal_mode = WAL").fetchone()
            return
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) or time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


class DatabaseManager:
    """Thread-safe SQLite Database Manager for Perimeter Security Platform."""

    _instance: Optional["DatabaseManager"] = None
    _lock = threading.Lock()

    def __init__(
        self,
        db_path: Optional[Union[str, Path]] = None,
        *,
        initialize: bool = True,
    ) -> None:
        """Initialize a manager; optionally defer creating/opening its database."""
        if db_path is not None:
            self.db_path = Path(db_path)
            if not self.db_path.is_absolute():
                self.db_path = get_project_root() / self.db_path
        else:
            settings = load_settings()
            cfg_db = settings.get("storage", {}).get("db_path", "data/perimeter.db")
            self.db_path = get_project_root() / cfg_db

        self._schema_file = Path(__file__).resolve().parent / "schema.sql"
        self._local = threading.local()
        self._initialized = False
        self._init_lock = threading.RLock()
        if initialize:
            self.init_db()

    @classmethod
    def get_instance(cls, db_path: Optional[Union[str, Path]] = None) -> "DatabaseManager":
        """Singleton accessor for application-wide database manager."""
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls(db_path=db_path)
            return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Reset singleton instance (useful for isolated tests)."""
        with cls._lock:
            cls._instance = None

    @contextmanager
    def get_connection(self) -> Generator[sqlite3.Connection, None, None]:
        """Context manager yielding a thread-safe connection with Row factory and WAL enabled."""
        if not self._initialized:
            self.init_db()
        with self._connect() as conn:
            yield conn

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=10.0,
            check_same_thread=False,
        )
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute(f"PRAGMA busy_timeout = {_SQLITE_BUSY_TIMEOUT_SECONDS * 1000}")
            _enable_wal(conn)
            conn.execute("PRAGMA synchronous = NORMAL;")
            yield conn
            conn.commit()
        except Exception as exc:
            conn.rollback()
            logger.error("Database transaction rolled back due to error: %s", exc, exc_info=True)
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        """Initialize or upgrade the database schema once per manager."""
        with self._init_lock:
            if self._initialized:
                return
            with self._connect() as conn:
                migrate(conn, self._schema_file)
            self._initialized = True
            logger.info("Perimeter Awareness database initialized at %s", self.db_path)

    # Alias for API ergonomics
    initialize_schema = init_db

    # =========================================================================
    # 1. CAMERAS CRUD
    # =========================================================================

    def register_camera(self, camera: CameraRecord) -> str:
        """Insert or update a camera registration."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO cameras (
                    id, name, location, stream_url, sub_stream_url, source_type,
                    status, fps_target, is_enabled, configuration_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    location = excluded.location,
                    stream_url = excluded.stream_url,
                    sub_stream_url = excluded.sub_stream_url,
                    source_type = excluded.source_type,
                    status = excluded.status,
                    fps_target = excluded.fps_target,
                    is_enabled = excluded.is_enabled,
                    configuration_json = excluded.configuration_json,
                    updated_at = (datetime('now', 'utc'))
                """,
                (
                    camera.id,
                    camera.name,
                    camera.location,
                    camera.stream_url,
                    camera.sub_stream_url,
                    camera.source_type,
                    camera.status,
                    camera.fps_target,
                    1 if camera.is_enabled else 0,
                    json.dumps(camera.configuration),
                    camera.created_at,
                    camera.updated_at,
                ),
            )
            return camera.id

    def get_camera(self, camera_id: str) -> Optional[CameraRecord]:
        """Fetch camera record by ID."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM cameras WHERE id = ?", (camera_id,))
            row = cursor.fetchone()
            if row is None:
                return None
            return CameraRecord.from_row(row)

    def list_cameras(self, enabled_only: bool = False) -> List[CameraRecord]:
        """List registered cameras."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if enabled_only:
                cursor.execute("SELECT * FROM cameras WHERE is_enabled = 1 ORDER BY id ASC")
            else:
                cursor.execute("SELECT * FROM cameras ORDER BY id ASC")
            return [CameraRecord.from_row(r) for r in cursor.fetchall()]

    def update_camera_status(self, camera_id: str, status: str) -> bool:
        """Update runtime status for a specific camera."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE cameras
                SET status = ?, updated_at = (datetime('now', 'utc'))
                WHERE id = ?
                """,
                (status, camera_id),
            )
            return cursor.rowcount > 0

    def delete_camera(self, camera_id: str) -> bool:
        """Delete camera record and cascade to child zones/tripwires."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM cameras WHERE id = ?", (camera_id,))
            return cursor.rowcount > 0

    # =========================================================================
    # 2. ZONES CRUD
    # =========================================================================

    def register_zone(self, zone: ZoneRecord) -> str:
        """Insert or update a perimeter zone."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO zones (
                    id, camera_id, name, description, coordinate_mode, zone_type,
                    security_level, max_dwell_seconds, max_occupancy, polygon_json,
                    color_json, active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    camera_id = excluded.camera_id,
                    name = excluded.name,
                    description = excluded.description,
                    coordinate_mode = excluded.coordinate_mode,
                    zone_type = excluded.zone_type,
                    security_level = excluded.security_level,
                    max_dwell_seconds = excluded.max_dwell_seconds,
                    max_occupancy = excluded.max_occupancy,
                    polygon_json = excluded.polygon_json,
                    color_json = excluded.color_json,
                    active = excluded.active,
                    updated_at = (datetime('now', 'utc'))
                """,
                (
                    zone.id,
                    zone.camera_id,
                    zone.name,
                    zone.description,
                    zone.coordinate_mode,
                    zone.zone_type,
                    zone.security_level,
                    zone.max_dwell_seconds,
                    zone.max_occupancy,
                    json.dumps(zone.polygon),
                    json.dumps(zone.color),
                    1 if zone.active else 0,
                    zone.created_at,
                    zone.updated_at,
                ),
            )
            return zone.id

    def get_zone(self, zone_id: str) -> Optional[ZoneRecord]:
        """Fetch zone record by ID."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM zones WHERE id = ?", (zone_id,))
            row = cursor.fetchone()
            if row is None:
                return None
            return ZoneRecord.from_row(row)

    def list_zones(self, camera_id: Optional[str] = None, active_only: bool = False) -> List[ZoneRecord]:
        """List perimeter zones with optional camera filtering."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM zones WHERE 1=1"
            params: List[Any] = []
            if camera_id is not None:
                query += " AND camera_id = ?"
                params.append(camera_id)
            if active_only:
                query += " AND active = 1"
            query += " ORDER BY id ASC"
            cursor.execute(query, tuple(params))
            return [ZoneRecord.from_row(r) for r in cursor.fetchall()]

    def delete_zone(self, zone_id: str) -> bool:
        """Delete zone record."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM zones WHERE id = ?", (zone_id,))
            return cursor.rowcount > 0

    # =========================================================================
    # 3. TRIPWIRES CRUD
    # =========================================================================

    def register_tripwire(self, tripwire: TripwireRecord) -> str:
        """Insert or update a virtual tripwire."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO tripwires (
                    id, camera_id, name, description, coordinate_mode, line_coordinates_json,
                    directional_vector, severity, active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    camera_id = excluded.camera_id,
                    name = excluded.name,
                    description = excluded.description,
                    coordinate_mode = excluded.coordinate_mode,
                    line_coordinates_json = excluded.line_coordinates_json,
                    directional_vector = excluded.directional_vector,
                    severity = excluded.severity,
                    active = excluded.active,
                    updated_at = (datetime('now', 'utc'))
                """,
                (
                    tripwire.id,
                    tripwire.camera_id,
                    tripwire.name,
                    tripwire.description,
                    tripwire.coordinate_mode,
                    json.dumps(tripwire.line_coordinates),
                    tripwire.directional_vector,
                    tripwire.severity,
                    1 if tripwire.active else 0,
                    tripwire.created_at,
                    tripwire.updated_at,
                ),
            )
            return tripwire.id

    def get_tripwire(self, tripwire_id: str) -> Optional[TripwireRecord]:
        """Fetch tripwire by ID."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM tripwires WHERE id = ?", (tripwire_id,))
            row = cursor.fetchone()
            if row is None:
                return None
            return TripwireRecord.from_row(row)

    def list_tripwires(self, camera_id: Optional[str] = None, active_only: bool = False) -> List[TripwireRecord]:
        """List tripwires with optional camera filtering."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM tripwires WHERE 1=1"
            params: List[Any] = []
            if camera_id is not None:
                query += " AND camera_id = ?"
                params.append(camera_id)
            if active_only:
                query += " AND active = 1"
            query += " ORDER BY id ASC"
            cursor.execute(query, tuple(params))
            return [TripwireRecord.from_row(r) for r in cursor.fetchall()]

    def delete_tripwire(self, tripwire_id: str) -> bool:
        """Delete tripwire record."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM tripwires WHERE id = ?", (tripwire_id,))
            return cursor.rowcount > 0

    # =========================================================================
    # 4. INCIDENTS CRUD & LIFECYCLE
    # =========================================================================

    def log_incident(self, incident: IncidentRecord) -> str:
        """Insert or replace a perimeter security incident."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cam_id = incident.camera_id
            z_id = incident.zone_id
            tw_id = incident.tripwire_id

            sql = """
                INSERT INTO incidents (
                    id, camera_id, zone_id, tripwire_id, event_type, threat_level,
                    threat_score, object_class, track_id, confidence, status,
                    snapshot_path, thumbnail_path, video_clip_path, details_json,
                    timestamp, incident_key, first_detected_at, last_detected_at,
                    resolved_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    snapshot_path = excluded.snapshot_path,
                    thumbnail_path = excluded.thumbnail_path,
                    video_clip_path = excluded.video_clip_path,
                    details_json = excluded.details_json,
                    updated_at = (datetime('now', 'utc'))
            """
            params = (
                incident.id,
                cam_id,
                z_id,
                tw_id,
                incident.event_type,
                incident.threat_level,
                incident.threat_score,
                incident.object_class,
                incident.track_id,
                incident.confidence,
                incident.status,
                incident.snapshot_path,
                incident.thumbnail_path,
                incident.video_clip_path,
                json.dumps(incident.details),
                incident.timestamp,
                incident.incident_key,
                incident.first_detected_at if incident.first_detected_at is not None else incident.timestamp,
                incident.last_detected_at if incident.last_detected_at is not None else incident.timestamp,
                incident.resolved_at,
                incident.created_at,
                incident.updated_at,
            )

            try:
                cursor.execute(sql, params)
            except sqlite3.IntegrityError as e:
                if "FOREIGN KEY" in str(e).upper():
                    # Fallback: check which foreign keys don't exist and set to None
                    if cam_id:
                        cursor.execute("SELECT 1 FROM cameras WHERE id = ?", (cam_id,))
                        if not cursor.fetchone():
                            cam_id = None
                    if z_id:
                        cursor.execute("SELECT 1 FROM zones WHERE id = ?", (z_id,))
                        if not cursor.fetchone():
                            z_id = None
                    if tw_id:
                        cursor.execute("SELECT 1 FROM tripwires WHERE id = ?", (tw_id,))
                        if not cursor.fetchone():
                            tw_id = None

                    fallback_params = (
                        incident.id,
                        cam_id,
                        z_id,
                        tw_id,
                        incident.event_type,
                        incident.threat_level,
                        incident.threat_score,
                        incident.object_class,
                        incident.track_id,
                        incident.confidence,
                        incident.status,
                        incident.snapshot_path,
                        incident.thumbnail_path,
                        incident.video_clip_path,
                        json.dumps(incident.details),
                        incident.timestamp,
                        incident.incident_key,
                        incident.first_detected_at if incident.first_detected_at is not None else incident.timestamp,
                        incident.last_detected_at if incident.last_detected_at is not None else incident.timestamp,
                        incident.resolved_at,
                        incident.created_at,
                        incident.updated_at,
                    )
                    cursor.execute(sql, fallback_params)
                else:
                    raise

            return incident.id

    def upsert_incident_event(
        self,
        incident: IncidentRecord,
        dedup_window_seconds: float,
    ) -> Tuple[IncidentRecord, bool]:
        """Atomically attach a repeated detection to its operational incident.

        Active incidents are reused regardless of age. Closed incidents are reused
        only inside the configured replay window, so a later genuine re-entry can
        start a new case. BEGIN IMMEDIATE serializes competing detector workers.
        """
        now = float(incident.timestamp)
        lower_bound = now - max(float(dedup_window_seconds), 0.0)
        active_statuses = ("DETECTED", "VERIFIED", "GUARD_DISPATCHED")
        zone_identity = incident.zone_id or incident.tripwire_id or ""

        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                """
                SELECT * FROM incidents
                WHERE (
                    incident_key = ?
                    OR (
                        camera_id IS ? AND object_class = ? AND (
                            (track_id IS NOT NULL AND track_id = ?)
                            OR (track_id IS NULL AND ? IS NULL
                                AND COALESCE(zone_id, tripwire_id, '') = ?
                                AND event_type = ?)
                        )
                    )
                )
                  AND (
                    status IN ('DETECTED', 'VERIFIED', 'GUARD_DISPATCHED')
                    OR COALESCE(last_detected_at, timestamp) >= ?
                  )
                ORDER BY CASE status
                    WHEN 'DETECTED' THEN 0 WHEN 'VERIFIED' THEN 1
                    WHEN 'GUARD_DISPATCHED' THEN 2 ELSE 3 END,
                    COALESCE(last_detected_at, timestamp) DESC
                LIMIT 1
                """,
                (
                    incident.incident_key,
                    incident.camera_id,
                    incident.object_class,
                    incident.track_id,
                    incident.track_id,
                    zone_identity,
                    incident.event_type,
                    lower_bound,
                ),
            ).fetchone()

            if row is None:
                incident.first_detected_at = now
                incident.last_detected_at = now
                self._insert_incident_record(conn, incident)
                self._insert_incident_event(conn, incident)
                saved = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident.id,)).fetchone()
                return IncidentRecord.from_row(saved), True

            existing = IncidentRecord.from_row(row)
            details = dict(existing.details or {})
            related_types = set(details.get("related_event_types", []))
            related_types.add(incident.event_type)
            details["related_event_types"] = sorted(related_types)
            details["last_event"] = {
                "event_type": incident.event_type,
                "timestamp": now,
                "track_id": incident.track_id,
                "confidence": incident.confidence,
            }
            priority = {"P0": 5, "P1": 4, "P2": 3, "P3": 2, "P4": 1}
            threat_level = existing.threat_level
            if priority.get(incident.threat_level, 0) > priority.get(threat_level, 0):
                threat_level = incident.threat_level
            conn.execute(
                """
                UPDATE incidents
                SET last_detected_at = MAX(COALESCE(last_detected_at, timestamp), ?),
                    updated_at = ?,
                    threat_level = ?,
                    threat_score = MAX(threat_score, ?),
                    confidence = MAX(confidence, ?),
                    details_json = ?,
                    snapshot_path = CASE WHEN snapshot_path = '' THEN ? ELSE snapshot_path END,
                    thumbnail_path = CASE WHEN thumbnail_path = '' THEN ? ELSE thumbnail_path END,
                    video_clip_path = CASE WHEN video_clip_path = '' THEN ? ELSE video_clip_path END
                WHERE id = ?
                """,
                (
                    now,
                    utc_now_iso(),
                    threat_level,
                    incident.threat_score,
                    incident.confidence,
                    json.dumps(details),
                    incident.snapshot_path,
                    incident.thumbnail_path,
                    incident.video_clip_path,
                    existing.id,
                ),
            )
            self._insert_incident_event(conn, incident, incident_id=existing.id)
            updated = conn.execute("SELECT * FROM incidents WHERE id = ?", (existing.id,)).fetchone()
            return IncidentRecord.from_row(updated), False

    @staticmethod
    def _insert_incident_record(conn: sqlite3.Connection, incident: IncidentRecord) -> None:
        conn.execute(
            """
            INSERT INTO incidents (
                id, camera_id, zone_id, tripwire_id, event_type, threat_level,
                threat_score, object_class, track_id, confidence, status,
                snapshot_path, thumbnail_path, video_clip_path, details_json,
                timestamp, incident_key, first_detected_at, last_detected_at,
                resolved_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                incident.id, incident.camera_id, incident.zone_id, incident.tripwire_id,
                incident.event_type, incident.threat_level, incident.threat_score,
                incident.object_class, incident.track_id, incident.confidence, incident.status,
                incident.snapshot_path, incident.thumbnail_path, incident.video_clip_path,
                json.dumps(incident.details), incident.timestamp, incident.incident_key,
                incident.first_detected_at, incident.last_detected_at, incident.resolved_at,
                incident.created_at, incident.updated_at,
            ),
        )

    @staticmethod
    def _insert_incident_event(
        conn: sqlite3.Connection,
        incident: IncidentRecord,
        incident_id: Optional[str] = None,
    ) -> None:
        case_id = incident_id or incident.id
        event_key = f"{incident.event_type}|{incident.track_id if incident.track_id is not None else 'scene'}"
        conn.execute(
            """
            INSERT INTO incident_events (
                incident_id, event_key, event_type, object_id, confidence,
                first_seen_at, last_seen_at, occurrence_count, details_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
            ON CONFLICT(incident_id, event_key) DO UPDATE SET
                last_seen_at = excluded.last_seen_at,
                occurrence_count = incident_events.occurrence_count + 1,
                confidence = MAX(incident_events.confidence, excluded.confidence),
                details_json = excluded.details_json
            """,
            (
                case_id, event_key, incident.event_type,
                str(incident.track_id) if incident.track_id is not None else None,
                incident.confidence, incident.timestamp, incident.timestamp,
                json.dumps(incident.details),
            ),
        )

    def list_incident_events(self, incident_id: str) -> List[Dict[str, Any]]:
        """Return correlated AI event summaries in chronological order."""
        with self.get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM incident_events WHERE incident_id = ? ORDER BY first_seen_at ASC, id ASC",
                (incident_id,),
            ).fetchall()
        result: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            try:
                item["details"] = json.loads(item.pop("details_json") or "{}")
            except (TypeError, ValueError):
                item["details"] = {}
            result.append(item)
        return result

    def resolve_active_incidents_for_zone(
        self,
        camera_id: str,
        zone_id: str,
        notes: str,
        operator_id: str = "system",
    ) -> int:
        """Resolve cases for a camera zone after its configured clear period."""
        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                """
                SELECT id, status, details_json FROM incidents
                WHERE camera_id = ? AND zone_id = ?
                  AND status IN ('DETECTED', 'VERIFIED', 'GUARD_DISPATCHED')
                """,
                (camera_id, zone_id),
            ).fetchall()
            resolved_at = utc_now_iso()
            for row in rows:
                try:
                    details = json.loads(row["details_json"] or "{}")
                except (TypeError, ValueError):
                    details = {}
                details["resolution"] = {
                    "summary": notes,
                    "resolved_by": operator_id,
                    "resolved_at": resolved_at,
                    "perimeter_status": "SECURED",
                }
                cursor = conn.execute(
                    """
                    UPDATE incidents
                    SET status = 'RESOLVED', details_json = ?, resolved_at = ?,
                        updated_at = ?
                    WHERE id = ? AND status = ?
                    """,
                    (json.dumps(details), resolved_at, resolved_at, row["id"], row["status"]),
                )
                if cursor.rowcount:
                    conn.execute(
                        """
                        INSERT INTO incident_audit_logs
                            (incident_id, operator_id, previous_status, new_status, notes, timestamp)
                        VALUES (?, ?, ?, 'RESOLVED', ?, ?)
                        """,
                        (row["id"], operator_id, row["status"], notes, resolved_at),
                    )
            return len(rows)

    def get_incident(self, incident_id: str) -> Optional[IncidentRecord]:
        """Fetch incident record by ID."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,))
            row = cursor.fetchone()
            if row is None:
                return None
            return IncidentRecord.from_row(row)

    def list_incidents(
        self,
        camera_id: Optional[str] = None,
        zone_id: Optional[str] = None,
        threat_level: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[IncidentRecord]:
        """Query incidents with filtering and pagination."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM incidents WHERE 1=1"
            params: List[Any] = []
            if camera_id is not None:
                query += " AND camera_id = ?"
                params.append(camera_id)
            if zone_id is not None:
                query += " AND zone_id = ?"
                params.append(zone_id)
            if threat_level is not None:
                query += " AND threat_level = ?"
                params.append(threat_level)
            if status is not None:
                query += " AND status = ?"
                params.append(status)

            query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])
            cursor.execute(query, tuple(params))
            return [IncidentRecord.from_row(r) for r in cursor.fetchall()]

    def count_incidents(
        self,
        camera_id: Optional[str] = None,
        zone_id: Optional[str] = None,
        threat_level: Optional[str] = None,
        status: Optional[str] = None,
    ) -> int:
        """Count total matching incidents."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            query = "SELECT COUNT(*) FROM incidents WHERE 1=1"
            params: List[Any] = []
            if camera_id is not None:
                query += " AND camera_id = ?"
                params.append(camera_id)
            if zone_id is not None:
                query += " AND zone_id = ?"
                params.append(zone_id)
            if threat_level is not None:
                query += " AND threat_level = ?"
                params.append(threat_level)
            if status is not None:
                query += " AND status = ?"
                params.append(status)

            cursor.execute(query, tuple(params))
            return int(cursor.fetchone()[0])


    def search_incidents(
        self,
        camera_id: Optional[str] = None,
        zone_id: Optional[str] = None,
        tripwire_id: Optional[str] = None,
        threat_level: Optional[str] = None,
        status: Optional[str] = None,
        object_class: Optional[str] = None,
        query: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[IncidentRecord]:
        """Filter and paginate forensic incident records."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            sql = "SELECT * FROM incidents WHERE 1=1"
            params: List[Any] = []
            if camera_id:
                sql += " AND camera_id = ?"
                params.append(camera_id)
            if zone_id:
                sql += " AND zone_id = ?"
                params.append(zone_id)
            if tripwire_id:
                sql += " AND tripwire_id = ?"
                params.append(tripwire_id)
            if threat_level:
                sql += " AND threat_level = ?"
                params.append(threat_level)
            if status:
                sql += " AND status = ?"
                params.append(status)
            if object_class:
                sql += " AND lower(object_class) = lower(?)"
                params.append(object_class)
            if start_time is not None:
                sql += " AND timestamp >= ?"
                params.append(start_time)
            if end_time is not None:
                sql += " AND timestamp <= ?"
                params.append(end_time)
            if query:
                sql += " AND (id LIKE ? OR event_type LIKE ? OR details_json LIKE ?)"
                wildcard = f"%{query}%"
                params.extend([wildcard, wildcard, wildcard])

            sql += " ORDER BY timestamp DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])
            cursor.execute(sql, tuple(params))
            return [IncidentRecord.from_row(r) for r in cursor.fetchall()]

    def count_search_incidents(
        self,
        camera_id: Optional[str] = None,
        zone_id: Optional[str] = None,
        tripwire_id: Optional[str] = None,
        threat_level: Optional[str] = None,
        status: Optional[str] = None,
        object_class: Optional[str] = None,
        query: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
    ) -> int:
        """Count total results matching multi-dimensional forensic search filters."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            sql = "SELECT COUNT(*) FROM incidents WHERE 1=1"
            params: List[Any] = []
            if camera_id:
                sql += " AND camera_id = ?"
                params.append(camera_id)
            if zone_id:
                sql += " AND zone_id = ?"
                params.append(zone_id)
            if tripwire_id:
                sql += " AND tripwire_id = ?"
                params.append(tripwire_id)
            if threat_level:
                sql += " AND threat_level = ?"
                params.append(threat_level)
            if status:
                sql += " AND status = ?"
                params.append(status)
            if object_class:
                sql += " AND lower(object_class) = lower(?)"
                params.append(object_class)
            if start_time is not None:
                sql += " AND timestamp >= ?"
                params.append(start_time)
            if end_time is not None:
                sql += " AND timestamp <= ?"
                params.append(end_time)
            if query:
                sql += " AND (id LIKE ? OR event_type LIKE ? OR details_json LIKE ?)"
                wildcard = f"%{query}%"
                params.extend([wildcard, wildcard, wildcard])

            cursor.execute(sql, tuple(params))
            return int(cursor.fetchone()[0])

    def update_incident_status(
        self,
        incident_id: str,
        new_status: str,
        operator_id: str = "system",
        notes: str = "",
    ) -> bool:
        """Update incident status and append an entry to the audit log."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT status FROM incidents WHERE id = ?", (incident_id,))
            row = cursor.fetchone()
            if row is None:
                return False

            previous_status = str(row["status"])
            cursor.execute(
                """
                UPDATE incidents
                SET status = ?, updated_at = (datetime('now', 'utc'))
                WHERE id = ?
                """,
                (new_status, incident_id),
            )
            cursor.execute(
                """
                INSERT INTO incident_audit_logs (incident_id, operator_id, previous_status, new_status, notes, timestamp)
                VALUES (?, ?, ?, ?, ?, (datetime('now', 'utc')))
                """,
                (incident_id, operator_id, previous_status, new_status, notes),
            )
            return True

    def update_incident_lifecycle(
        self,
        incident_id: str,
        new_status: str,
        operator_id: str = "system",
        notes: str = "",
        details_patch: Optional[Dict[str, Any]] = None,
        expected_statuses: Optional[List[str]] = None,
    ) -> bool:
        """Atomically update incident status, merge details patch, and append an audit log entry."""
        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.cursor()
            cursor.execute("SELECT status, details_json FROM incidents WHERE id = ?", (incident_id,))
            row = cursor.fetchone()
            if row is None:
                return False

            previous_status = str(row["status"])
            existing_details_raw = row["details_json"] or "{}"
            try:
                details = json.loads(existing_details_raw) if isinstance(existing_details_raw, str) else dict(existing_details_raw)
            except Exception:
                details = {}

            if details_patch:
                details.update(details_patch)

            where_status = ""
            update_params: List[Any] = [new_status, json.dumps(details), new_status, incident_id]
            if expected_statuses:
                where_status = f" AND status IN ({','.join('?' for _ in expected_statuses)})"
                update_params.extend(expected_statuses)
            cursor.execute(
                f"""
                UPDATE incidents
                SET status = ?, details_json = ?,
                    updated_at = (datetime('now', 'utc')),
                    resolved_at = CASE WHEN ? IN ('RESOLVED', 'FALSE_ALARM')
                        THEN COALESCE(resolved_at, datetime('now', 'utc')) ELSE resolved_at END
                WHERE id = ?{where_status}
                """,
                tuple(update_params),
            )
            if cursor.rowcount == 0:
                return False
            cursor.execute(
                """
                INSERT INTO incident_audit_logs (incident_id, operator_id, previous_status, new_status, notes, timestamp)
                VALUES (?, ?, ?, ?, ?, (datetime('now', 'utc')))
                """,
                (incident_id, operator_id, previous_status, new_status, notes),
            )
            if new_status == "GUARD_DISPATCHED" and details_patch and details_patch.get("dispatch_record"):
                self._insert_dispatch(conn, details_patch["dispatch_record"])
            return True

    @staticmethod
    def _insert_dispatch(conn, record: dict) -> None:
        conn.execute(
            """INSERT INTO operator_dispatches
               (id, incident_id, operator_id, created_at, channel, receipt, status, payload_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (record["dispatch_id"], record.get("incident_id"), record["operator_id"],
             record["timestamp"], record["radio_channel"], record["receipt"],
             record["status"], json.dumps(record)),
        )

    def save_dispatch(self, record: dict) -> None:
        with self.get_connection() as conn:
            self._insert_dispatch(conn, record)

    def list_dispatches(self, limit: int = 50) -> list[dict]:
        with self.get_connection() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM operator_dispatches ORDER BY created_at DESC, id LIMIT ?", (limit,)
            ).fetchall()
        return [json.loads(row["payload_json"]) for row in rows]

    def dispatch_count(self) -> int:
        with self.get_connection() as conn:
            return conn.execute("SELECT count(*) FROM operator_dispatches").fetchone()[0]

    def get_dispatch(self, dispatch_id: str) -> dict | None:
        with self.get_connection() as conn:
            row = conn.execute("SELECT payload_json, incident_id FROM operator_dispatches WHERE id = ?", (dispatch_id,)).fetchone()
        if row is None:
            return None
        return {**json.loads(row["payload_json"]), "incident_id": row["incident_id"]}

    def acknowledge_dispatch(self, dispatch_id: str, operator_id: str, report: dict) -> dict:
        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT payload_json, debrief_json FROM operator_dispatches WHERE id = ?", (dispatch_id,),
            ).fetchone()
            if row is None:
                raise KeyError(dispatch_id)
            if row["debrief_json"]:
                return json.loads(row["debrief_json"])
            record = json.loads(row["payload_json"])
            record.update(
                acknowledged=True, acknowledged_by=operator_id, acknowledged_at=utc_now_iso(),
                status="DEBRIEFED",
            )
            conn.execute(
                """UPDATE operator_dispatches SET payload_json = ?, status = ?,
                   acknowledged_by = ?, acknowledged_at = ?, debrief_json = ? WHERE id = ?""",
                (json.dumps(record), record["status"], operator_id, record["acknowledged_at"],
                 json.dumps(report), dispatch_id),
            )
            return report

    def list_dispatch_debriefs(self, limit: int) -> list[dict]:
        with self.get_connection() as conn:
            rows = conn.execute(
                """SELECT debrief_json FROM operator_dispatches WHERE debrief_json IS NOT NULL
                   ORDER BY acknowledged_at DESC, id LIMIT ?""", (limit,),
            ).fetchall()
        return [json.loads(row["debrief_json"]) for row in rows]

    def dispatch_all_incidents(self, operator_id: str = "SOC_OP_01") -> int:
        """Record one simulated dispatch for each open case in one transaction."""
        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                "SELECT id, camera_id, threat_level, status, details_json FROM incidents WHERE status IN ('DETECTED', 'VERIFIED')"
            ).fetchall()
            for row in rows:
                record = simulated_dispatch(
                    operator_id=operator_id, incident_id=row["id"], camera_id=row["camera_id"],
                    channel="Local simulation", callsign="Unassigned", threat_level=row["threat_level"],
                )
                details = json.loads(row["details_json"] or "{}")
                details["dispatch_record"] = record
                conn.execute(
                    """UPDATE incidents SET status = 'GUARD_DISPATCHED', details_json = ?,
                       updated_at = datetime('now', 'utc') WHERE id = ?""",
                    (json.dumps(details), row["id"]),
                )
                conn.execute(
                    """INSERT INTO incident_audit_logs (incident_id, operator_id, previous_status, new_status, notes)
                       VALUES (?, ?, ?, 'GUARD_DISPATCHED', 'Bulk simulated dispatch')""",
                    (row["id"], operator_id, row["status"]),
                )
                self._insert_dispatch(conn, record)
            return len(rows)

    def resolve_all_incidents(self, operator_id: str = "SOC_OP_01") -> int:
        """Mark all active (DETECTED, VERIFIED, GUARD_DISPATCHED) incidents as RESOLVED in persistent storage."""
        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """INSERT INTO incident_audit_logs (incident_id, operator_id, previous_status, new_status, notes)
                   SELECT id, ?, status, 'RESOLVED', 'Bulk resolution'
                   FROM incidents WHERE status IN ('DETECTED', 'VERIFIED', 'GUARD_DISPATCHED')""",
                (operator_id,),
            )
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE incidents
                SET status = 'RESOLVED', updated_at = datetime('now', 'utc'),
                    resolved_at = COALESCE(resolved_at, datetime('now', 'utc'))
                WHERE status IN ('DETECTED', 'VERIFIED', 'GUARD_DISPATCHED')
                """
            )
            return cursor.rowcount

    def list_incident_audits(self, incident_id: str) -> List[IncidentAuditLog]:
        """Fetch chronological audit trail for a specific incident."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM incident_audit_logs WHERE incident_id = ? ORDER BY id ASC",
                (incident_id,),
            )
            return [IncidentAuditLog.from_row(r) for r in cursor.fetchall()]

    def get_incident_metrics(self) -> Dict[str, Any]:
        """Aggregate high-level metrics for incident statuses and threat priorities."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT status, COUNT(*) FROM incidents GROUP BY status")
            status_counts = {r[0]: r[1] for r in cursor.fetchall()}

            cursor.execute("SELECT threat_level, COUNT(*) FROM incidents GROUP BY threat_level")
            threat_counts = {r[0]: r[1] for r in cursor.fetchall()}

            cursor.execute("SELECT COUNT(*) FROM incidents")
            total = int(cursor.fetchone()[0])

            cursor.execute("SELECT COUNT(*) FROM incident_audit_logs WHERE new_status = 'GUARD_DISPATCHED'")
            dispatches = int(cursor.fetchone()[0])

            return {
                "total_incidents": total,
                "status_breakdown": status_counts,
                "threat_breakdown": threat_counts,
                "guard_dispatches_total": dispatches,
                "active_threats": sum(status_counts.get(s, 0) for s in ["DETECTED", "VERIFIED", "GUARD_DISPATCHED"]),
            }

    def deduplicate_incidents(self) -> int:
        """Prune duplicate incidents sharing identical camera, event type, zone/tripwire and object class."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                DELETE FROM incident_audit_logs
                WHERE incident_id IN (
                    SELECT id FROM incidents
                    WHERE id NOT IN (
                        SELECT MAX(id)
                        FROM incidents
                        GROUP BY
                            coalesce(camera_id, ''),
                            event_type,
                            coalesce(zone_id, ''),
                            coalesce(tripwire_id, ''),
                            threat_level,
                            coalesce(object_class, '')
                    )
                )
                """
            )
            cursor.execute(
                """
                DELETE FROM incidents
                WHERE id NOT IN (
                    SELECT MAX(id)
                    FROM incidents
                    GROUP BY
                        coalesce(camera_id, ''),
                        event_type,
                        coalesce(zone_id, ''),
                        coalesce(tripwire_id, ''),
                        threat_level,
                        coalesce(object_class, '')
                )
                """
            )
            pruned = cursor.rowcount
            if pruned > 0:
                logger.info("Pruned %d duplicate loop/replayed incidents from database.", pruned)
            return pruned

    # =========================================================================
    # 5. CAMERA HEALTH LOGGING
    # =========================================================================

    def log_camera_health(self, health: CameraHealthLog) -> int:
        """Record periodic camera health metrics."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO camera_health_logs (camera_id, status, fps, latency_ms, dropped_frames, error_message, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    health.camera_id,
                    health.status,
                    health.fps,
                    health.latency_ms,
                    health.dropped_frames,
                    health.error_message,
                    health.timestamp,
                ),
            )
            return cursor.lastrowid

    # Alias for API ergonomics
    record_camera_health = log_camera_health

    def get_latest_camera_health(self, camera_id: str) -> Optional[CameraHealthLog]:
        """Retrieve most recent health log for a camera."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM camera_health_logs WHERE camera_id = ? ORDER BY id DESC LIMIT 1",
                (camera_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            return CameraHealthLog.from_row(row)

    def close(self) -> None:
        """Close active handles and flush database connections."""
        pass


# Keep importing route modules side-effect free. The application lifespan
# initializes the configured database before serving requests; direct users of
# the manager still receive lazy initialization on their first database access.
db_manager = DatabaseManager(initialize=False)
