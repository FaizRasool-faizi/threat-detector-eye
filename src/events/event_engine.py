"""Deterministic Event State Machine for Perimeter Situational Awareness.

Tracks spatial state transitions (entry, exit, dwell time, crowd count thresholds)
with configurable cooldown and deduplication.
"""

from dataclasses import asdict, dataclass, field
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple, Union

from src.tracking.tracker import TrackedObject
from src.utils.config_loader import load_events_config
from src.zones.zone_manager import ZoneEvaluationResult


@dataclass
class PerimeterEvent:
    """Structured, non-identifying perimeter situational awareness event."""

    timestamp: float  # Video stream time (seconds) or epoch timestamp
    frame_idx: int
    event_type: str  # OBJECT_ENTERED_ZONE, OBJECT_LEFT_ZONE, OBJECT_PRESENT_TOO_LONG, OBJECT_COUNT_THRESHOLD
    severity: str  # LOW, MEDIUM, HIGH
    zone_id: str
    zone_name: str
    track_id: Optional[int] = None  # None for zone-level crowd count events
    object_class: str = "person"
    confidence: float = 1.0
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert event dataclass to JSON-serializable dictionary."""
        return asdict(self)


@dataclass
class ObjectZoneState:
    """Internal state machine tracking an object relative to a specific zone."""

    track_id: int
    zone_id: str
    inside: bool = False
    entry_timestamp: float = 0.0
    entry_frame_idx: int = 0
    last_seen_timestamp: float = 0.0
    last_seen_frame_idx: int = 0
    dwell_duration: float = 0.0
    last_dwell_alert_time: float = -1.0
    last_dwell_alert_frame: int = -1
    consecutive_missing_frames: int = 0


@dataclass
class ZoneCrowdState:
    """Internal state tracking zone crowd count transitions and cooldowns."""

    zone_id: str
    over_limit: bool = False
    last_alert_time: float = -1.0
    last_alert_frame: int = -1


class EventEngine:
    """Deterministic, stateful event engine evaluating zone-tracking relationships."""

    def __init__(
        self,
        config: Optional[Dict[str, Any]] = None,
        max_missing_frames_before_exit: int = 15,
    ) -> None:
        """Initialize EventEngine with rule configurations.

        Args:
            config: Parsed events.yaml dictionary.
            max_missing_frames_before_exit: Frames before a missing track inside a zone
                                            is deemed to have exited the perimeter.
        """
        self.config = config or {}
        self.rules = self.config.get("events", {})
        self.max_missing_frames = max_missing_frames_before_exit

        # State storage
        self._object_states: Dict[Tuple[int, str], ObjectZoneState] = {}
        self._crowd_states: Dict[str, ZoneCrowdState] = {}
        self._anomaly_cooldowns: Dict[str, float] = {}

    @classmethod
    def from_config(cls, config_path: Union[str, Path] = "configs/events.yaml") -> "EventEngine":
        """Load EventEngine directly from events.yaml configuration file."""
        cfg = load_events_config(config_path)
        return cls(config=cfg)

    def reset(self) -> None:
        """Clear all tracking states and cooldown timers."""
        self._object_states.clear()
        self._crowd_states.clear()
        self._anomaly_cooldowns.clear()

    def is_event_enabled(self, event_type: str) -> bool:
        """Check if an event type is enabled in the configuration."""
        rule = self.rules.get(event_type, {})
        return bool(rule.get("enabled", True))

    def get_event_severity(self, event_type: str, default: str = "MEDIUM") -> str:
        """Get the configured severity level for an event type."""
        return str(self.rules.get(event_type, {}).get("severity", default))

    def update(
        self,
        zone_evaluation: ZoneEvaluationResult,
        active_tracks: List[TrackedObject],
        timestamp: Optional[float] = None,
        frame_idx: Optional[int] = None,
        motion_profiles: Optional[Dict[int, Any]] = None,
    ) -> List[PerimeterEvent]:
        """Evaluate spatial-temporal transitions and emit perimeter events.

        Args:
            zone_evaluation: ZoneEvaluationResult from ZoneManager.
            active_tracks: List of active TrackedObject instances in current frame.
            timestamp: Deterministic video time in seconds (or wall-clock if None).
            frame_idx: Current frame sequence index.
            motion_profiles: Optional mapping of track_id to TrackMotionProfile from MotionAnalyticsEngine.

        Returns:
            List of emitted PerimeterEvent instances.
        """
        current_time = float(time.time() if timestamp is None else timestamp)
        current_frame = int(zone_evaluation.frame_idx if frame_idx is None else frame_idx)

        events: List[PerimeterEvent] = []

        active_track_map = {t.track_id: t for t in active_tracks}
        active_track_ids = set(active_track_map.keys())

        # -------------------------------------------------------------
        # 1 & 2 & 3: Evaluate Object Transitions (Entry, Exit, Dwell)
        # -------------------------------------------------------------
        all_zones = zone_evaluation.zone_occupancies

        # Check all tracks currently visible
        for track in active_tracks:
            tid = track.track_id
            for zone_id, occ in all_zones.items():
                if not occ.active:
                    continue

                state_key = (tid, zone_id)
                if state_key not in self._object_states:
                    self._object_states[state_key] = ObjectZoneState(track_id=tid, zone_id=zone_id)

                state = self._object_states[state_key]
                state.last_seen_timestamp = current_time
                state.last_seen_frame_idx = current_frame
                state.consecutive_missing_frames = 0

                is_in_zone = zone_evaluation.is_object_in_zone(tid, zone_id)

                if is_in_zone and not state.inside:
                    # TRANSITION: OUTSIDE -> INSIDE
                    state.inside = True
                    state.entry_timestamp = current_time
                    state.entry_frame_idx = current_frame
                    state.dwell_duration = 0.0
                    state.last_dwell_alert_time = -1.0

                    if self.is_event_enabled("OBJECT_ENTERED_ZONE"):
                        events.append(
                            PerimeterEvent(
                                timestamp=current_time,
                                frame_idx=current_frame,
                                event_type="OBJECT_ENTERED_ZONE",
                                severity=self.get_event_severity("OBJECT_ENTERED_ZONE", "MEDIUM"),
                                zone_id=zone_id,
                                zone_name=occ.zone_name,
                                track_id=tid,
                                object_class=track.class_name,
                                confidence=track.confidence,
                                details={
                                    "box": [round(x, 1) for x in track.box],
                                    "bottom_center": [round(x, 1) for x in track.bottom_center],
                                    "entry_frame": current_frame,
                                },
                            )
                        )

                elif not is_in_zone and state.inside:
                    # TRANSITION: INSIDE -> OUTSIDE (Visible in frame, but left zone polygon)
                    state.inside = False
                    total_dwell = current_time - state.entry_timestamp
                    state.dwell_duration = total_dwell

                    if self.is_event_enabled("OBJECT_LEFT_ZONE"):
                        events.append(
                            PerimeterEvent(
                                timestamp=current_time,
                                frame_idx=current_frame,
                                event_type="OBJECT_LEFT_ZONE",
                                severity=self.get_event_severity("OBJECT_LEFT_ZONE", "LOW"),
                                zone_id=zone_id,
                                zone_name=occ.zone_name,
                                track_id=tid,
                                object_class=track.class_name,
                                confidence=track.confidence,
                                details={
                                    "total_dwell_seconds": round(total_dwell, 2),
                                    "exit_frame": current_frame,
                                    "entry_frame": state.entry_frame_idx,
                                },
                            )
                        )

                elif is_in_zone and state.inside:
                    # CONTINUOUS OCCUPANCY: Evaluate Dwell Time
                    dwell_time = current_time - state.entry_timestamp
                    state.dwell_duration = dwell_time

                    dwell_rule = self.rules.get("OBJECT_PRESENT_TOO_LONG", {})
                    if self.is_event_enabled("OBJECT_PRESENT_TOO_LONG"):
                        thresh = float(dwell_rule.get("dwell_threshold_seconds", 5.0))
                        cooldown = float(dwell_rule.get("cooldown_seconds", 5.0))

                        if dwell_time >= thresh:
                            can_alert = (state.last_dwell_alert_time < 0) or (
                                (current_time - state.last_dwell_alert_time) >= cooldown
                            )
                            if can_alert:
                                state.last_dwell_alert_time = current_time
                                state.last_dwell_alert_frame = current_frame

                                events.append(
                                    PerimeterEvent(
                                        timestamp=current_time,
                                        frame_idx=current_frame,
                                        event_type="OBJECT_PRESENT_TOO_LONG",
                                        severity=self.get_event_severity(
                                            "OBJECT_PRESENT_TOO_LONG", "HIGH"
                                        ),
                                        zone_id=zone_id,
                                        zone_name=occ.zone_name,
                                        track_id=tid,
                                        object_class=track.class_name,
                                        confidence=track.confidence,
                                        details={
                                            "dwell_duration_seconds": round(dwell_time, 2),
                                            "threshold_seconds": thresh,
                                            "entry_frame": state.entry_frame_idx,
                                            "current_frame": current_frame,
                                        },
                                    )
                                )

        # -------------------------------------------------------------
        # Evaluate Missing Tracks that were inside a zone
        # -------------------------------------------------------------
        for state_key, state in list(self._object_states.items()):
            tid, zone_id = state_key
            if tid not in active_track_ids:
                if state.inside:
                    state.consecutive_missing_frames += 1
                    if state.consecutive_missing_frames >= self.max_missing_frames:
                        # Deemed to have exited camera/zone perimeter
                        state.inside = False
                        total_dwell = current_time - state.entry_timestamp
                        zone_name = all_zones.get(zone_id).zone_name if zone_id in all_zones else zone_id

                        if self.is_event_enabled("OBJECT_LEFT_ZONE"):
                            events.append(
                                PerimeterEvent(
                                    timestamp=current_time,
                                    frame_idx=current_frame,
                                    event_type="OBJECT_LEFT_ZONE",
                                    severity=self.get_event_severity("OBJECT_LEFT_ZONE", "LOW"),
                                    zone_id=zone_id,
                                    zone_name=zone_name,
                                    track_id=tid,
                                    object_class="person",
                                    confidence=1.0,
                                    details={
                                        "total_dwell_seconds": round(total_dwell, 2),
                                        "exit_frame": current_frame,
                                        "reason": "track_disappeared",
                                    },
                                )
                            )

        # -------------------------------------------------------------
        # 4: Evaluate Zone Crowd Count Thresholds
        # -------------------------------------------------------------
        count_rule = self.rules.get("OBJECT_COUNT_THRESHOLD", {})
        if self.is_event_enabled("OBJECT_COUNT_THRESHOLD"):
            limit = int(count_rule.get("zone_count_limit", 3))
            cooldown = float(count_rule.get("cooldown_seconds", 10.0))

            for zone_id, occ in all_zones.items():
                if not occ.active:
                    continue

                if zone_id not in self._crowd_states:
                    self._crowd_states[zone_id] = ZoneCrowdState(zone_id=zone_id)

                c_state = self._crowd_states[zone_id]
                count = occ.occupancy_count

                if count >= limit:
                    # Threshold reached
                    can_alert = False
                    if not c_state.over_limit:
                        # Initial transition over limit
                        can_alert = True
                        c_state.over_limit = True
                    elif (current_time - c_state.last_alert_time) >= cooldown:
                        # Still over limit, cooldown elapsed
                        can_alert = True

                    if can_alert:
                        c_state.last_alert_time = current_time
                        c_state.last_alert_frame = current_frame

                        events.append(
                            PerimeterEvent(
                                timestamp=current_time,
                                frame_idx=current_frame,
                                event_type="OBJECT_COUNT_THRESHOLD",
                                severity=self.get_event_severity("OBJECT_COUNT_THRESHOLD", "HIGH"),
                                zone_id=zone_id,
                                zone_name=occ.zone_name,
                                track_id=None,
                                object_class="crowd",
                                confidence=1.0,
                                details={
                                    "occupancy_count": count,
                                    "zone_count_limit": limit,
                                    "occupant_track_ids": list(occ.active_track_ids),
                                    "frame": current_frame,
                                },
                            )
                        )
                else:
                    # Dropped below limit -> reset transition state
                    c_state.over_limit = False

        # -------------------------------------------------------------
        # 5: Evaluate Micro-Behavioral Anomalies (Motion Profiles)
        # -------------------------------------------------------------
        if motion_profiles:
            for tid, prof in motion_profiles.items():
                track = active_track_map.get(tid)
                if not track:
                    continue

                # 5A: Critical Boundary Sprinting / Approach Velocity
                if getattr(prof, "is_critical_approach", False) and self.is_event_enabled("APPROACH_VELOCITY_CRITICAL"):
                    cooldown = float(self.rules.get("APPROACH_VELOCITY_CRITICAL", {}).get("cooldown_seconds", 3.0))
                    app_key = f"approach_{tid}"
                    last_app = self._anomaly_cooldowns.get(app_key, -100.0)

                    if (current_time - last_app) >= cooldown:
                        self._anomaly_cooldowns[app_key] = current_time
                        b_name = getattr(prof, "nearest_boundary_name", "Perimeter Boundary")
                        events.append(
                            PerimeterEvent(
                                timestamp=current_time,
                                frame_idx=current_frame,
                                event_type="APPROACH_VELOCITY_CRITICAL",
                                severity=self.get_event_severity("APPROACH_VELOCITY_CRITICAL", "HIGH"),
                                zone_id=b_name,
                                zone_name=b_name,
                                track_id=tid,
                                object_class=track.class_name,
                                confidence=track.confidence,
                                details={
                                    "speed_px_per_sec": round(getattr(prof, "speed_px_per_sec", 0.0), 1),
                                    "approach_velocity": round(getattr(prof, "approach_velocity", 0.0), 1),
                                    "approach_angle_deg": round(getattr(prof, "approach_angle_deg", 0.0), 1),
                                    "time_to_boundary_sec": round(prof.time_to_boundary_sec, 2) if getattr(prof, "time_to_boundary_sec", None) is not None else None,
                                    "distance_px": round(getattr(prof, "distance_to_nearest_boundary", 0.0), 1),
                                    "boundary_name": b_name,
                                },
                            )
                        )

                # 5B: Perimeter Reconnaissance / Fence Pacing
                if getattr(prof, "is_pacing", False) and self.is_event_enabled("PERIMETER_RECON_PACING"):
                    p_cooldown = float(self.rules.get("PERIMETER_RECON_PACING", {}).get("cooldown_seconds", 8.0))
                    pace_key = f"pacing_{tid}"
                    last_pace = self._anomaly_cooldowns.get(pace_key, -100.0)

                    if (current_time - last_pace) >= p_cooldown:
                        self._anomaly_cooldowns[pace_key] = current_time
                        b_name = getattr(prof, "nearest_boundary_name", "Perimeter Boundary")
                        events.append(
                            PerimeterEvent(
                                timestamp=current_time,
                                frame_idx=current_frame,
                                event_type="PERIMETER_RECON_PACING",
                                severity=self.get_event_severity("PERIMETER_RECON_PACING", "MEDIUM"),
                                zone_id=b_name,
                                zone_name=b_name,
                                track_id=tid,
                                object_class=track.class_name,
                                confidence=track.confidence,
                                details={
                                    "pacing_reversals": getattr(prof, "pacing_reversals", 0),
                                    "pacing_score": round(getattr(prof, "pacing_score", 0.0), 2),
                                    "boundary_name": b_name,
                                    "distance_px": round(getattr(prof, "distance_to_nearest_boundary", 0.0), 1),
                                },
                            )
                        )

        return events
