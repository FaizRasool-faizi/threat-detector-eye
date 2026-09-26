"""Event Log Reader for Perimeter Awareness Analytics.

Reads and normalizes structured event logs from CSV and JSONL (NDJSON) formats
into typed EventRecord dataclasses with robust validation and error handling.
"""

from dataclasses import dataclass
import csv
import json
import logging
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Union

from src.utils.config_loader import get_project_root, load_settings

logger = logging.getLogger("PerimeterAnalytics.Reader")


@dataclass
class EventRecord:
    """Normalized structured event record consumed by AnalyticsEngine."""

    timestamp: Union[float, str]
    frame_index: int
    event_type: str
    severity: str
    track_id: Optional[int]
    object_class: str = "person"
    confidence: float = 1.0
    zone_id: str = ""
    zone_name: str = ""
    dwell_duration_seconds: Optional[float] = None
    occupancy_count: Optional[int] = None
    alert_triggered: bool = False
    snapshot_requested: bool = False
    snapshot_path: Optional[str] = None
    message: str = ""

    @property
    def is_numeric_timestamp(self) -> bool:
        """Check if timestamp is numeric stream time (seconds)."""
        if isinstance(self.timestamp, (int, float)):
            return True
        try:
            float(self.timestamp)
            return True
        except (ValueError, TypeError):
            return False

    @property
    def numeric_timestamp(self) -> Optional[float]:
        """Return numeric timestamp value in seconds, or None if timestamp is non-numeric."""
        try:
            return float(self.timestamp)
        except (ValueError, TypeError):
            return None


class EventLogReader:
    """Reader for perimeter event logs in CSV or JSONL formats."""

    def __init__(
        self,
        csv_path: Optional[Union[str, Path]] = None,
        jsonl_path: Optional[Union[str, Path]] = None,
        preferred_format: str = "auto",
    ) -> None:
        """Initialize EventLogReader.

        Args:
            csv_path: Path to CSV event log file.
            jsonl_path: Path to JSONL event log file.
            preferred_format: "auto", "jsonl", or "csv".
        """
        root = get_project_root()
        self.csv_path = Path(csv_path) if csv_path else None
        if self.csv_path and not self.csv_path.is_absolute():
            self.csv_path = root / self.csv_path

        self.jsonl_path = Path(jsonl_path) if jsonl_path else None
        if self.jsonl_path and not self.jsonl_path.is_absolute():
            self.jsonl_path = root / self.jsonl_path

        self.preferred_format = preferred_format.lower()
        self.errors: List[str] = []
        self.records_read: int = 0

    @classmethod
    def from_config(cls, config: Optional[Dict[str, Any]] = None) -> "EventLogReader":
        """Factory method constructing an EventLogReader from project settings."""
        if config is None:
            config = load_settings()

        analytics_cfg = config.get("analytics", {})
        input_cfg = analytics_cfg.get("input", {})
        logging_cfg = config.get("logging", {})

        csv_path = input_cfg.get("csv") or logging_cfg.get("events_csv", "logs/events.csv")
        jsonl_path = input_cfg.get("jsonl") or logging_cfg.get("events_json", "logs/events.json")
        preferred_format = input_cfg.get("preferred_format", "auto")

        return cls(
            csv_path=csv_path,
            jsonl_path=jsonl_path,
            preferred_format=preferred_format,
        )

    def _determine_source_and_format(
        self,
        source: Optional[Union[str, Path]] = None,
        format_hint: Optional[str] = None,
    ) -> tuple[Path, str]:
        """Determine path and format to read from."""
        root = get_project_root()
        if source is not None:
            path = Path(source)
            if not path.is_absolute():
                path = root / path
            fmt = format_hint.lower() if format_hint else ("csv" if path.suffix.lower() == ".csv" else "jsonl")
            return path, fmt

        # Use configured preference
        fmt = self.preferred_format
        if fmt == "csv" and self.csv_path:
            return self.csv_path, "csv"
        elif fmt == "jsonl" and self.jsonl_path:
            return self.jsonl_path, "jsonl"
        else:
            # Auto: prefer jsonl if exists and non-empty, otherwise csv
            if self.jsonl_path and self.jsonl_path.exists() and self.jsonl_path.stat().st_size > 0:
                return self.jsonl_path, "jsonl"
            elif self.csv_path and self.csv_path.exists():
                return self.csv_path, "csv"
            elif self.jsonl_path:
                return self.jsonl_path, "jsonl"
            elif self.csv_path:
                return self.csv_path, "csv"
            else:
                raise FileNotFoundError("No event log path specified or configured.")

    def read(
        self,
        source: Optional[Union[str, Path]] = None,
        format_hint: Optional[str] = None,
    ) -> List[EventRecord]:
        """Read all event records from specified or configured log file."""
        return list(self.iter_records(source=source, format_hint=format_hint))

    def iter_records(
        self,
        source: Optional[Union[str, Path]] = None,
        format_hint: Optional[str] = None,
    ) -> Iterator[EventRecord]:
        """Incrementally yield validated EventRecord objects from the log."""
        self.errors.clear()
        self.records_read = 0

        path, fmt = self._determine_source_and_format(source, format_hint)
        if not path.exists():
            logger.warning(f"Event log file does not exist: {path}")
            return

        if fmt == "csv":
            yield from self._iter_csv(path)
        else:
            yield from self._iter_jsonl(path)

    def read_csv(self, path: Optional[Union[str, Path]] = None) -> List[EventRecord]:
        """Convenience method to read records directly from CSV."""
        target = path or self.csv_path
        if target is None:
            raise ValueError("CSV path not provided.")
        return list(self.iter_records(source=target, format_hint="csv"))

    def read_jsonl(self, path: Optional[Union[str, Path]] = None) -> List[EventRecord]:
        """Convenience method to read records directly from JSONL."""
        target = path or self.jsonl_path
        if target is None:
            raise ValueError("JSONL path not provided.")
        return list(self.iter_records(source=target, format_hint="jsonl"))

    def _iter_csv(self, path: Path) -> Iterator[EventRecord]:
        """Stream records from CSV file."""
        with open(path, "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            line_idx = 1
            for row in reader:
                line_idx += 1
                record = self._parse_dict(row, line_idx=line_idx, source_fmt="csv")
                if record is not None:
                    self.records_read += 1
                    yield record

    def _iter_jsonl(self, path: Path) -> Iterator[EventRecord]:
        """Stream records from JSONL file."""
        with open(path, "r", encoding="utf-8") as f:
            line_idx = 0
            for line in f:
                line_idx += 1
                line_str = line.strip()
                if not line_str:
                    continue  # Ignore blank lines gracefully
                try:
                    data = json.loads(line_str)
                except json.JSONDecodeError as exc:
                    err = f"Malformed JSON line {line_idx} in {path.name}: {exc}"
                    self.errors.append(err)
                    logger.warning(err)
                    continue

                record = self._parse_dict(data, line_idx=line_idx, source_fmt="jsonl")
                if record is not None:
                    self.records_read += 1
                    yield record

    def _parse_dict(
        self,
        raw: Dict[str, Any],
        line_idx: int,
        source_fmt: str,
    ) -> Optional[EventRecord]:
        """Validate and cast raw dictionary to EventRecord."""
        # Check required fields
        required_fields = ["event_type", "severity", "frame_index"]
        for field in required_fields:
            if field not in raw or raw[field] is None or (isinstance(raw[field], str) and raw[field].strip() == ""):
                err = f"Missing required field '{field}' at line {line_idx} ({source_fmt})"
                self.errors.append(err)
                return None

        try:
            # Parse frame_index
            frame_index = int(raw["frame_index"])

            # Parse event_type and severity
            event_type = str(raw["event_type"]).strip()
            severity = str(raw["severity"]).strip().upper()

            # Parse timestamp: try numeric float first, keep original string if non-numeric
            raw_ts = raw.get("timestamp", 0.0)
            if raw_ts is None or (isinstance(raw_ts, str) and raw_ts.strip() == ""):
                timestamp: Union[float, str] = 0.0
            else:
                try:
                    timestamp = float(raw_ts)
                except (ValueError, TypeError):
                    timestamp = str(raw_ts).strip()

            # Parse track_id
            raw_tid = raw.get("track_id")
            track_id: Optional[int] = None
            if raw_tid is not None and str(raw_tid).strip() != "":
                try:
                    track_id = int(raw_tid)
                except (ValueError, TypeError):
                    track_id = None

            # Parse object_class and confidence
            object_class = str(raw.get("object_class") or "person").strip()
            raw_conf = raw.get("confidence")
            try:
                confidence = float(raw_conf) if raw_conf is not None and str(raw_conf).strip() != "" else 1.0
            except (ValueError, TypeError):
                confidence = 1.0

            # Parse zone info
            zone_id = str(raw.get("zone_id") or "").strip()
            zone_name = str(raw.get("zone_name") or "").strip()

            # Parse dwell duration
            raw_dwell = raw.get("dwell_duration_seconds")
            dwell_duration_seconds: Optional[float] = None
            if raw_dwell is not None and str(raw_dwell).strip() != "":
                try:
                    dwell_duration_seconds = float(raw_dwell)
                except (ValueError, TypeError):
                    dwell_duration_seconds = None

            # Parse occupancy count
            raw_occ = raw.get("occupancy_count")
            occupancy_count: Optional[int] = None
            if raw_occ is not None and str(raw_occ).strip() != "":
                try:
                    occupancy_count = int(raw_occ)
                except (ValueError, TypeError):
                    occupancy_count = None

            # Parse booleans
            alert_triggered = self._coerce_bool(raw.get("alert_triggered"))
            snapshot_requested = self._coerce_bool(raw.get("snapshot_requested"))

            # Snapshot path and message
            snapshot_path = raw.get("snapshot_path")
            if snapshot_path is not None:
                snapshot_path = str(snapshot_path).strip() or None

            message = str(raw.get("message") or "").strip()

            return EventRecord(
                timestamp=timestamp,
                frame_index=frame_index,
                event_type=event_type,
                severity=severity,
                track_id=track_id,
                object_class=object_class,
                confidence=confidence,
                zone_id=zone_id,
                zone_name=zone_name,
                dwell_duration_seconds=dwell_duration_seconds,
                occupancy_count=occupancy_count,
                alert_triggered=alert_triggered,
                snapshot_requested=snapshot_requested,
                snapshot_path=snapshot_path,
                message=message,
            )

        except Exception as exc:
            err = f"Failed to parse record at line {line_idx} ({source_fmt}): {exc}"
            self.errors.append(err)
            logger.warning(err)
            return None

    @staticmethod
    def _coerce_bool(val: Any) -> bool:
        """Safely coerce boolean from strings, ints, or booleans."""
        if val is None:
            return False
        if isinstance(val, bool):
            return val
        s = str(val).strip().lower()
        return s in ("true", "1", "yes", "t", "y")
