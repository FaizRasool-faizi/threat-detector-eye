"""ZoneManager module for coordinating multi-zone evaluations, spatial occupancy, hierarchy, and tripwires."""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Set, Union
import cv2
import numpy as np

from src.tracking.tracker import TrackedObject
from src.utils.config_loader import load_zones_config
from src.zones.tripwire import Tripwire, TripwireCrossingResult
from src.zones.zone import Zone, ZoneTier


@dataclass
class ZoneOccupancy:
    """Detailed spatial occupancy snapshot for a single perimeter zone."""

    zone_id: str
    zone_name: str
    color: tuple[int, int, int]
    active: bool
    occupancy_count: int
    active_track_ids: List[int] = field(default_factory=list)
    occupants: List[TrackedObject] = field(default_factory=list)
    unauthorized_occupants: List[TrackedObject] = field(default_factory=list)
    unauthorized_track_ids: List[int] = field(default_factory=list)
    tier: str = "TRANSIT_CORRIDOR"
    tier_level: int = 2
    is_schedule_active: bool = True

    @property
    def has_unauthorized(self) -> bool:
        """True if any unauthorized occupants (e.g. prohibited classes) are present."""
        return len(self.unauthorized_track_ids) > 0


@dataclass
class ZoneTransitionEvent:
    """Transition of a tracked subject across perimeter spatial security tiers."""

    track_id: int
    object_class: str
    from_zone_id: Optional[str]
    to_zone_id: Optional[str]
    from_zone_tier: Optional[str]
    to_zone_tier: Optional[str]
    is_escalation: bool  # True if moving to a higher security tier (e.g. Early Warning -> Sterile Buffer)
    timestamp: float = field(default_factory=time.time)
    frame_idx: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert transition event to serializable dictionary."""
        return {
            "track_id": self.track_id,
            "object_class": self.object_class,
            "from_zone_id": self.from_zone_id,
            "to_zone_id": self.to_zone_id,
            "from_zone_tier": self.from_zone_tier,
            "to_zone_tier": self.to_zone_tier,
            "is_escalation": self.is_escalation,
            "timestamp": self.timestamp,
            "frame_idx": self.frame_idx,
        }


@dataclass
class ZoneEvaluationResult:
    """Frame-level structured evaluation containing zone occupancies, transitions, and tripwire breaches."""

    frame_idx: int
    frame_width: int
    frame_height: int
    zone_occupancies: Dict[str, ZoneOccupancy] = field(default_factory=dict)
    object_to_zones: Dict[int, List[str]] = field(default_factory=dict)
    tripwire_crossings: List[TripwireCrossingResult] = field(default_factory=list)
    tripwire_breaches: List[TripwireCrossingResult] = field(default_factory=list)
    breached_tripwire_ids: Set[str] = field(default_factory=set)
    zone_transitions: List[ZoneTransitionEvent] = field(default_factory=list)
    escalations: List[ZoneTransitionEvent] = field(default_factory=list)
    unauthorized_detections: List[Dict[str, Any]] = field(default_factory=list)

    def get_occupancy(self, zone_id: str) -> int:
        """Return the current occupant count for a specific zone."""
        occ = self.zone_occupancies.get(zone_id)
        return occ.occupancy_count if occ is not None else 0

    def is_object_in_zone(self, track_id: int, zone_id: str) -> bool:
        """Check if a specific track_id is present inside a zone."""
        return zone_id in self.object_to_zones.get(track_id, [])

    @property
    def has_tripwire_breach(self) -> bool:
        """True if one or more tripwire breaches were detected in this evaluation."""
        return len(self.tripwire_breaches) > 0

    @property
    def has_escalation(self) -> bool:
        """True if an intruder escalated toward an inner/higher security tier."""
        return len(self.escalations) > 0

    @property
    def has_unauthorized(self) -> bool:
        """True if unauthorized object classes were detected in restricted zones."""
        return len(self.unauthorized_detections) > 0


class ZoneManager:
    """Coordinates evaluation and visualization of hierarchical perimeter zones and directional tripwires."""

    def __init__(
        self,
        zones: List[Zone],
        tripwires: Optional[List[Tripwire]] = None,
    ) -> None:
        """Initialize ZoneManager with monitored zones and optional virtual tripwires."""
        self._zones: Dict[str, Zone] = {z.zone_id: z for z in zones}
        self._tripwires: Dict[str, Tripwire] = {tw.tripwire_id: tw for tw in (tripwires or [])}
        self._track_active_zones: Dict[int, Set[str]] = {}  # track_id -> Set of current zone_ids

    @property
    def zones(self) -> List[Zone]:
        """List of all managed zones."""
        return list(self._zones.values())

    @property
    def active_zones(self) -> List[Zone]:
        """List of active/enabled zones."""
        return [z for z in self._zones.values() if z.active]

    @property
    def tripwires(self) -> List[Tripwire]:
        """List of all registered tripwires."""
        return list(self._tripwires.values())

    @property
    def active_tripwires(self) -> List[Tripwire]:
        """List of active tripwires."""
        return [tw for tw in self._tripwires.values() if tw.active]

    def get_zone(self, zone_id: str) -> Optional[Zone]:
        """Retrieve zone by ID."""
        return self._zones.get(zone_id)

    def get_tripwire(self, tripwire_id: str) -> Optional[Tripwire]:
        """Retrieve tripwire by ID."""
        return self._tripwires.get(tripwire_id)

    def add_tripwire(self, tripwire: Tripwire) -> None:
        """Register or update a tripwire."""
        self._tripwires[tripwire.tripwire_id] = tripwire

    def remove_tripwire(self, tripwire_id: str) -> bool:
        """Remove a tripwire by ID."""
        return self._tripwires.pop(tripwire_id, None) is not None

    @classmethod
    def from_config(cls, config_path: Union[str, Path] = "configs/zones.yaml") -> "ZoneManager":
        """Instantiate ZoneManager from YAML configuration file, loading both zones and tripwires."""
        cfg = load_zones_config(config_path)
        raw_zones = cfg.get("zones", [])
        zones = [Zone.from_dict(z) for z in raw_zones]

        raw_tripwires = cfg.get("tripwires", [])
        tripwires = [Tripwire.from_dict(tw) for tw in raw_tripwires]

        return cls(zones=zones, tripwires=tripwires)

    def evaluate(
        self,
        tracks: List[TrackedObject],
        frame_width: int,
        frame_height: int,
        frame_idx: int = 0,
        timestamp: Optional[Union[float, datetime]] = None,
        fps: float = 25.0,
    ) -> ZoneEvaluationResult:
        """Evaluate tracks against hierarchical zones, access policies, active schedules, and tripwires.

        Args:
            tracks: List of active TrackedObject instances.
            frame_width: Current video frame width.
            frame_height: Current video frame height.
            frame_idx: Video frame index.
            timestamp: Event epoch timestamp or datetime.
            fps: Ingestion frame rate for crossing speed calculation.

        Returns:
            Structured ZoneEvaluationResult.
        """
        if timestamp is None:
            now_ts = time.time()
            now_dt = datetime.fromtimestamp(now_ts)
        elif isinstance(timestamp, (int, float)):
            now_ts = float(timestamp)
            now_dt = datetime.fromtimestamp(now_ts)
        elif isinstance(timestamp, datetime):
            now_dt = timestamp
            now_ts = timestamp.timestamp()
        else:
            now_ts = time.time()
            now_dt = datetime.fromtimestamp(now_ts)

        zone_occupancies: Dict[str, ZoneOccupancy] = {}
        object_to_zones: Dict[int, List[str]] = {}
        all_crossings: List[TripwireCrossingResult] = []
        breaches: List[TripwireCrossingResult] = []
        breached_ids: Set[str] = set()
        transitions: List[ZoneTransitionEvent] = []
        escalations: List[ZoneTransitionEvent] = []
        unauthorized_list: List[Dict[str, Any]] = []

        # 1. Initialize occupancy structures for all zones
        for zone_id, zone in self._zones.items():
            is_sched = zone.is_schedule_active(now_dt)
            zone_occupancies[zone_id] = ZoneOccupancy(
                zone_id=zone_id,
                zone_name=zone.name,
                color=zone.color,
                active=zone.active,
                occupancy_count=0,
                active_track_ids=[],
                occupants=[],
                unauthorized_occupants=[],
                unauthorized_track_ids=[],
                tier=str(zone.tier),
                tier_level=zone.tier_level,
                is_schedule_active=is_sched,
            )

        active_tw = self.active_tripwires
        active_z = self.active_zones

        # 2. Evaluate each tracked object
        for track in tracks:
            object_to_zones[track.track_id] = []
            pt = track.bottom_center

            # (A) Polygon Containment & Access Policy Verification
            for zone in active_z:
                occ = zone_occupancies[zone.zone_id]
                # Only monitor if schedule is active (or evaluate presence under schedule violation)
                if zone.contains_point(pt, frame_width, frame_height):
                    occ.occupancy_count += 1
                    occ.active_track_ids.append(track.track_id)
                    occ.occupants.append(track)
                    object_to_zones[track.track_id].append(zone.zone_id)

                    # Check object class authorization
                    is_auth = zone.is_class_authorized(track.class_name)
                    # Check schedule active status: if schedule is inactive (e.g. locked down after hours)
                    # any presence inside is considered unauthorized
                    if not is_auth or not occ.is_schedule_active:
                        occ.unauthorized_occupants.append(track)
                        occ.unauthorized_track_ids.append(track.track_id)
                        unauthorized_list.append({
                            "zone_id": zone.zone_id,
                            "zone_name": zone.name,
                            "tier": str(zone.tier),
                            "track_id": track.track_id,
                            "object_class": track.class_name,
                            "reason": "CLASS_PROHIBITED" if not is_auth else "OFF_HOURS_LOCKDOWN",
                            "timestamp": now_ts,
                            "frame_idx": frame_idx,
                        })

            # (B) Virtual Directional Tripwire Crossing
            if active_tw:
                prev_pos = track.previous_bottom_center
                if prev_pos is None and len(track.trajectory) >= 2:
                    prev_pos = track.trajectory[-2]

                if prev_pos is not None:
                    for tw in active_tw:
                        crossing = tw.check_crossing(
                            track_id=track.track_id,
                            prev_pos=prev_pos,
                            curr_pos=pt,
                            frame_width=frame_width,
                            frame_height=frame_height,
                            object_class=track.class_name,
                            timestamp=now_ts,
                            frame_idx=frame_idx,
                            fps=fps,
                        )
                        if crossing is not None:
                            all_crossings.append(crossing)
                            if crossing.is_breach:
                                breaches.append(crossing)
                                breached_ids.add(tw.tripwire_id)

            # (C) Multi-Zone Spatial Transition & Escalation Tracking
            curr_zone_set = set(object_to_zones[track.track_id])
            prev_zone_set = self._track_active_zones.get(track.track_id, set())

            if curr_zone_set != prev_zone_set:
                entered_zones = curr_zone_set - prev_zone_set
                exited_zones = prev_zone_set - curr_zone_set

                # For every entered zone
                for en_id in entered_zones:
                    to_zone = self.get_zone(en_id)
                    to_tier = str(to_zone.tier) if to_zone else None
                    to_rank = to_zone.tier_level if to_zone else 1

                    if exited_zones:
                        # Transitioned from another zone
                        for ex_id in exited_zones:
                            from_zone = self.get_zone(ex_id)
                            from_tier = str(from_zone.tier) if from_zone else None
                            from_rank = from_zone.tier_level if from_zone else 1

                            is_escalation = to_rank > from_rank
                            t_event = ZoneTransitionEvent(
                                track_id=track.track_id,
                                object_class=track.class_name,
                                from_zone_id=ex_id,
                                to_zone_id=en_id,
                                from_zone_tier=from_tier,
                                to_zone_tier=to_tier,
                                is_escalation=is_escalation,
                                timestamp=now_ts,
                                frame_idx=frame_idx,
                            )
                            transitions.append(t_event)
                            if is_escalation:
                                escalations.append(t_event)
                    else:
                        # Entered from unmonitored space / exterior
                        is_escalation = to_rank >= 3  # Direct entry into sterile buffer or restricted core
                        t_event = ZoneTransitionEvent(
                            track_id=track.track_id,
                            object_class=track.class_name,
                            from_zone_id=None,
                            to_zone_id=en_id,
                            from_zone_tier=None,
                            to_zone_tier=to_tier,
                            is_escalation=is_escalation,
                            timestamp=now_ts,
                            frame_idx=frame_idx,
                        )
                        transitions.append(t_event)
                        if is_escalation:
                            escalations.append(t_event)

                self._track_active_zones[track.track_id] = curr_zone_set

        return ZoneEvaluationResult(
            frame_idx=frame_idx,
            frame_width=frame_width,
            frame_height=frame_height,
            zone_occupancies=zone_occupancies,
            object_to_zones=object_to_zones,
            tripwire_crossings=all_crossings,
            tripwire_breaches=breaches,
            breached_tripwire_ids=breached_ids,
            zone_transitions=transitions,
            escalations=escalations,
            unauthorized_detections=unauthorized_list,
        )

    def annotate(
        self,
        frame: np.ndarray,
        evaluation: ZoneEvaluationResult,
        alpha: float = 0.22,
        render_tripwires: bool = True,
        current_time: Optional[float] = None,
    ) -> np.ndarray:
        """Render all active zones and tripwires onto the frame with tier and alert styling."""
        annotated = frame.copy()

        # 1. Render polygon zones with occupancy and unauthorized counters
        for zone in self.active_zones:
            occ = evaluation.zone_occupancies.get(zone.zone_id)
            occ_count = occ.occupancy_count if occ else 0
            unauth_count = len(occ.unauthorized_track_ids) if occ else 0
            annotated = zone.render(
                annotated,
                occupancy_count=occ_count,
                unauthorized_count=unauth_count,
                alpha=alpha,
            )

        # 2. Render tripwires
        if render_tripwires:
            for tw in self.active_tripwires:
                annotated = tw.render(annotated, current_time=current_time)

            # Render visual breach strobe marker if recent breach occurred in this frame
            for breach in evaluation.tripwire_breaches:
                ix, iy = int(breach.intersection_point[0]), int(breach.intersection_point[1])
                cv2.circle(annotated, (ix, iy), 9, (0, 0, 255), -1, lineType=cv2.LINE_AA)
                cv2.circle(annotated, (ix, iy), 14, (0, 255, 255), 2, lineType=cv2.LINE_AA)
                cv2.putText(
                    annotated,
                    f"BREACH #{breach.track_id} ({breach.traversal_direction})",
                    (ix + 12, iy - 6),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (0, 0, 255),
                    2,
                    cv2.LINE_AA,
                )

        # 3. Render tactical escalation warning if an intruder is escalating through defense layers
        if evaluation.has_escalation:
            for esc in evaluation.escalations:
                banner_txt = f"SECURITY ESCALATION: Track #{esc.track_id} ({esc.object_class}) -> {esc.to_zone_tier}"
                h, w = frame.shape[:2]
                cv2.rectangle(annotated, (10, h - 35), (w - 10, h - 10), (0, 0, 200), -1)
                cv2.putText(annotated, banner_txt, (18, h - 17), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2, cv2.LINE_AA)

        return annotated
