"""Typed data models and records for Perimeter Awareness storage layer."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from uuid import uuid4
from typing import Any, Dict, List, Optional, Tuple, Union


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()


def _to_row_dict(row: Any) -> Dict[str, Any]:
    """Safely convert sqlite3.Row or mapping to standard dictionary."""
    if isinstance(row, dict):
        return row
    try:
        return dict(row)
    except Exception:
        d: Dict[str, Any] = {}
        if hasattr(row, "keys"):
            for k in row.keys():
                d[k] = row[k]
        return d


@dataclass
class CameraRecord:
    """Registered camera device metadata and runtime configuration."""

    id: str
    name: str
    location: str = ""
    stream_url: str = ""
    sub_stream_url: str = ""
    source_type: str = "rtsp"  # "rtsp", "webcam", "file"
    status: str = "STANDBY"     # "STANDBY", "ONLINE", "DEGRADED", "OFFLINE", "RECONNECTING"
    fps_target: float = 25.0
    is_enabled: bool = True
    configuration: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> Dict[str, Any]:
        """Convert record to dictionary."""
        return asdict(self)

    @classmethod
    def from_row(cls, row: Union[Dict[str, Any], Any]) -> "CameraRecord":
        """Instantiate CameraRecord from SQLite row or dictionary."""
        d = _to_row_dict(row)
        cfg_raw = d.get("configuration_json") or d.get("configuration", "{}")
        if isinstance(cfg_raw, str):
            try:
                cfg = json.loads(cfg_raw)
            except (ValueError, TypeError):
                cfg = {}
        elif isinstance(cfg_raw, dict):
            cfg = cfg_raw
        else:
            cfg = {}

        return cls(
            id=str(d["id"]),
            name=str(d["name"]),
            location=str(d.get("location") or ""),
            stream_url=str(d.get("stream_url") or ""),
            sub_stream_url=str(d.get("sub_stream_url") or ""),
            source_type=str(d.get("source_type") or "rtsp"),
            status=str(d.get("status") or "STANDBY"),
            fps_target=float(d.get("fps_target") or 25.0),
            is_enabled=bool(d.get("is_enabled", 1)),
            configuration=cfg,
            created_at=str(d.get("created_at") or utc_now_iso()),
            updated_at=str(d.get("updated_at") or utc_now_iso()),
        )


@dataclass
class ZoneRecord:
    """Perimeter spatial zone definition and security parameters."""

    id: str
    name: str
    camera_id: Optional[str] = None
    description: str = ""
    coordinate_mode: str = "normalized"  # "normalized" or "absolute"
    zone_type: str = "transit"           # "transit", "restricted", "early_warning", "sterile_buffer"
    security_level: str = "NORMAL"       # "NORMAL", "HIGH_SECURITY", "CRITICAL"
    max_dwell_seconds: float = 15.0
    max_occupancy: int = 5
    polygon: List[List[float]] = field(default_factory=list)
    color: List[int] = field(default_factory=lambda: [0, 220, 0])
    active: bool = True
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> Dict[str, Any]:
        """Convert record to dictionary."""
        return asdict(self)

    @classmethod
    def from_row(cls, row: Union[Dict[str, Any], Any]) -> "ZoneRecord":
        """Instantiate ZoneRecord from SQLite row or dictionary."""
        d = _to_row_dict(row)
        poly_raw = d.get("polygon_json") or d.get("polygon", "[]")
        if isinstance(poly_raw, str):
            try:
                poly = json.loads(poly_raw)
            except (ValueError, TypeError):
                poly = []
        elif isinstance(poly_raw, list):
            poly = poly_raw
        else:
            poly = []

        col_raw = d.get("color_json") or d.get("color", "[0, 220, 0]")
        if isinstance(col_raw, str):
            try:
                col = json.loads(col_raw)
            except (ValueError, TypeError):
                col = [0, 220, 0]
        elif isinstance(col_raw, list):
            col = col_raw
        else:
            col = [0, 220, 0]

        return cls(
            id=str(d["id"]),
            name=str(d["name"]),
            camera_id=str(d["camera_id"]) if d.get("camera_id") else None,
            description=str(d.get("description") or ""),
            coordinate_mode=str(d.get("coordinate_mode") or "normalized"),
            zone_type=str(d.get("zone_type") or "transit"),
            security_level=str(d.get("security_level") or "NORMAL"),
            max_dwell_seconds=float(d.get("max_dwell_seconds") or 15.0),
            max_occupancy=int(d.get("max_occupancy") or 5),
            polygon=poly,
            color=col,
            active=bool(d.get("active", 1)),
            created_at=str(d.get("created_at") or utc_now_iso()),
            updated_at=str(d.get("updated_at") or utc_now_iso()),
        )


@dataclass
class TripwireRecord:
    """Virtual boundary tripwire line and directional orientation."""

    id: str
    name: str
    camera_id: Optional[str] = None
    description: str = ""
    coordinate_mode: str = "normalized"
    line_coordinates: List[List[float]] = field(default_factory=list)  # [[x1, y1], [x2, y2]]
    directional_vector: str = "INBOUND"  # "INBOUND", "OUTBOUND", "BIDIRECTIONAL"
    severity: str = "HIGH"
    active: bool = True
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> Dict[str, Any]:
        """Convert record to dictionary."""
        return asdict(self)

    @classmethod
    def from_row(cls, row: Union[Dict[str, Any], Any]) -> "TripwireRecord":
        """Instantiate TripwireRecord from SQLite row or dictionary."""
        d = _to_row_dict(row)
        line_raw = d.get("line_coordinates_json") or d.get("line_coordinates", "[]")
        if isinstance(line_raw, str):
            try:
                line_coords = json.loads(line_raw)
            except (ValueError, TypeError):
                line_coords = []
        elif isinstance(line_raw, list):
            line_coords = line_raw
        else:
            line_coords = []

        return cls(
            id=str(d["id"]),
            name=str(d["name"]),
            camera_id=str(d["camera_id"]) if d.get("camera_id") else None,
            description=str(d.get("description") or ""),
            coordinate_mode=str(d.get("coordinate_mode") or "normalized"),
            line_coordinates=line_coords,
            directional_vector=str(d.get("directional_vector") or "INBOUND"),
            severity=str(d.get("severity") or "HIGH"),
            active=bool(d.get("active", 1)),
            created_at=str(d.get("created_at") or utc_now_iso()),
            updated_at=str(d.get("updated_at") or utc_now_iso()),
        )


@dataclass
class IncidentRecord:
    """Perimeter security breach or detected threat incident."""

    id: str
    event_type: str
    timestamp: float
    camera_id: Optional[str] = None
    zone_id: Optional[str] = None
    tripwire_id: Optional[str] = None
    threat_level: str = "P3"      # "P0", "P1", "P2", "P3", "P4"
    threat_score: float = 0.0     # 0.0 to 100.0
    object_class: str = "person"
    track_id: Optional[int] = None
    confidence: float = 1.0
    status: str = "DETECTED"      # "DETECTED", "VERIFIED", "GUARD_DISPATCHED", "RESOLVED", "FALSE_ALARM"
    snapshot_path: str = ""
    thumbnail_path: str = ""
    video_clip_path: str = ""
    details: Dict[str, Any] = field(default_factory=dict)
    incident_key: Optional[str] = None
    first_detected_at: Optional[float] = None
    last_detected_at: Optional[float] = None
    resolved_at: Optional[str] = None
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> Dict[str, Any]:
        """Convert record to dictionary."""
        return asdict(self)

    @classmethod
    def from_row(cls, row: Union[Dict[str, Any], Any]) -> "IncidentRecord":
        """Instantiate IncidentRecord from SQLite row or dictionary."""
        d = _to_row_dict(row)
        details_raw = d.get("details_json") or d.get("details", "{}")
        if isinstance(details_raw, str):
            try:
                details = json.loads(details_raw)
            except (ValueError, TypeError):
                details = {}
        elif isinstance(details_raw, dict):
            details = details_raw
        else:
            details = {}

        return cls(
            id=str(d["id"]),
            event_type=str(d["event_type"]),
            timestamp=float(d.get("timestamp") or 0.0),
            camera_id=str(d["camera_id"]) if d.get("camera_id") else None,
            zone_id=str(d["zone_id"]) if d.get("zone_id") else None,
            tripwire_id=str(d["tripwire_id"]) if d.get("tripwire_id") else None,
            threat_level=str(d.get("threat_level") or "P3"),
            threat_score=float(d.get("threat_score") or 0.0),
            object_class=str(d.get("object_class") or "person"),
            track_id=int(d["track_id"]) if d.get("track_id") is not None else None,
            confidence=float(d.get("confidence") or 1.0),
            status=str(d.get("status") or "DETECTED"),
            snapshot_path=str(d.get("snapshot_path") or ""),
            thumbnail_path=str(d.get("thumbnail_path") or ""),
            video_clip_path=str(d.get("video_clip_path") or ""),
            details=details,
            incident_key=str(d["incident_key"]) if d.get("incident_key") else None,
            first_detected_at=float(d["first_detected_at"]) if d.get("first_detected_at") is not None else None,
            last_detected_at=float(d["last_detected_at"]) if d.get("last_detected_at") is not None else None,
            resolved_at=str(d["resolved_at"]) if d.get("resolved_at") else None,
            created_at=str(d.get("created_at") or utc_now_iso()),
            updated_at=str(d.get("updated_at") or utc_now_iso()),
        )

    @classmethod
    def from_alert_decision(
        cls,
        decision: Any,
        camera_id: Optional[str] = None,
        incident_id: Optional[str] = None,
    ) -> "IncidentRecord":
        """Construct an IncidentRecord from an AlertDecision and its evidence artifacts."""
        ev = decision.event
        inc_id = incident_id or f"inc_{uuid4().hex[:12]}"
        return cls(
            id=inc_id,
            event_type=ev.event_type,
            timestamp=decision.timestamp,
            camera_id=camera_id or ev.details.get("camera_id"),
            zone_id=ev.zone_id,
            tripwire_id=ev.details.get("tripwire_id"),
            threat_level=getattr(decision, "threat_level", "P3"),
            threat_score=getattr(decision, "threat_score", 0.0),
            object_class=getattr(ev, "object_class", "person"),
            track_id=getattr(ev, "track_id", None),
            confidence=float(ev.details.get("confidence", 1.0)),
            status="DETECTED",
            snapshot_path=decision.snapshot_path or "",
            thumbnail_path=decision.thumbnail_path or "",
            video_clip_path=decision.video_clip_path or "",
            details=dict(ev.details),
        )


@dataclass
class IncidentAuditLog:
    """Historical audit entry for incident status mutations."""

    id: Optional[int] = None
    incident_id: str = ""
    operator_id: str = "system"
    previous_status: str = "DETECTED"
    new_status: str = "VERIFIED"
    notes: str = ""
    timestamp: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> Dict[str, Any]:
        """Convert record to dictionary."""
        return asdict(self)

    @classmethod
    def from_row(cls, row: Union[Dict[str, Any], Any]) -> "IncidentAuditLog":
        """Instantiate IncidentAuditLog from SQLite row or dictionary."""
        d = _to_row_dict(row)
        return cls(
            id=int(d["id"]) if d.get("id") is not None else None,
            incident_id=str(d["incident_id"]),
            operator_id=str(d.get("operator_id") or "system"),
            previous_status=str(d.get("previous_status") or "DETECTED"),
            new_status=str(d.get("new_status") or "VERIFIED"),
            notes=str(d.get("notes") or ""),
            timestamp=str(d.get("timestamp") or utc_now_iso()),
        )


@dataclass
class CameraHealthLog:
    """Periodic health and performance telemetry for camera streams."""

    id: Optional[int] = None
    camera_id: str = ""
    status: str = "ONLINE"
    fps: float = 0.0
    latency_ms: float = 0.0
    dropped_frames: int = 0
    error_message: Optional[str] = None
    timestamp: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> Dict[str, Any]:
        """Convert record to dictionary."""
        return asdict(self)

    @classmethod
    def from_row(cls, row: Union[Dict[str, Any], Any]) -> "CameraHealthLog":
        """Instantiate CameraHealthLog from SQLite row or dictionary."""
        d = _to_row_dict(row)
        return cls(
            id=int(d["id"]) if d.get("id") is not None else None,
            camera_id=str(d["camera_id"]),
            status=str(d.get("status") or "ONLINE"),
            fps=float(d.get("fps") or 0.0),
            latency_ms=float(d.get("latency_ms") or 0.0),
            dropped_frames=int(d.get("dropped_frames") or 0),
            error_message=str(d["error_message"]) if d.get("error_message") else None,
            timestamp=str(d.get("timestamp") or utc_now_iso()),
        )
