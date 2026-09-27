"""Dashboard Runtime State Management.

Maintains transient telemetry, UI metrics, alert buffers, and operational status
in a thread-safe and Streamlit rerun-friendly structure.
"""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
import numpy as np

from src.utils.config_loader import get_project_root


@dataclass
class ZoneStatusItem:
    """Operational status of a monitored perimeter zone."""

    zone_id: str
    zone_name: str
    occupancy_count: int
    active_track_ids: List[int] = field(default_factory=list)
    status: str = "NORMAL"  # "NORMAL", "OCCUPIED", "THRESHOLD EXCEEDED"
    color: tuple = (0, 220, 0)


@dataclass
class DashboardState:
    """Consolidated state container for the monitoring dashboard."""

    # Execution controls
    running: bool = False
    paused: bool = False
    stopped: bool = True
    completed: bool = False

    # Current telemetry
    current_frame: Optional[np.ndarray] = None
    frame_index: int = 0
    fps: float = 0.0
    latency_ms: float = 0.0
    active_track_count: int = 0

    # Running cumulative counters
    total_events: int = 0
    total_alerts: int = 0
    total_snapshots: int = 0

    # Collections
    current_alerts: List[Dict[str, Any]] = field(default_factory=list)
    recent_events: List[Dict[str, Any]] = field(default_factory=list)
    recent_snapshots: List[Dict[str, Any]] = field(default_factory=list)
    zone_status: Dict[str, ZoneStatusItem] = field(default_factory=dict)
    pipeline_errors: List[str] = field(default_factory=list)

    # Professional Alert Center & Notification Lifecycle
    notifications: List[Dict[str, Any]] = field(default_factory=list)
    acknowledged_alert_ids: set = field(default_factory=set)
    sound_enabled: bool = True
    pending_audio_severity: Optional[str] = None
    _seen_notification_keys: set = field(default_factory=set)

    # Source & connection status
    source_type: str = "recorded"
    source_val: str = "recordings/input/sample_perimeter.mp4"
    connection_status: str = "STANDBY"  # "STANDBY", "CONNECTED", "FAILED"

    # Configuration limits
    max_recent_events: int = 50
    max_recent_snapshots: int = 8
    max_notifications: int = 30

    @property
    def unread_notification_count(self) -> int:
        """Count of unacknowledged notifications."""
        return sum(1 for n in self.notifications if not n.get("acknowledged", False))

    def acknowledge_alert(self, alert_id: str) -> None:
        """Acknowledge a specific alert by ID."""
        self.acknowledged_alert_ids.add(alert_id)
        now_str = datetime.now().strftime("%I:%M:%S %p")
        for n in self.notifications:
            if n.get("id") == alert_id:
                n["acknowledged"] = True
                n["ack_time"] = now_str
        for a in self.current_alerts:
            if a.get("id") == alert_id:
                a["acknowledged"] = True
                a["ack_time"] = now_str

    def acknowledge_all(self) -> None:
        """Acknowledge all current alerts and notifications."""
        now_str = datetime.now().strftime("%I:%M:%S %p")
        for n in self.notifications:
            self.acknowledged_alert_ids.add(n["id"])
            n["acknowledged"] = True
            n["ack_time"] = now_str
        for a in self.current_alerts:
            if "id" in a:
                self.acknowledged_alert_ids.add(a["id"])
            a["acknowledged"] = True
            a["ack_time"] = now_str

    def consume_pending_audio(self) -> Optional[str]:
        """Consume pending audio trigger for the current frame."""
        sev = self.pending_audio_severity
        self.pending_audio_severity = None
        return sev if self.sound_enabled else None


    def update_from_pipeline_result(
        self,
        frame_result: Any,
        events_config: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Update dashboard state from a single PipelineFrameResult."""
        self.frame_index = frame_result.frame_idx
        self.fps = frame_result.fps
        self.latency_ms = frame_result.inference_latency_ms
        self.active_track_count = frame_result.active_track_count
        self.current_frame = frame_result.annotated_frame

        # Update Zone Statuses
        crowd_limit = 3
        if events_config:
            crowd_limit = (
                events_config.get("events", {})
                .get("OBJECT_COUNT_THRESHOLD", {})
                .get("count_threshold", 3)
            )

        if hasattr(frame_result, "zone_evaluation") and frame_result.zone_evaluation:
            for zid, occ in frame_result.zone_evaluation.zone_occupancies.items():
                if occ.occupancy_count >= crowd_limit:
                    status_text = "THRESHOLD EXCEEDED"
                elif occ.occupancy_count > 0:
                    status_text = "OCCUPIED"
                else:
                    status_text = "NORMAL"

                self.zone_status[zid] = ZoneStatusItem(
                    zone_id=zid,
                    zone_name=occ.zone_name,
                    occupancy_count=occ.occupancy_count,
                    active_track_ids=list(occ.active_track_ids),
                    status=status_text,
                    color=occ.color,
                )

        # Process new events and alerts
        new_active_alerts = []
        for ad in frame_result.alerts:
            self.total_events += 1
            if ad.alert_triggered:
                self.total_alerts += 1
                alert_id = f"alt_{ad.frame_idx}_{ad.event.event_type}_{ad.event.zone_id}_{ad.event.track_id or 'all'}"
                is_acked = alert_id in self.acknowledged_alert_ids
                now_str = datetime.now().strftime("%I:%M:%S %p")

                alert_dict = {
                    "id": alert_id,
                    "severity": ad.severity,
                    "event_type": ad.event.event_type,
                    "zone_name": ad.event.zone_name or ad.event.zone_id,
                    "zone_id": ad.event.zone_id,
                    "track_id": ad.event.track_id,
                    "timestamp": ad.timestamp,
                    "time_str": now_str,
                    "frame_idx": ad.frame_idx,
                    "message": ad.message,
                    "color": ad.severity_color,
                    "snapshot_path": ad.snapshot_path,
                    "acknowledged": is_acked,
                    "ack_time": None,
                }
                new_active_alerts.append(alert_dict)

                # Add to notifications tray if not seen
                if alert_id not in self._seen_notification_keys:
                    self._seen_notification_keys.add(alert_id)
                    self.notifications.insert(0, dict(alert_dict))
                    if len(self.notifications) > self.max_notifications:
                        self.notifications = self.notifications[: self.max_notifications]

                    # Trigger audio alert if enabled
                    if ad.severity in ("HIGH", "MEDIUM") and self.sound_enabled:
                        self.pending_audio_severity = ad.severity

            if ad.snapshot_requested and ad.snapshot_path:
                self.total_snapshots += 1

            # Event history item
            ev_dict = {
                "timestamp": f"{ad.timestamp:.2f}s" if isinstance(ad.timestamp, (int, float)) else str(ad.timestamp),
                "frame": ad.frame_idx,
                "event_type": ad.event.event_type,
                "severity": ad.severity,
                "track_id": f"#{ad.event.track_id:02d}" if ad.event.track_id is not None else "-",
                "zone": ad.event.zone_name or ad.event.zone_id,
                "confidence": f"{ad.event.confidence:.2f}",
                "alert": "YES" if ad.alert_triggered else "NO",
                "snapshot": "YES" if ad.snapshot_path else "NO",
                "message": ad.message,
            }
            self.recent_events.insert(0, ev_dict)

        # Trim event history
        if len(self.recent_events) > self.max_recent_events:
            self.recent_events = self.recent_events[: self.max_recent_events]

        if new_active_alerts:
            self.current_alerts = new_active_alerts

    def refresh_snapshots(self, snapshot_dir: Optional[Path] = None) -> None:
        """Scan snapshot directory for recent evidence captures."""
        if snapshot_dir is None:
            snapshot_dir = get_project_root() / "outputs" / "snapshots"

        if not snapshot_dir.exists():
            self.recent_snapshots = []
            return

        image_files = sorted(
            snapshot_dir.glob("*.jpg"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )

        snapshots = []
        for p in image_files[: self.max_recent_snapshots]:
            filename = p.name
            mtime = datetime.fromtimestamp(p.stat().st_mtime).strftime("%H:%M:%S")

            # Parse filename pattern: YYYY-MM-DD_HHMMSS_EVENT_track_X_zone_Y_fXXXX_seqZZZ.jpg
            parts = filename.split("_")
            event_type = parts[2] if len(parts) > 2 else "ALERT"
            track_str = "None"
            for i, part in enumerate(parts):
                if part == "track" and i + 1 < len(parts):
                    track_str = parts[i + 1]

            snapshots.append({
                "path": str(p),
                "filename": filename,
                "time": mtime,
                "event_type": event_type,
                "track_id": track_str,
            })

        self.recent_snapshots = snapshots

    def add_error(self, err_msg: str) -> None:
        """Append user-friendly error message to state."""
        self.pipeline_errors.append(err_msg)
        if len(self.pipeline_errors) > 20:
            self.pipeline_errors.pop(0)

    def reset(self) -> None:
        """Reset state for a fresh execution run."""
        self.running = False
        self.paused = False
        self.stopped = True
        self.completed = False
        self.current_frame = None
        self.frame_index = 0
        self.fps = 0.0
        self.latency_ms = 0.0
        self.active_track_count = 0
        self.total_events = 0
        self.total_alerts = 0
        self.total_snapshots = 0
        self.current_alerts.clear()
        self.recent_events.clear()
        self.zone_status.clear()
        self.pipeline_errors.clear()
        self.notifications.clear()
        self.acknowledged_alert_ids.clear()
        self._seen_notification_keys.clear()
        self.pending_audio_severity = None
