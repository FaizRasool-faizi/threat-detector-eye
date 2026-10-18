"""Alert Engine for filtering events, evaluating tactical threat priorities, triggering notifications, and rendering visual alert banners."""

from dataclasses import dataclass
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional, Tuple, Union
import cv2
import numpy as np

from src.alerts.snapshot_manager import SnapshotManager, SnapshotResult
from src.alerts.video_recorder import EvidenceBundle, RollingVideoBuffer, VideoEvidenceRecorder
from src.analytics.threat_engine import ThreatAssessment, ThreatEngine, ThreatLevel
from src.events.event_engine import PerimeterEvent
from src.utils.config_loader import load_events_config


@dataclass
class AlertDecision:
    """Structured result of an alert evaluation with tactical threat scoring."""

    event: PerimeterEvent
    alert_triggered: bool
    snapshot_requested: bool
    severity: str
    severity_color: Tuple[int, int, int]  # BGR (preserves event.severity color)
    message: str
    snapshot_path: Optional[str] = None
    thumbnail_path: Optional[str] = None
    video_clip_path: Optional[str] = None
    timestamp: float = 0.0
    frame_idx: int = 0
    threat_assessment: Optional[ThreatAssessment] = None
    threat_level: str = "P3"
    threat_score: float = 0.0
    primary_threat_driver: str = ""
    priority_color: Tuple[int, int, int] = (0, 165, 255)
    evidence_bundle: Optional[EvidenceBundle] = None


# Centralized BGR tactical threat and severity color mapping
DEFAULT_SEVERITY_COLORS: Dict[str, Tuple[int, int, int]] = {
    "P0": (0, 0, 255),    # Bright Alert Red (Critical)
    "P1": (0, 69, 255),   # Red-Orange (High)
    "P2": (0, 165, 255),  # Tactical Orange / Amber (Elevated)
    "P3": (0, 215, 255),  # Gold / Yellow (Warning)
    "P4": (255, 191, 0),  # Steel Blue / Cyan (Info)
    "HIGH": (0, 0, 255),
    "MEDIUM": (0, 165, 255),
    "LOW": (255, 191, 0),
}


class AlertEngine:
    """Consumes PerimeterEvents to generate prioritized alert decisions and manage evidence capture."""

    def __init__(
        self,
        config: Optional[Dict[str, Any]] = None,
        snapshot_manager: Optional[SnapshotManager] = None,
        threat_engine: Optional[ThreatEngine] = None,
        video_recorder: Optional[VideoEvidenceRecorder] = None,
        video_buffer: Optional[RollingVideoBuffer] = None,
    ) -> None:
        """Initialize AlertEngine with rules, threat matrix, snapshot manager, and video vault.

        Args:
            config: Parsed configuration dictionary from events.yaml.
            snapshot_manager: Optional SnapshotManager instance for dual-image capture.
            threat_engine: Optional ThreatEngine instance for dynamic threat prioritization.
            video_recorder: Optional VideoEvidenceRecorder for MP4 clip evidence capture.
            video_buffer: Optional RollingVideoBuffer providing pre/post-breach frames.
        """
        self.config = config or {}
        self.alerts_cfg = self.config.get("alerts", {})
        self.enabled = bool(self.alerts_cfg.get("enabled", True))
        self.event_rules = self.config.get("events", {})

        # Load severity and priority colors
        raw_colors = self.alerts_cfg.get("severity_colors", {})
        self.severity_colors: Dict[str, Tuple[int, int, int]] = {}
        for sev, default_col in DEFAULT_SEVERITY_COLORS.items():
            if sev in raw_colors and isinstance(raw_colors[sev], (list, tuple)):
                self.severity_colors[sev] = tuple(raw_colors[sev])
            else:
                self.severity_colors[sev] = default_col

        self.snapshot_manager = snapshot_manager
        self.threat_engine = threat_engine or ThreatEngine()
        self.video_recorder = video_recorder
        self.video_buffer = video_buffer
        self.audio_enabled = bool(self.alerts_cfg.get("audio", {}).get("enabled", False))

    @classmethod
    def from_config(
        cls,
        config_path: Union[str, Path] = "configs/events.yaml",
        snapshot_manager: Optional[SnapshotManager] = None,
        video_recorder: Optional[VideoEvidenceRecorder] = None,
        video_buffer: Optional[RollingVideoBuffer] = None,
    ) -> "AlertEngine":
        """Instantiate AlertEngine and evidence managers from events.yaml."""
        cfg = load_events_config(config_path)
        if snapshot_manager is None:
            snapshot_manager = SnapshotManager.from_config(config_path)
        if video_recorder is None:
            vault_cfg = cfg.get("alerts", {}).get("evidence_vault", {})
            if vault_cfg.get("enabled", True):
                video_recorder = VideoEvidenceRecorder.from_config(config_path)
        return cls(
            config=cfg,
            snapshot_manager=snapshot_manager,
            video_recorder=video_recorder,
            video_buffer=video_buffer,
        )

    def _generate_message(self, event: PerimeterEvent) -> str:
        """Generate a concise, human-readable alert message including vehicle color, plate, or weapon type."""
        cls_clean = (event.object_class or "person").lower()
        plate = event.details.get("license_plate")
        color = event.details.get("vehicle_color")
        is_vehicle = cls_clean in ("car", "truck", "bus", "motorcycle", "vehicle")
        is_weapon = cls_clean in ("gun", "firearm", "rifle", "pistol", "knife", "blade", "weapon")

        if is_weapon:
            obj_name = f"LETHAL WEAPON ({cls_clean.upper()})"
        elif is_vehicle:
            color_str = f"{color.upper()} " if color and color != "unknown" else ""
            plate_str = f" [Plate: {plate}]" if plate else ""
            tid_str = f" #{event.track_id}" if event.track_id is not None else ""
            obj_name = f"Vehicle {color_str}{cls_clean.upper()}{tid_str}{plate_str}"
        elif event.track_id is not None:
            obj_name = f"Person (Track {event.track_id:02d})"
        else:
            obj_name = event.object_class.capitalize()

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
        elif etype == "APPROACH_VELOCITY_CRITICAL":
            spd = event.details.get("speed_px_per_sec", 0.0)
            return f"{obj_name} sprinting toward boundary ({spd:.0f} px/s)"
        elif etype == "PERIMETER_RECON_PACING":
            flips = event.details.get("pacing_reversals", 0)
            return f"{obj_name} pacing boundary fence ({flips} direction reversals)"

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
        motion_profile: Optional[Any] = None,
        zone_tier: Optional[str] = None,
    ) -> AlertDecision:
        """Evaluate a PerimeterEvent through the threat prioritization matrix and generate an AlertDecision."""
        # 1. Compute Multi-Factor Threat Assessment
        dwell_sec = float(event.details.get("dwell_duration_seconds", 0.0))
        max_dwell = float(event.details.get("threshold_seconds", 15.0))
        is_tw = "TRIPWIRE" in event.event_type.upper()

        assessment = self.threat_engine.evaluate(
            event_type=event.event_type,
            zone_tier=zone_tier or event.details.get("tier"),
            dwell_seconds=dwell_sec,
            max_dwell_seconds=max_dwell,
            motion_profile=motion_profile,
            object_class=event.object_class,
            is_authorized=event.details.get("is_authorized", True),
            is_off_hours=event.details.get("is_off_hours", False),
            is_tripwire_breach=is_tw,
            track_id=event.track_id,
            timestamp=event.timestamp,
        )

        # Inject threat score into event details
        event.details["threat_level"] = assessment.level.value
        event.details["threat_score"] = assessment.score
        event.details["primary_threat_driver"] = assessment.primary_threat_driver
        event.details["tactical_recommendation"] = assessment.tactical_recommendation

        # Color based on tactical priority tier and legacy severity
        priority_str = assessment.level.value
        severity_color = self.severity_colors.get(event.severity, (0, 165, 255))
        priority_color = self.severity_colors.get(priority_str, severity_color)

        if not self.enabled:
            return AlertDecision(
                event=event,
                alert_triggered=False,
                snapshot_requested=False,
                severity=event.severity,
                severity_color=severity_color,
                message=self._generate_message(event),
                timestamp=event.timestamp,
                frame_idx=event.frame_idx,
                threat_assessment=assessment,
                threat_level=priority_str,
                threat_score=assessment.score,
                primary_threat_driver=assessment.primary_threat_driver,
                priority_color=priority_color,
            )

        # Lookup rule in events configuration
        rule = self.event_rules.get(event.event_type, {})
        trigger_alert = bool(rule.get("trigger_alert", True))
        capture_snapshot = bool(rule.get("capture_snapshot", False))

        message = self._generate_message(event)

        snapshot_path: Optional[str] = None
        thumbnail_path: Optional[str] = None
        video_clip_path: Optional[str] = None

        # Dual-image evidence capture (full-frame scene + cropped intruder portrait)
        if capture_snapshot and self.snapshot_manager is not None and frame is not None:
            snap_res: SnapshotResult = self.snapshot_manager.save_snapshot(
                frame,
                event,
                bbox=event.details.get("box") or event.details.get("bbox"),
            )
            if snap_res.success:
                snapshot_path = snap_res.filepath
                thumbnail_path = snap_res.thumbnail_path
                event.details["snapshot_path"] = snapshot_path
                if thumbnail_path:
                    event.details["thumbnail_path"] = thumbnail_path

        # Video evidence clip extraction if alert is triggered or explicitly configured
        record_clip_rule = bool(rule.get("record_clip", False))
        should_record_clip = (record_clip_rule or trigger_alert) and (
            self.video_recorder is not None and self.video_recorder.enabled
        )
        if should_record_clip and self.video_buffer is not None and len(self.video_buffer) > 0:
            clip_dest = self.video_recorder.record_from_buffer(
                event=event,
                buffer=self.video_buffer,
                total_duration=5.0,
                async_mode=True,
            )
            if clip_dest:
                video_clip_path = clip_dest
                event.details["video_clip_path"] = video_clip_path

        if trigger_alert:
            self._play_audio_alert()

        # Forensic evidence bundle packaging
        evidence_bundle: Optional[EvidenceBundle] = None
        if snapshot_path or thumbnail_path or video_clip_path:
            evidence_bundle = EvidenceBundle(
                incident_id=f"inc_{int(event.timestamp)}_{event.frame_idx}_{event.track_id or 0}",
                event_type=event.event_type,
                timestamp=event.timestamp,
                snapshot_path=snapshot_path,
                thumbnail_path=thumbnail_path,
                video_clip_path=video_clip_path,
                status="COMPLETED",
                details=dict(event.details),
            )

        return AlertDecision(
            event=event,
            alert_triggered=trigger_alert,
            snapshot_requested=capture_snapshot,
            severity=event.severity,
            severity_color=severity_color,
            message=message,
            snapshot_path=snapshot_path,
            thumbnail_path=thumbnail_path,
            video_clip_path=video_clip_path,
            timestamp=event.timestamp,
            frame_idx=event.frame_idx,
            threat_assessment=assessment,
            threat_level=priority_str,
            threat_score=assessment.score,
            primary_threat_driver=assessment.primary_threat_driver,
            priority_color=priority_color,
            evidence_bundle=evidence_bundle,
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
        """Render non-destructive visual alert banner cards with tactical priority indicators."""
        if frame is None or frame.size == 0:
            return frame

        active_alerts = [ad for ad in alert_decisions if ad.alert_triggered]
        if not active_alerts:
            return frame

        annotated = frame.copy()
        h, w = annotated.shape[:2]

        # Display up to max_display alerts stacked at the top-right
        banner_w = min(440, int(w * 0.60))
        banner_h = 52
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
            annotated = cv2.addWeighted(card_overlay, 0.78, annotated, 0.22, 0)

            # Left vertical priority indicator strip
            col = decision.severity_color
            cv2.rectangle(annotated, (start_x, y1), (start_x + 8, y2), col, -1)
            cv2.rectangle(annotated, (start_x, y1), (start_x + banner_w, y2), col, 1)

            # Tactical Priority Badge: [P0: 95] or [P1: 78]
            badge = f"[{decision.threat_level}: {int(round(decision.threat_score))}]"
            cv2.putText(
                annotated,
                badge,
                (start_x + 16, y1 + 18),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.50,
                col,
                2,
                cv2.LINE_AA,
            )

            # Driver tag
            driver = decision.primary_threat_driver
            if len(driver) > 28:
                driver = driver[:26] + "..."
            cv2.putText(
                annotated,
                driver,
                (start_x + 95, y1 + 18),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.40,
                (180, 180, 180),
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
                (start_x + 16, y1 + 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.44,
                (240, 240, 240),
                1,
                cv2.LINE_AA,
            )

        return annotated
