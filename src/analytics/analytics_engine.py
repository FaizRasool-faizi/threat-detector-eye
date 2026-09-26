"""Analytics Engine for Perimeter Situational Awareness.

Computes operational perimeter metrics, zone statistics, dwell and occupancy analytics,
temporal patterns, and data consistency validations from structured event records.
"""

from dataclasses import asdict, dataclass, field
from datetime import datetime
import time
from typing import Any, Dict, List, Optional, Set

from src.analytics.event_reader import EventRecord


@dataclass
class GlobalMetrics:
    """System-level high-level perimeter metrics."""

    total_events: int = 0
    unique_track_ids: int = 0
    total_alerts: int = 0
    total_snapshots: int = 0
    total_entries: int = 0
    total_exits: int = 0
    total_dwell_alerts: int = 0
    total_count_threshold_events: int = 0


@dataclass
class EventTypeMetric:
    """Per-event-type summary statistics."""

    event_type: str
    count: int = 0
    alert_count: int = 0
    snapshot_count: int = 0
    average_confidence: float = 0.0


@dataclass
class SeverityMetric:
    """Per-severity summary statistics."""

    severity: str
    event_count: int = 0
    alert_count: int = 0
    percentage: float = 0.0


@dataclass
class ZoneMetric:
    """Per-zone activity and dwell statistics."""

    zone_id: str
    zone_name: str
    total_events: int = 0
    entries: int = 0
    exits: int = 0
    dwell_alerts: int = 0
    count_threshold_events: int = 0
    unique_tracks: int = 0
    average_dwell_duration: Optional[float] = None
    maximum_dwell_duration: Optional[float] = None
    alert_count: int = 0
    snapshot_count: int = 0


@dataclass
class DwellAnalytics:
    """Overall dwell duration statistics."""

    average_dwell_duration: Optional[float] = None
    maximum_dwell_duration: Optional[float] = None
    minimum_dwell_duration: Optional[float] = None
    dwell_threshold_events: int = 0


@dataclass
class OccupancyAnalytics:
    """Overall zone occupancy and crowd threshold statistics."""

    maximum_occupancy: Optional[int] = None
    average_occupancy: Optional[float] = None
    count_threshold_events: int = 0


@dataclass
class TimelineBin:
    """Single timeline interval bucket."""

    window_start: float
    window_end: float
    label: str
    event_count: int = 0
    alert_count: int = 0
    snapshot_count: int = 0


@dataclass
class TimeAnalytics:
    """Temporal distribution of events across time."""

    timestamp_mode: str = "numeric"  # "numeric", "iso", or "empty"
    timeline_interval_seconds: float = 2.0
    timeline: List[Dict[str, Any]] = field(default_factory=list)
    events_by_hour: Dict[str, int] = field(default_factory=dict)
    events_by_minute: Dict[str, int] = field(default_factory=dict)


@dataclass
class PerformanceMetric:
    """Execution performance of the analytics engine."""

    records_processed: int = 0
    processing_time_ms: float = 0.0
    records_per_second: float = 0.0


@dataclass
class ConsistencyReport:
    """Internal validation of event counts and relations."""

    is_consistent: bool = True
    issues: List[str] = field(default_factory=list)


@dataclass
class AnalyticsResult:
    """Complete aggregated perimeter analytics outcome."""

    global_metrics: GlobalMetrics = field(default_factory=GlobalMetrics)
    event_type_metrics: Dict[str, EventTypeMetric] = field(default_factory=dict)
    severity_metrics: Dict[str, SeverityMetric] = field(default_factory=dict)
    zone_metrics: Dict[str, ZoneMetric] = field(default_factory=dict)
    dwell_analytics: DwellAnalytics = field(default_factory=DwellAnalytics)
    occupancy_analytics: OccupancyAnalytics = field(default_factory=OccupancyAnalytics)
    time_analytics: TimeAnalytics = field(default_factory=TimeAnalytics)
    consistency: ConsistencyReport = field(default_factory=ConsistencyReport)
    performance: PerformanceMetric = field(default_factory=PerformanceMetric)

    def to_dict(self) -> Dict[str, Any]:
        """Convert entire analytics result to JSON-serializable dictionary."""
        return asdict(self)


class AnalyticsEngine:
    """Processes structured perimeter events into operational analytics."""

    def __init__(
        self,
        timeline_interval_seconds: float = 2.0,
        known_zones: Optional[List[Dict[str, str]]] = None,
    ) -> None:
        """Initialize AnalyticsEngine.

        Args:
            timeline_interval_seconds: Interval size for timeline binning.
            known_zones: Optional list of dicts with 'id' and 'name' for empty zones inclusion.
        """
        self.timeline_interval_seconds = max(0.5, float(timeline_interval_seconds))
        self.known_zones = known_zones or []

    def process(self, records: List[EventRecord]) -> AnalyticsResult:
        """Compute all perimeter analytics from provided event records.

        Args:
            records: List of validated EventRecord instances.

        Returns:
            Fully populated AnalyticsResult.
        """
        start_time = time.perf_counter()

        global_metrics = self._compute_global_metrics(records)
        event_type_metrics = self._compute_event_type_metrics(records)
        severity_metrics = self._compute_severity_metrics(records, global_metrics.total_events)
        zone_metrics = self._compute_zone_metrics(records)
        dwell_analytics = self._compute_dwell_analytics(records)
        occupancy_analytics = self._compute_occupancy_analytics(records)
        time_analytics = self._compute_time_analytics(records)
        consistency = self._validate_consistency(
            records,
            global_metrics,
            event_type_metrics,
            severity_metrics,
            zone_metrics,
        )

        elapsed_sec = time.perf_counter() - start_time
        elapsed_ms = elapsed_sec * 1000.0
        n_records = len(records)
        rps = (n_records / elapsed_sec) if elapsed_sec > 0 else 0.0

        performance = PerformanceMetric(
            records_processed=n_records,
            processing_time_ms=round(elapsed_ms, 3),
            records_per_second=round(rps, 1),
        )

        return AnalyticsResult(
            global_metrics=global_metrics,
            event_type_metrics=event_type_metrics,
            severity_metrics=severity_metrics,
            zone_metrics=zone_metrics,
            dwell_analytics=dwell_analytics,
            occupancy_analytics=occupancy_analytics,
            time_analytics=time_analytics,
            consistency=consistency,
            performance=performance,
        )

    def _compute_global_metrics(self, records: List[EventRecord]) -> GlobalMetrics:
        """Calculate global system metrics."""
        unique_tracks: Set[int] = set()
        alerts = 0
        snapshots = 0
        entries = 0
        exits = 0
        dwell_alerts = 0
        count_alerts = 0

        for r in records:
            if r.track_id is not None:
                unique_tracks.add(r.track_id)
            if r.alert_triggered:
                alerts += 1
            if r.snapshot_requested:
                snapshots += 1

            etype = r.event_type.upper()
            if etype == "OBJECT_ENTERED_ZONE":
                entries += 1
            elif etype == "OBJECT_LEFT_ZONE":
                exits += 1
            elif etype == "OBJECT_PRESENT_TOO_LONG":
                dwell_alerts += 1
            elif etype == "OBJECT_COUNT_THRESHOLD":
                count_alerts += 1

        return GlobalMetrics(
            total_events=len(records),
            unique_track_ids=len(unique_tracks),
            total_alerts=alerts,
            total_snapshots=snapshots,
            total_entries=entries,
            total_exits=exits,
            total_dwell_alerts=dwell_alerts,
            total_count_threshold_events=count_alerts,
        )

    def _compute_event_type_metrics(self, records: List[EventRecord]) -> Dict[str, EventTypeMetric]:
        """Calculate metrics grouped by event type."""
        grouped: Dict[str, Dict[str, Any]] = {}
        for r in records:
            etype = r.event_type
            if etype not in grouped:
                grouped[etype] = {
                    "count": 0,
                    "alert_count": 0,
                    "snapshot_count": 0,
                    "conf_sum": 0.0,
                }
            g = grouped[etype]
            g["count"] += 1
            if r.alert_triggered:
                g["alert_count"] += 1
            if r.snapshot_requested:
                g["snapshot_count"] += 1
            g["conf_sum"] += r.confidence

        res: Dict[str, EventTypeMetric] = {}
        for etype, g in grouped.items():
            avg_conf = (g["conf_sum"] / g["count"]) if g["count"] > 0 else 0.0
            res[etype] = EventTypeMetric(
                event_type=etype,
                count=g["count"],
                alert_count=g["alert_count"],
                snapshot_count=g["snapshot_count"],
                average_confidence=round(avg_conf, 4),
            )
        return res

    def _compute_severity_metrics(
        self, records: List[EventRecord], total_events: int
    ) -> Dict[str, SeverityMetric]:
        """Calculate metrics grouped by severity (LOW, MEDIUM, HIGH)."""
        standard_severities = ["LOW", "MEDIUM", "HIGH"]
        grouped: Dict[str, Dict[str, int]] = {
            s: {"count": 0, "alert_count": 0} for s in standard_severities
        }

        for r in records:
            sev = r.severity.upper() if r.severity else "LOW"
            if sev not in grouped:
                grouped[sev] = {"count": 0, "alert_count": 0}
            grouped[sev]["count"] += 1
            if r.alert_triggered:
                grouped[sev]["alert_count"] += 1

        res: Dict[str, SeverityMetric] = {}
        for sev, data in grouped.items():
            pct = (data["count"] / total_events * 100.0) if total_events > 0 else 0.0
            res[sev] = SeverityMetric(
                severity=sev,
                event_count=data["count"],
                alert_count=data["alert_count"],
                percentage=round(pct, 2),
            )
        return res

    def _compute_zone_metrics(self, records: List[EventRecord]) -> Dict[str, ZoneMetric]:
        """Calculate per-zone analytics."""
        zone_data: Dict[str, Dict[str, Any]] = {}

        # Prepopulate known zones if configured
        for kz in self.known_zones:
            zid = kz.get("id")
            if zid and zid not in zone_data:
                zone_data[zid] = {
                    "name": kz.get("name", zid),
                    "total": 0,
                    "entries": 0,
                    "exits": 0,
                    "dwell_alerts": 0,
                    "count_alerts": 0,
                    "tracks": set(),
                    "dwells": [],
                    "alert_count": 0,
                    "snapshot_count": 0,
                }

        for r in records:
            zid = r.zone_id or "unassigned"
            if zid not in zone_data:
                zone_data[zid] = {
                    "name": r.zone_name or zid,
                    "total": 0,
                    "entries": 0,
                    "exits": 0,
                    "dwell_alerts": 0,
                    "count_alerts": 0,
                    "tracks": set(),
                    "dwells": [],
                    "alert_count": 0,
                    "snapshot_count": 0,
                }

            zd = zone_data[zid]
            if r.zone_name and not zd["name"]:
                zd["name"] = r.zone_name

            zd["total"] += 1
            if r.alert_triggered:
                zd["alert_count"] += 1
            if r.snapshot_requested:
                zd["snapshot_count"] += 1

            if r.track_id is not None:
                zd["tracks"].add(r.track_id)

            etype = r.event_type.upper()
            if etype == "OBJECT_ENTERED_ZONE":
                zd["entries"] += 1
            elif etype == "OBJECT_LEFT_ZONE":
                zd["exits"] += 1
            elif etype == "OBJECT_PRESENT_TOO_LONG":
                zd["dwell_alerts"] += 1
            elif etype == "OBJECT_COUNT_THRESHOLD":
                zd["count_alerts"] += 1

            if r.dwell_duration_seconds is not None:
                zd["dwells"].append(r.dwell_duration_seconds)

        res: Dict[str, ZoneMetric] = {}
        for zid, d in zone_data.items():
            dwells = d["dwells"]
            avg_dwell = round(sum(dwells) / len(dwells), 2) if dwells else None
            max_dwell = round(max(dwells), 2) if dwells else None

            res[zid] = ZoneMetric(
                zone_id=zid,
                zone_name=d["name"],
                total_events=d["total"],
                entries=d["entries"],
                exits=d["exits"],
                dwell_alerts=d["dwell_alerts"],
                count_threshold_events=d["count_alerts"],
                unique_tracks=len(d["tracks"]),
                average_dwell_duration=avg_dwell,
                maximum_dwell_duration=max_dwell,
                alert_count=d["alert_count"],
                snapshot_count=d["snapshot_count"],
            )
        return res

    def _compute_dwell_analytics(self, records: List[EventRecord]) -> DwellAnalytics:
        """Calculate system-wide dwell duration metrics."""
        dwells: List[float] = []
        dwell_events = 0

        for r in records:
            if r.dwell_duration_seconds is not None:
                dwells.append(r.dwell_duration_seconds)
            if r.event_type.upper() == "OBJECT_PRESENT_TOO_LONG":
                dwell_events += 1

        if not dwells:
            return DwellAnalytics(dwell_threshold_events=dwell_events)

        return DwellAnalytics(
            average_dwell_duration=round(sum(dwells) / len(dwells), 2),
            maximum_dwell_duration=round(max(dwells), 2),
            minimum_dwell_duration=round(min(dwells), 2),
            dwell_threshold_events=dwell_events,
        )

    def _compute_occupancy_analytics(self, records: List[EventRecord]) -> OccupancyAnalytics:
        """Calculate system-wide occupancy statistics."""
        occupancies: List[int] = []
        count_events = 0

        for r in records:
            if r.occupancy_count is not None:
                occupancies.append(r.occupancy_count)
            if r.event_type.upper() == "OBJECT_COUNT_THRESHOLD":
                count_events += 1

        if not occupancies:
            return OccupancyAnalytics(count_threshold_events=count_events)

        return OccupancyAnalytics(
            maximum_occupancy=max(occupancies),
            average_occupancy=round(sum(occupancies) / len(occupancies), 2),
            count_threshold_events=count_events,
        )

    def _compute_time_analytics(self, records: List[EventRecord]) -> TimeAnalytics:
        """Calculate temporal event metrics handling numeric or ISO timestamps."""
        if not records:
            return TimeAnalytics(timestamp_mode="empty")

        # Detect timestamp mode
        numeric_count = sum(1 for r in records if r.is_numeric_timestamp)
        is_numeric = numeric_count >= (len(records) * 0.8)

        if is_numeric:
            return self._compute_numeric_timeline(records)
        else:
            return self._compute_iso_timeline(records)

    def _compute_numeric_timeline(self, records: List[EventRecord]) -> TimeAnalytics:
        """Bin events into relative numeric time buckets."""
        times = [r.numeric_timestamp for r in records if r.numeric_timestamp is not None]
        if not times:
            return TimeAnalytics(timestamp_mode="numeric")

        min_t = min(times)
        max_t = max(times)
        interval = self.timeline_interval_seconds

        # Create buckets
        bins: List[Dict[str, Any]] = []
        current = 0.0
        end_bound = max_t + interval

        while current < end_bound:
            next_t = current + interval
            bins.append({
                "window_start": round(current, 1),
                "window_end": round(next_t, 1),
                "label": f"{current:.1f}s - {next_t:.1f}s",
                "event_count": 0,
                "alert_count": 0,
                "snapshot_count": 0,
            })
            current = next_t

        events_by_minute: Dict[str, int] = {}

        for r in records:
            t = r.numeric_timestamp
            if t is None:
                continue

            minute_key = f"Minute {int(t // 60)}"
            events_by_minute[minute_key] = events_by_minute.get(minute_key, 0) + 1

            # Find matching bin
            bin_idx = int(t // interval)
            if 0 <= bin_idx < len(bins):
                b = bins[bin_idx]
                b["event_count"] += 1
                if r.alert_triggered:
                    b["alert_count"] += 1
                if r.snapshot_requested:
                    b["snapshot_count"] += 1

        # Filter out trailing empty bins if beyond max_t
        active_bins = [b for b in bins if b["window_start"] <= max_t or b["event_count"] > 0]

        return TimeAnalytics(
            timestamp_mode="numeric",
            timeline_interval_seconds=interval,
            timeline=active_bins,
            events_by_hour={},
            events_by_minute=events_by_minute,
        )

    def _compute_iso_timeline(self, records: List[EventRecord]) -> TimeAnalytics:
        """Bin events into ISO-8601 calendar date/time buckets."""
        events_by_hour: Dict[str, int] = {}
        events_by_minute: Dict[str, int] = {}
        timeline_map: Dict[str, Dict[str, Any]] = {}

        for r in records:
            raw_ts = str(r.timestamp).strip()
            # Try parsing ISO
            dt: Optional[datetime] = None
            try:
                # Handle possible 'Z' or basic formatting
                clean_ts = raw_ts.replace("Z", "+00:00")
                dt = datetime.fromisoformat(clean_ts)
            except Exception:
                try:
                    # Fallback for common space-separated format
                    dt = datetime.strptime(raw_ts[:19], "%Y-%m-%d %H:%M:%S")
                except Exception:
                    dt = None

            if dt:
                hour_key = dt.strftime("%Y-%m-%d %H:00")
                minute_key = dt.strftime("%H:%M")
                bin_key = dt.strftime("%Y-%m-%d %H:%M")
            else:
                hour_key = "unknown"
                minute_key = "unknown"
                bin_key = "unknown"

            events_by_hour[hour_key] = events_by_hour.get(hour_key, 0) + 1
            events_by_minute[minute_key] = events_by_minute.get(minute_key, 0) + 1

            if bin_key not in timeline_map:
                timeline_map[bin_key] = {
                    "label": bin_key,
                    "event_count": 0,
                    "alert_count": 0,
                    "snapshot_count": 0,
                }
            tb = timeline_map[bin_key]
            tb["event_count"] += 1
            if r.alert_triggered:
                tb["alert_count"] += 1
            if r.snapshot_requested:
                tb["snapshot_count"] += 1

        timeline_list = list(timeline_map.values())

        return TimeAnalytics(
            timestamp_mode="iso",
            timeline_interval_seconds=60.0,
            timeline=timeline_list,
            events_by_hour=events_by_hour,
            events_by_minute=events_by_minute,
        )

    def _validate_consistency(
        self,
        records: List[EventRecord],
        global_metrics: GlobalMetrics,
        event_type_metrics: Dict[str, EventTypeMetric],
        severity_metrics: Dict[str, SeverityMetric],
        zone_metrics: Dict[str, ZoneMetric],
    ) -> ConsistencyReport:
        """Perform cross-metric arithmetic and integrity consistency checks."""
        issues: List[str] = []

        total = global_metrics.total_events
        sum_types = sum(m.count for m in event_type_metrics.values())
        if sum_types != total:
            issues.append(f"Event type counts sum ({sum_types}) != total_events ({total})")

        sum_type_alerts = sum(m.alert_count for m in event_type_metrics.values())
        if sum_type_alerts != global_metrics.total_alerts:
            issues.append(f"Event type alert sum ({sum_type_alerts}) != total_alerts ({global_metrics.total_alerts})")

        sum_type_snapshots = sum(m.snapshot_count for m in event_type_metrics.values())
        if sum_type_snapshots != global_metrics.total_snapshots:
            issues.append(f"Event type snapshot sum ({sum_type_snapshots}) != total_snapshots ({global_metrics.total_snapshots})")

        sum_severity_events = sum(m.event_count for m in severity_metrics.values())
        if sum_severity_events != total:
            issues.append(f"Severity counts sum ({sum_severity_events}) != total_events ({total})")

        sum_severity_alerts = sum(m.alert_count for m in severity_metrics.values())
        if sum_severity_alerts != global_metrics.total_alerts:
            issues.append(f"Severity alert sum ({sum_severity_alerts}) != total_alerts ({global_metrics.total_alerts})")

        # Zone total check (all events with zones)
        sum_zone_events = sum(m.total_events for m in zone_metrics.values())
        if sum_zone_events != total:
            issues.append(f"Zone event sum ({sum_zone_events}) != total_events ({total})")

        return ConsistencyReport(
            is_consistent=len(issues) == 0,
            issues=issues,
        )
