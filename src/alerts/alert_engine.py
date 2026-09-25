"""Alert Engine for filtering events, triggering notifications, and rendering visual alert banners."""

from dataclasses import dataclass
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional, Tuple, Union
import cv2
import numpy as np

from src.alerts.snapshot_manager import SnapshotManager, SnapshotResult
from src.events.event_engine import PerimeterEvent
from src.utils.config_loader import load_events_config


@dataclass
class AlertDecision:
    """Structured result of an alert evaluation."""

    event: PerimeterEvent
    alert_triggered: bool
    snapshot_requested: bool
    severity: str
    severity_color: Tuple[int, int, int]  # BGR
    message: str
    snapshot_path: Optional[str] = None
    timestamp: float = 0.0
    frame_idx: int = 0


# Default centralized BGR severity color mapping
DEFAULT_SEVERITY_COLORS: Dict[str, Tuple[int, int, int]] = {
    "HIGH": (0, 0, 255),  # Red
    "MEDIUM": (0, 165, 255),  # Orange
    "LOW": (255, 191, 0),  # Deep Sky Blue
}


class AlertEngine:
    """Consumes PerimeterEvents to generate visual alert decisions and manage snapshot dispatch."""

    def __init__(
        self,
        config: Optional[Dict[str, Any]] = None,
        snapshot_manager: Optional[SnapshotManager] = None,
    ) -> None:
        """Initialize AlertEngine with rules and snapshot manager.

        Args:
            config: Parsed configuration dictionary from events.yaml.
            snapshot_manager: Optional SnapshotManager instance for evidence capture.
        """
        self.config = config or {}
        self.alerts_cfg = self.config.get("alerts", {})
        self.enabled = bool(self.alerts_cfg.get("enabled", True))
        self.event_rules = self.config.get("events", {})

        # Load severity colors
        raw_colors = self.alerts_cfg.get("severity_colors", {})
        self.severity_colors: Dict[str, Tuple[int, int, int]] = {}
        for sev, default_col in DEFAULT_SEVERITY_COLORS.items():
            if sev in raw_colors and isinstance(raw_colors[sev], (list, tuple)):
                self.severity_colors[sev] = tuple(raw_colors[sev])
            else:
                self.severity_colors[sev] = default_col

        self.snapshot_manager = snapshot_manager
        self.audio_enabled = bool(self.alerts_cfg.get("audio", {}).get("enabled", False))

    @classmethod
    def from_config(
        cls,
        config_path: Union[str, Path] = "configs/events.yaml",
        snapshot_manager: Optional[SnapshotManager] = None,
    ) -> "AlertEngine":
        """Instantiate AlertEngine and SnapshotManager from events.yaml."""
        cfg = load_events_config(config_path)
        if snapshot_manager is None:
            snapshot_manager = SnapshotManager.from_config(config_path)
        return cls(config=cfg, snapshot_manager=snapshot_manager)

    def _generate_message(self, event: PerimeterEvent) -> str:
        """Generate a concise, human-readable, non-identifying alert message."""
        obj_name = (
            f"Person (Track {event.track_id:02d})"
            if event.track_id is not None
            else event.object_class.capitalize()
        )
        zone_str = f"in {event.zone_name}" if event.zone_name else f"in Zone {event.zone_id}"

        etype = event.event_type
        if etype == "OBJECT_ENTERED_ZONE":
            return f"{obj_name} entered {event.zone_name}"
        elif etype == "OBJECT_LEFT_ZONE":
            dwell = event.details.get("total_dwell_seconds")
            dwell_str = f" (Dwell: {dwell:.1f}s)" if dwell is not None else ""
            return f"{obj_name} left {event.zone_name}{dwell_str}"
        elif etype == "OBJECT_PRESENT_TOO_LONG":
            dwell = event.details.get("dwell_duration_seconds", 0.0)
            thresh = event.details.get("threshold_seconds", 0.0)
            return f"{obj_name} present too long {zone_str} ({dwell:.1f}s >= {thresh:.1f}s)"
        elif etype == "OBJECT_COUNT_THRESHOLD":
            count = event.details.get("occupancy_count", 0)
            limit = event.details.get("zone_count_limit", 0)
            return f"Occupancy threshold exceeded {zone_str} ({count} occupants >= limit {limit})"

        return f"{event.event_type} {zone_str}"

    def _play_audio_alert(self) -> None:
        """Trigger an optional non-blocking system audio beep if enabled."""
        if not self.audio_enabled:
            return

        def _beep_worker():
            try:
                import winsound

                winsound.Beep(1000, 150)
            except Exception:
                pass

        threading.Thread(target=_beep_worker, daemon=True).start()

    def process_event(
        self,
        event: PerimeterEvent,
        frame: Optional[np.ndarray] = None,
    ) -> AlertDecision:
        """Evaluate a single PerimeterEvent and generate an AlertDecision."""
        if not self.enabled:
            return AlertDecision(
                event=event,
                alert_triggered=False,
                snapshot_requested=False,
                severity=event.severity,
                severity_color=self.severity_colors.get(event.severity, (0, 255, 0)),
                message=self._generate_message(event),
                timestamp=event.timestamp,
                frame_idx=event.frame_idx,
            )

        # Lookup rule in events configuration
        rule = self.event_rules.get(event.event_type, {})
        trigger_alert = bool(rule.get("trigger_alert", True))
        capture_snapshot = bool(rule.get("capture_snapshot", False))

        severity = event.severity.upper()
        severity_color = self.severity_colors.get(severity, (0, 165, 255))
        message = self._generate_message(event)

        snapshot_path: Optional[str] = None
        if capture_snapshot and self.snapshot_manager is not None and frame is not None:
            snap_res: SnapshotResult = self.snapshot_manager.save_snapshot(frame, event)
            if snap_res.success:
                snapshot_path = snap_res.filepath
                event.details["snapshot_path"] = snapshot_path

        if trigger_alert:
            self._play_audio_alert()

        return AlertDecision(
            event=event,
            alert_triggered=trigger_alert,
            snapshot_requested=capture_snapshot,
            severity=severity,
            severity_color=severity_color,
            message=message,
            snapshot_path=snapshot_path,
            timestamp=event.timestamp,
            frame_idx=event.frame_idx,
        )

    def process_events(
        self,
        events: List[PerimeterEvent],
        frame: Optional[np.ndarray] = None,
    ) -> List[AlertDecision]:
        """Process a list of PerimeterEvents and return structured AlertDecisions."""
        return [self.process_event(ev, frame=frame) for ev in events]

    def render_alerts(
        self,
        frame: np.ndarray,
        alert_decisions: List[AlertDecision],
        max_display: int = 3,
    ) -> np.ndarray:
        """Render non-destructive visual alert banner cards onto a copy of the frame."""
        if frame is None or frame.size == 0:
            return frame

        active_alerts = [ad for ad in alert_decisions if ad.alert_triggered]
        if not active_alerts:
            return frame

        annotated = frame.copy()
        h, w = annotated.shape[:2]

        # Display up to max_display alerts stacked at the top-right
        banner_w = min(420, int(w * 0.55))
        banner_h = 48
        start_x = w - banner_w - 15
        start_y = 15

        for i, decision in enumerate(active_alerts[:max_display]):
            y1 = start_y + (i * (banner_h + 8))
            y2 = y1 + banner_h

            if y2 > h - 10:
                break

            # Semi-transparent dark background card
            card_overlay = annotated.copy()
            cv2.rectangle(card_overlay, (start_x, y1), (start_x + banner_w, y2), (20, 20, 20), -1)
            annotated = cv2.addWeighted(card_overlay, 0.75, annotated, 0.25, 0)

            # Left vertical severity color indicator strip
            col = decision.severity_color
            cv2.rectangle(annotated, (start_x, y1), (start_x + 8, y2), col, -1)
            cv2.rectangle(annotated, (start_x, y1), (start_x + banner_w, y2), col, 1)

            # Severity badge text
            badge = f"[{decision.severity}]"
            cv2.putText(
                annotated,
                badge,
                (start_x + 16, y1 + 18),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.48,
                col,
                1,
                cv2.LINE_AA,
            )

            # Alert message text
            msg = decision.message
            if len(msg) > 42:
                msg = msg[:39] + "..."
            cv2.putText(
                annotated,
                msg,
                (start_x + 16, y1 + 38),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.44,
                (240, 240, 240),
                1,
                cv2.LINE_AA,
            )

        return annotated
