"""ZoneManager module for coordinating multi-zone evaluations and spatial occupancy."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
import numpy as np

from src.tracking.tracker import TrackedObject
from src.utils.config_loader import load_zones_config
from src.zones.zone import Zone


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


@dataclass
class ZoneEvaluationResult:
    """Frame-level structured evaluation containing zone occupancies and object mappings."""

    frame_idx: int
    frame_width: int
    frame_height: int
    zone_occupancies: Dict[str, ZoneOccupancy] = field(default_factory=dict)
    object_to_zones: Dict[int, List[str]] = field(default_factory=dict)

    def get_occupancy(self, zone_id: str) -> int:
        """Return the current occupant count for a specific zone."""
        occ = self.zone_occupancies.get(zone_id)
        return occ.occupancy_count if occ is not None else 0

    def is_object_in_zone(self, track_id: int, zone_id: str) -> bool:
        """Check if a specific track_id is present inside a zone."""
        return zone_id in self.object_to_zones.get(track_id, [])


class ZoneManager:
    """Coordinates evaluation and visualization of multiple monitored perimeter zones."""

    def __init__(self, zones: List[Zone]) -> None:
        """Initialize ZoneManager with a list of validated Zone instances."""
        self._zones: Dict[str, Zone] = {z.zone_id: z for z in zones}

    @property
    def zones(self) -> List[Zone]:
        """List of all managed zones."""
        return list(self._zones.values())

    @property
    def active_zones(self) -> List[Zone]:
        """List of active/enabled zones."""
        return [z for z in self._zones.values() if z.active]

    def get_zone(self, zone_id: str) -> Optional[Zone]:
        """Retrieve zone by ID."""
        return self._zones.get(zone_id)

    @classmethod
    def from_config(cls, config_path: Union[str, Path] = "configs/zones.yaml") -> "ZoneManager":
        """Instantiate ZoneManager from YAML configuration file."""
        cfg = load_zones_config(config_path)
        raw_zones = cfg.get("zones", [])
        zones = [Zone.from_dict(z) for z in raw_zones]
        return cls(zones)

    def evaluate(
        self,
        tracks: List[TrackedObject],
        frame_width: int,
        frame_height: int,
        frame_idx: int = 0,
    ) -> ZoneEvaluationResult:
        """Evaluate every active tracked object against every active perimeter zone.

        Uses the object's bottom-center reference point for point-in-polygon testing.

        Args:
            tracks: List of active TrackedObject instances.
            frame_width: Current video frame width.
            frame_height: Current video frame height.
            frame_idx: Video frame index.

        Returns:
            Structured ZoneEvaluationResult.
        """
        zone_occupancies: Dict[str, ZoneOccupancy] = {}
        object_to_zones: Dict[int, List[str]] = {}

        # Initialize occupancy structures for all zones (active and inactive)
        for zone_id, zone in self._zones.items():
            zone_occupancies[zone_id] = ZoneOccupancy(
                zone_id=zone_id,
                zone_name=zone.name,
                color=zone.color,
                active=zone.active,
                occupancy_count=0,
                active_track_ids=[],
                occupants=[],
            )

        for track in tracks:
            object_to_zones[track.track_id] = []
            pt = track.bottom_center

            for zone in self.active_zones:
                if zone.contains_point(pt, frame_width, frame_height):
                    occ = zone_occupancies[zone.zone_id]
                    occ.occupancy_count += 1
                    occ.active_track_ids.append(track.track_id)
                    occ.occupants.append(track)
                    object_to_zones[track.track_id].append(zone.zone_id)

        return ZoneEvaluationResult(
            frame_idx=frame_idx,
            frame_width=frame_width,
            frame_height=frame_height,
            zone_occupancies=zone_occupancies,
            object_to_zones=object_to_zones,
        )

    def annotate(
        self,
        frame: np.ndarray,
        evaluation: ZoneEvaluationResult,
        alpha: float = 0.22,
    ) -> np.ndarray:
        """Render all active zones and their occupancy headers onto the frame.

        Args:
            frame: Video frame image.
            evaluation: Zone evaluation result for the current frame.
            alpha: Transparency factor for polygon fill.

        Returns:
            Annotated frame.
        """
        annotated = frame.copy()

        for zone in self.active_zones:
            occ_count = evaluation.get_occupancy(zone.zone_id)
            annotated = zone.render(annotated, occupancy_count=occ_count, alpha=alpha)

        return annotated
