"""Tactical Incident Lifecycle Schemas and State Machine Definitions.

Defines incident operational states, valid state transitions, false-alarm taxonomy,
guard dispatch payloads, resolution summaries, and lifecycle transition events.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Union


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()


class IncidentStatus(str, Enum):
    """Operational lifecycle statuses for perimeter security incidents."""

    DETECTED = "DETECTED"
    VERIFIED = "VERIFIED"
    GUARD_DISPATCHED = "GUARD_DISPATCHED"
    RESOLVED = "RESOLVED"
    FALSE_ALARM = "FALSE_ALARM"


class FalseAlarmReason(str, Enum):
    """Standardized false-alarm taxonomy for security operations and tuning."""

    ANIMAL_WILDLIFE = "ANIMAL_WILDLIFE"
    WEATHER_ENVIRONMENTAL = "WEATHER_ENVIRONMENTAL"
    LIGHTING_GLARE = "LIGHTING_GLARE"
    AUTHORIZED_PERSONNEL = "AUTHORIZED_PERSONNEL"
    AUTHORIZED_VEHICLE = "AUTHORIZED_VEHICLE"
    CAMERA_SENSOR_ARTIFACT = "CAMERA_SENSOR_ARTIFACT"
    EQUIPMENT_TEST_DRILL = "EQUIPMENT_TEST_DRILL"
    OTHER = "OTHER"


# Standard operational state transitions
VALID_TRANSITIONS: Dict[IncidentStatus, Set[IncidentStatus]] = {
    IncidentStatus.DETECTED: {
        IncidentStatus.VERIFIED,
        IncidentStatus.GUARD_DISPATCHED,  # Rapid-response fast-track dispatch
        IncidentStatus.RESOLVED,
        IncidentStatus.FALSE_ALARM,
    },
    IncidentStatus.VERIFIED: {
        IncidentStatus.GUARD_DISPATCHED,
        IncidentStatus.RESOLVED,
        IncidentStatus.FALSE_ALARM,
    },
    IncidentStatus.GUARD_DISPATCHED: {
        IncidentStatus.RESOLVED,
        IncidentStatus.FALSE_ALARM,
    },
    IncidentStatus.RESOLVED: set(),       # Terminal state
    IncidentStatus.FALSE_ALARM: set(),    # Terminal state
}


class InvalidIncidentTransitionError(Exception):
    """Raised when an illegal incident lifecycle status transition is attempted."""

    def __init__(self, incident_id: str, current_status: str, target_status: str, message: Optional[str] = None):
        self.incident_id = incident_id
        self.current_status = current_status
        self.target_status = target_status
        msg = message or (
            f"Invalid incident state transition for '{incident_id}': "
            f"Cannot move from '{current_status}' to '{target_status}'."
        )
        super().__init__(msg)


def can_transition(current: Union[IncidentStatus, str], target: Union[IncidentStatus, str]) -> bool:
    """Verify whether a transition from current to target status is legally permitted."""
    try:
        curr_val = current.value if isinstance(current, IncidentStatus) else str(current)
        target_val = target.value if isinstance(target, IncidentStatus) else str(target)
        curr_enum = IncidentStatus(curr_val.upper())
        target_enum = IncidentStatus(target_val.upper())
    except (ValueError, AttributeError):
        return False
    return target_enum in VALID_TRANSITIONS.get(curr_enum, set())


@dataclass
class GuardDispatchInfo:
    """Information for tactical security guard dispatch to physical coordinates."""

    guard_callsign: str
    target_zone: str
    dispatched_by: str = "operator"
    guard_name: Optional[str] = None
    dispatch_time: str = field(default_factory=utc_now_iso)
    estimated_arrival_minutes: Optional[float] = None
    instructions: Optional[str] = None
    contact_channel: str = "RADIO-CH-1"
    priority: str = "P0"

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GuardDispatchInfo":
        """Instantiate from dictionary."""
        return cls(
            guard_callsign=str(data["guard_callsign"]),
            target_zone=str(data.get("target_zone") or "PERIMETER"),
            dispatched_by=str(data.get("dispatched_by") or "operator"),
            guard_name=str(data["guard_name"]) if data.get("guard_name") else None,
            dispatch_time=str(data.get("dispatch_time") or utc_now_iso()),
            estimated_arrival_minutes=(
                float(data["estimated_arrival_minutes"])
                if data.get("estimated_arrival_minutes") is not None
                else None
            ),
            instructions=str(data["instructions"]) if data.get("instructions") else None,
            contact_channel=str(data.get("contact_channel") or "RADIO-CH-1"),
            priority=str(data.get("priority") or "P0"),
        )


@dataclass
class FalseAlarmDetails:
    """Classified false-alarm taxonomy record for sensitivity tuning."""

    reason: Union[FalseAlarmReason, str]
    notes: str
    classified_by: str = "operator"
    classified_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        d = asdict(self)
        if isinstance(self.reason, FalseAlarmReason):
            d["reason"] = self.reason.value
        elif isinstance(self.reason, str):
            d["reason"] = self.reason
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FalseAlarmDetails":
        """Instantiate from dictionary."""
        raw_reason = data.get("reason", "OTHER")
        try:
            reason = FalseAlarmReason(raw_reason)
        except ValueError:
            reason = FalseAlarmReason.OTHER

        return cls(
            reason=reason,
            notes=str(data.get("notes") or ""),
            classified_by=str(data.get("classified_by") or "operator"),
            classified_at=str(data.get("classified_at") or utc_now_iso()),
        )


@dataclass
class IncidentResolutionInfo:
    """Security incident conclusion and perimeter containment confirmation."""

    resolved_by: str
    summary: str
    actions_taken: List[str] = field(default_factory=list)
    resolution_time: str = field(default_factory=utc_now_iso)
    perimeter_status: str = "SECURED"  # "SECURED", "MAINTENANCE_REQUIRED", "EXTERNAL_HANDOFF"

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "IncidentResolutionInfo":
        """Instantiate from dictionary."""
        actions = data.get("actions_taken") or []
        if isinstance(actions, str):
            actions = [actions]
        return cls(
            resolved_by=str(data.get("resolved_by") or "operator"),
            summary=str(data.get("summary") or ""),
            actions_taken=list(actions),
            resolution_time=str(data.get("resolution_time") or utc_now_iso()),
            perimeter_status=str(data.get("perimeter_status") or "SECURED"),
        )


@dataclass
class IncidentTransitionEvent:
    """Lifecycle transition event emitted to hooks and observers."""

    incident_id: str
    previous_status: IncidentStatus
    new_status: IncidentStatus
    operator_id: str
    notes: str
    timestamp: str = field(default_factory=utc_now_iso)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class VerifyIncidentRequest:
    """Payload to mark an incident as human-verified."""

    operator_id: str
    notes: str = ""


@dataclass
class DispatchGuardRequest:
    """Payload to dispatch tactical guard patrol to incident coordinates."""

    guard_callsign: str
    operator_id: str
    target_zone: Optional[str] = None
    guard_name: Optional[str] = None
    instructions: Optional[str] = None
    estimated_arrival_minutes: Optional[float] = None
    contact_channel: str = "RADIO-CH-1"
    priority: str = "P0"
    notes: str = ""


@dataclass
class ResolveIncidentRequest:
    """Payload to conclude an incident and mark perimeter secured."""

    operator_id: str
    summary: str
    actions_taken: List[str] = field(default_factory=list)
    perimeter_status: str = "SECURED"
    notes: str = ""


@dataclass
class FalseAlarmRequest:
    """Payload to classify an incident as a false alarm."""

    operator_id: str
    reason: Union[FalseAlarmReason, str]
    notes: str
