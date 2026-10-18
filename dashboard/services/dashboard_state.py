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
    zone_type: str = "transit"  # "restricted" or "transit"
    security_level: str = "NORMAL"  # "HIGH_SECURITY" or "NORMAL"
    max_dwell_seconds: float = 10.0
    max_occupancy: int = 5
    description: str = ""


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

    # Subject Journeys & Entry/Exit Dwell Audit Ledger
    subject_journeys: List[Dict[str, Any]] = field(default_factory=list)
    active_subject_sessions: Dict[Any, Dict[str, Any]] = field(default_factory=dict)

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

    # Multi-Camera Wall & Tactical Focus (Task 13)
    selected_camera_id: str = "cam-01"
    camera_wall_mode: str = "2x2"  # "1-up", "2x2", "3x3"
    alarm_to_focus_enabled: bool = True
    active_focus_camera_id: Optional[str] = None
    camera_frames: Dict[str, np.ndarray] = field(default_factory=dict)
    camera_telemetry: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    overlay_toggles: Dict[str, bool] = field(
        default_factory=lambda: {
            "bboxes": True,
            "vectors": True,
            "zones": True,
            "tripwires": True,
            "labels": True,
            "hud": True,
        }
    )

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
                is_restricted = "restricted" in zid.lower() or "restricted" in occ.zone_name.lower()
                z_type = "restricted" if is_restricted else "transit"
                sec_level = "HIGH_SECURITY" if is_restricted else "NORMAL"
                max_dwell = 5.0 if is_restricted else 15.0
                cap_limit = 3 if is_restricted else 5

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
                    zone_type=z_type,
                    security_level=sec_level,
                    max_dwell_seconds=max_dwell,
                    max_occupancy=cap_limit,
                    description="High security perimeter - zero unauthorized dwell" if is_restricted else "General perimeter transit walkway",
                )

        # -------------------------------------------------------------
        # Subject Journey & Entry/Exit Dwell Audit Tracking
        # -------------------------------------------------------------
        now_clock = datetime.now().strftime("%I:%M:%S %p")
        curr_time = float(getattr(frame_result, "timestamp", getattr(frame_result, "frame_idx", 0) / 30.0))
        curr_frame = int(getattr(frame_result, "frame_idx", 0))
        events_list = getattr(frame_result, "events", [])

        # 1. Process explicit events for entry / exit / loitering
        for ev in events_list:
            tid = ev.track_id
            zid = ev.zone_id
            if tid is None or not zid:
                continue

            key = (tid, zid)
            is_restr = "restricted" in zid.lower() or "restricted" in (ev.zone_name or "").lower()
            limit = 5.0 if is_restr else 15.0

            if ev.event_type == "OBJECT_ENTERED_ZONE":
                if key not in self.active_subject_sessions:
                    sess = {
                        "id": f"sess_{tid}_{zid}_{curr_frame}",
                        "track_id": tid,
                        "person_label": f"Person #{tid:02d}",
                        "zone_id": zid,
                        "zone_name": ev.zone_name or zid,
                        "is_restricted": is_restr,
                        "zone_type": "RESTRICTED" if is_restr else "TRANSIT",
                        "entry_clock": now_clock,
                        "entry_stream": f"{curr_time:.1f}s",
                        "entry_timestamp": curr_time,
                        "entry_frame": curr_frame,
                        "exit_clock": "Active (Inside)",
                        "exit_stream": "-",
                        "exit_timestamp": None,
                        "exit_frame": None,
                        "dwell_seconds": 0.0,
                        "dwell_limit": limit,
                        "dwell_exceeded": False,
                        "status": "⚠️ INSIDE RESTRICTED" if is_restr else "🟢 IN TRANSIT",
                        "snapshot_path": None,
                        "active": True,
                    }
                    self.active_subject_sessions[key] = sess
                    self.subject_journeys.insert(0, sess)

            elif ev.event_type == "OBJECT_PRESENT_TOO_LONG":
                if key in self.active_subject_sessions:
                    sess = self.active_subject_sessions[key]
                    dwell_sec = float(ev.details.get("dwell_duration_seconds", limit))
                    sess["dwell_exceeded"] = True
                    sess["dwell_seconds"] = round(dwell_sec, 1)
                    sess["status"] = "🔴 VIOLATION - LOITERING"

            elif ev.event_type == "OBJECT_LEFT_ZONE":
                if key in self.active_subject_sessions:
                    sess = self.active_subject_sessions.pop(key)
                    total_dwell = float(ev.details.get("total_dwell_seconds", 0.0))
                    sess["exit_clock"] = now_clock
                    sess["exit_stream"] = f"{curr_time:.1f}s"
                    sess["exit_timestamp"] = curr_time
                    sess["exit_frame"] = curr_frame
                    sess["dwell_seconds"] = round(total_dwell, 1)
                    sess["active"] = False
                    if sess["dwell_exceeded"] or (total_dwell >= sess["dwell_limit"]):
                        sess["dwell_exceeded"] = True
                        sess["status"] = "🔴 EXITED (BREACH RECORDED)"
                    else:
                        sess["status"] = "COMPLETED (EXITED)"

        # 2. Maintain active presence for all current occupants
        if hasattr(frame_result, "zone_evaluation") and frame_result.zone_evaluation:
            for zid, occ in frame_result.zone_evaluation.zone_occupancies.items():
                is_restr = "restricted" in zid.lower() or "restricted" in occ.zone_name.lower()
                limit = 5.0 if is_restr else 15.0

                for tid in occ.active_track_ids:
                    key = (tid, zid)
                    if key not in self.active_subject_sessions:
                        sess = {
                            "id": f"sess_{tid}_{zid}_{curr_frame}",
                            "track_id": tid,
                            "person_label": f"Person #{tid:02d}",
                            "zone_id": zid,
                            "zone_name": occ.zone_name,
                            "is_restricted": is_restr,
                            "zone_type": "RESTRICTED" if is_restr else "TRANSIT",
                            "entry_clock": now_clock,
                            "entry_stream": f"{curr_time:.1f}s",
                            "entry_timestamp": curr_time,
                            "entry_frame": curr_frame,
                            "exit_clock": "Active (Inside)",
                            "exit_stream": "-",
                            "exit_timestamp": None,
                            "exit_frame": None,
                            "dwell_seconds": 0.0,
                            "dwell_limit": limit,
                            "dwell_exceeded": False,
                            "status": "⚠️ INSIDE RESTRICTED" if is_restr else "🟢 IN TRANSIT",
                            "snapshot_path": None,
                            "active": True,
                        }
                        self.active_subject_sessions[key] = sess
                        self.subject_journeys.insert(0, sess)
                    else:
                        sess = self.active_subject_sessions[key]
                        live_dwell = round(max(0.0, curr_time - sess["entry_timestamp"]), 1)
                        sess["dwell_seconds"] = live_dwell
                        if live_dwell >= sess["dwell_limit"]:
                            sess["dwell_exceeded"] = True
                            sess["status"] = "🔴 VIOLATION - LOITERING"

            # Reconcile any tracks that departed silently without an explicit event
            all_current_in_zones = set()
            for zid, occ in frame_result.zone_evaluation.zone_occupancies.items():
                for tid in occ.active_track_ids:
                    all_current_in_zones.add((tid, zid))

            to_close = [k for k in self.active_subject_sessions.keys() if k not in all_current_in_zones]
            for key in to_close:
                sess = self.active_subject_sessions.pop(key)
                sess["exit_clock"] = now_clock
                sess["exit_stream"] = f"{curr_time:.1f}s"
                sess["exit_timestamp"] = curr_time
                sess["exit_frame"] = curr_frame
                sess["active"] = False
                if sess["dwell_exceeded"] or (sess["dwell_seconds"] >= sess["dwell_limit"]):
                    sess["dwell_exceeded"] = True
                    sess["status"] = "🔴 EXITED (BREACH RECORDED)"
                else:
                    sess["status"] = "COMPLETED (EXITED)"

        if len(self.subject_journeys) > 100:
            self.subject_journeys = self.subject_journeys[:100]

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
        self.subject_journeys.clear()
        self.active_subject_sessions.clear()
        self.pipeline_errors.clear()
        self.notifications.clear()
        self.acknowledged_alert_ids.clear()
        self._seen_notification_keys.clear()
        self.pending_audio_severity = None
