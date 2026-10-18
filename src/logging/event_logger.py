"""Structured Event Logging Engine for Perimeter Awareness.

Persists perimeter-awareness events concurrently to CSV and JSON Lines (NDJSON)
with thread safety, buffering, and fault tolerance.
"""

from dataclasses import asdict, dataclass
import csv
import json
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional, Union

from src.alerts.alert_engine import AlertDecision
from src.events.event_engine import PerimeterEvent
from src.utils.config_loader import get_project_root, load_settings

# Stable deterministic CSV column schema
CSV_FIELDNAMES = [
    "timestamp",
    "frame_index",
    "event_type",
    "severity",
    "track_id",
    "object_class",
    "confidence",
    "zone_id",
    "zone_name",
    "dwell_duration_seconds",
    "occupancy_count",
    "alert_triggered",
    "snapshot_requested",
    "snapshot_path",
    "message",
]


@dataclass
class EventLogRecord:
    """Normalized structured log record schema."""

    timestamp: Union[float, str]
    frame_index: int
    event_type: str
    severity: str
    track_id: Optional[int]
    object_class: str
    confidence: float
    zone_id: str
    zone_name: str
    dwell_duration_seconds: Optional[float]
    occupancy_count: Optional[int]
    alert_triggered: bool
    snapshot_requested: bool
    snapshot_path: Optional[str]
    message: str

    def to_csv_dict(self) -> Dict[str, Any]:
        """Convert record to CSV dictionary with safe empty-string fallbacks."""
        d = asdict(self)
        for k, v in d.items():
            if v is None:
                d[k] = ""
        return d

    def to_json_dict(self) -> Dict[str, Any]:
        """Convert record to standard JSON dictionary."""
        return asdict(self)


class EventLogger:
    """Thread-safe, buffered event logger supporting CSV, JSON Lines, and SQLite persistence."""

    def __init__(
        self,
        csv_path: Union[str, Path] = "logs/events.csv",
        json_path: Union[str, Path] = "logs/events.json",
        enabled: bool = True,
        flush_interval: int = 10,
        append: bool = True,
        max_log_size_mb: int = 50,
        log_to_db: bool = True,
        db_manager: Optional[Any] = None,
    ) -> None:
        """Initialize EventLogger.

        Args:
            csv_path: Path to CSV output file.
            json_path: Path to JSON Lines output file.
            enabled: Master toggle for logging.
            flush_interval: Number of events to buffer before auto-flushing to disk.
            append: If True, appends to existing log files; if False, overwrites.
            max_log_size_mb: Maximum size in MB before rotating log files.
            log_to_db: Whether to persist events to the relational SQLite database.
            db_manager: Optional DatabaseManager instance; defaults to global singleton.
        """
        self.enabled = enabled
        self.flush_interval = max(1, flush_interval)
        self.append = append
        self.max_bytes = max(1, max_log_size_mb) * 1024 * 1024
        self.log_to_db = log_to_db

        if db_manager is not None:
            self.db_manager = db_manager
        elif self.log_to_db:
            try:
                from src.storage.db_manager import db_manager as default_db
                self.db_manager = default_db
            except Exception:
                self.db_manager = None
        else:
            self.db_manager = None

        # Resolve paths relative to project root
        root = get_project_root()
        self.csv_path = Path(csv_path) if Path(csv_path).is_absolute() else root / csv_path
        self.json_path = Path(json_path) if Path(json_path).is_absolute() else root / json_path

        # Ensure parent directories exist
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        self.json_path.parent.mkdir(parents=True, exist_ok=True)

        self._lock = threading.Lock()
        self._buffer: List[EventLogRecord] = []
        self._is_closed = False

        if self.enabled:
            if not self.append:
                self._truncate_files()
            else:
                self._ensure_csv_header()

    @classmethod
    def from_config(cls, config_path: Union[str, Path] = "configs/settings.yaml") -> "EventLogger":
        """Instantiate EventLogger directly from application settings."""
        settings = load_settings(config_path)
        log_cfg = settings.get("logging", {})
        storage_cfg = settings.get("storage", {})

        return cls(
            csv_path=log_cfg.get("events_csv", "logs/events.csv"),
            json_path=log_cfg.get("events_json", "logs/events.json"),
            enabled=bool(log_cfg.get("enabled", True)),
            flush_interval=int(log_cfg.get("flush_interval", 10)),
            append=bool(log_cfg.get("append", True)),
            max_log_size_mb=int(log_cfg.get("max_log_size_mb", 50)),
            log_to_db=bool(storage_cfg.get("enabled", True)),
        )

    def _truncate_files(self) -> None:
        """Clear log files and initialize fresh CSV header."""
        with self._lock:
            with open(self.csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
                writer.writeheader()
            with open(self.json_path, "w", encoding="utf-8") as f:
                f.truncate(0)

    def _ensure_csv_header(self) -> None:
        """Ensure CSV file exists and has the appropriate header line."""
        with self._lock:
            if not self.csv_path.exists() or self.csv_path.stat().st_size == 0:
                with open(self.csv_path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
                    writer.writeheader()

    def _check_rotation(self, file_path: Path) -> None:
        """Rotate log file if it exceeds max_bytes."""
        if file_path.exists() and file_path.stat().st_size >= self.max_bytes:
            rotated = file_path.with_name(f"{file_path.name}.1")
            if rotated.exists():
                rotated.unlink()
            file_path.rename(rotated)
            if file_path == self.csv_path:
                with open(self.csv_path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
                    writer.writeheader()

    def _event_to_record(
        self,
        event: PerimeterEvent,
        alert_decision: Optional[AlertDecision] = None,
    ) -> EventLogRecord:
        """Normalize PerimeterEvent and AlertDecision into a consistent EventLogRecord."""
        # Extract dwell duration
        dwell = event.details.get("dwell_duration_seconds")
        if dwell is None:
            dwell = event.details.get("total_dwell_seconds")

        # Extract occupancy count
        occupancy = event.details.get("occupancy_count")

        # Extract alert decision parameters
        if alert_decision is not None:
            alert_trig = alert_decision.alert_triggered
            snap_req = alert_decision.snapshot_requested
            snap_path = alert_decision.snapshot_path
            msg = alert_decision.message
            sev = alert_decision.severity
        else:
            alert_trig = False
            snap_req = False
            snap_path = event.details.get("snapshot_path")
            msg = f"{event.event_type} in {event.zone_name}"
            sev = event.severity

        # Fallback snapshot_path from event details if not present in decision
        if not snap_path and "snapshot_path" in event.details:
            snap_path = event.details["snapshot_path"]

        return EventLogRecord(
            timestamp=event.timestamp,
            frame_index=event.frame_idx,
            event_type=event.event_type,
            severity=sev,
            track_id=event.track_id,
            object_class=event.object_class,
            confidence=round(event.confidence, 4),
            zone_id=event.zone_id,
            zone_name=event.zone_name,
            dwell_duration_seconds=round(dwell, 2) if dwell is not None else None,
            occupancy_count=int(occupancy) if occupancy is not None else None,
            alert_triggered=bool(alert_trig),
            snapshot_requested=bool(snap_req),
            snapshot_path=str(snap_path) if snap_path else None,
            message=str(msg),
        )

    def log_event(
        self,
        event: PerimeterEvent,
        alert_decision: Optional[AlertDecision] = None,
    ) -> Optional[Dict[str, Any]]:
        """Log a perimeter event and its corresponding alert decision.

        Args:
            event: The triggering PerimeterEvent instance.
            alert_decision: Optional AlertDecision associated with the event.

        Returns:
            Normalized record dictionary if logged, or None if logging is disabled.
        """
        if not self.enabled or self._is_closed:
            return None

        record = self._event_to_record(event, alert_decision)

        # Relational database persistence (only for real security breaches & triggered alerts)
        if (
            self.log_to_db
            and self.db_manager is not None
            and (record.alert_triggered or str(record.severity).upper() in ("HIGH", "CRITICAL"))
        ):
            try:
                from src.storage.models import IncidentRecord
                snap_path = record.snapshot_path or ""
                sev_upper = str(record.severity).upper()
                sev_map = {"HIGH": ("P1", 85.0), "MEDIUM": ("P2", 60.0), "LOW": ("P3", 35.0)}
                threat_level, threat_score = sev_map.get(sev_upper, ("P3", 30.0))

                # Escalate if restricted zone
                zone_str = f"{record.zone_id} {record.zone_name}".upper()
                if "RESTRICTED" in zone_str and sev_upper == "HIGH":
                    threat_level, threat_score = "P0", 95.0

                incident_id = f"inc_{record.frame_index}_{record.track_id if record.track_id is not None else 'zone'}_{int(float(record.timestamp) * 1000)}"
                incident_rec = IncidentRecord(
                    id=incident_id,
                    event_type=record.event_type,
                    timestamp=float(record.timestamp),
                    camera_id=str(event.details.get("camera_id")) if event.details.get("camera_id") else None,
                    zone_id=record.zone_id,
                    threat_level=threat_level,
                    threat_score=threat_score,
                    object_class=record.object_class,
                    track_id=record.track_id,
                    confidence=record.confidence,
                    status="DETECTED",
                    snapshot_path=snap_path,
                    details=event.details if hasattr(event, "details") and isinstance(event.details, dict) else {},
                )
                self.db_manager.log_incident(incident_rec)
            except Exception:
                # DB logging must never interrupt primary logging or video processing
                pass

        with self._lock:
            self._buffer.append(record)
            if len(self._buffer) >= self.flush_interval:
                self._flush_locked()

        return record.to_json_dict()

    def _flush_locked(self) -> None:
        """Write all buffered records to disk (must be called with self._lock held)."""
        if not self._buffer:
            return

        self._check_rotation(self.csv_path)
        self._check_rotation(self.json_path)

        # 1. Append to CSV
        csv_exists = self.csv_path.exists() and self.csv_path.stat().st_size > 0
        with open(self.csv_path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
            if not csv_exists:
                writer.writeheader()
            for rec in self._buffer:
                writer.writerow(rec.to_csv_dict())
            f.flush()

        # 2. Append to JSON Lines (NDJSON)
        with open(self.json_path, "a", encoding="utf-8") as f:
            for rec in self._buffer:
                f.write(json.dumps(rec.to_json_dict(), ensure_ascii=False) + "\n")
            f.flush()

        self._buffer.clear()

    def flush(self) -> None:
        """Force flush all buffered events to disk."""
        if not self.enabled or self._is_closed:
            return
        with self._lock:
            self._flush_locked()

    def close(self) -> None:
        """Flush remaining buffered events and safely close the logger."""
        if self._is_closed:
            return
        self.flush()
        with self._lock:
            self._is_closed = True

    def __enter__(self) -> "EventLogger":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
