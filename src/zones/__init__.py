"""Perimeter zones, hierarchical spatial defense tiers, and virtual tripwires module."""

from src.zones.tripwire import DirectionalVector, Tripwire, TripwireCrossingResult
from src.zones.zone import TIER_SPECIFICATIONS, Zone, ZoneTier
from src.zones.zone_manager import ZoneEvaluationResult, ZoneManager, ZoneOccupancy, ZoneTransitionEvent

__all__ = [
    "DirectionalVector",
    "TIER_SPECIFICATIONS",
    "Tripwire",
    "TripwireCrossingResult",
    "Zone",
    "ZoneEvaluationResult",
    "ZoneManager",
    "ZoneOccupancy",
    "ZoneTier",
    "ZoneTransitionEvent",
]
