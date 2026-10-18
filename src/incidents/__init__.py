"""Tactical Incident Lifecycle and Guard Dispatch Package.

Provides state-machine lifecycle enforcement, operator verification,
tactical guard dispatch, false-alarm taxonomy classifications, and audit logging.
"""

from src.incidents.incident_service import (
    ConsoleDispatchLogger,
    IncidentLifecycleHook,
    IncidentService,
)
from src.incidents.schemas import (
    DispatchGuardRequest,
    FalseAlarmDetails,
    FalseAlarmReason,
    FalseAlarmRequest,
    GuardDispatchInfo,
    IncidentResolutionInfo,
    IncidentStatus,
    IncidentTransitionEvent,
    InvalidIncidentTransitionError,
    ResolveIncidentRequest,
    VALID_TRANSITIONS,
    VerifyIncidentRequest,
    can_transition,
)

__all__ = [
    "IncidentService",
    "IncidentLifecycleHook",
    "ConsoleDispatchLogger",
    "IncidentStatus",
    "FalseAlarmReason",
    "VALID_TRANSITIONS",
    "InvalidIncidentTransitionError",
    "can_transition",
    "GuardDispatchInfo",
    "DispatchGuardRequest",
    "FalseAlarmDetails",
    "FalseAlarmRequest",
    "IncidentResolutionInfo",
    "ResolveIncidentRequest",
    "IncidentTransitionEvent",
    "VerifyIncidentRequest",
]
