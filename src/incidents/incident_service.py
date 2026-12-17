"""Tactical Incident Lifecycle and Guard Dispatch Service.

Enforces deterministic state transitions (DETECTED -> VERIFIED -> GUARD_DISPATCHED -> RESOLVED/FALSE_ALARM),
manages guard patrol dispatch workflows, false-alarm taxonomy classifications,
and emits transition events to operational hooks.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from src.dispatch import simulated_dispatch
import hashlib
import os
from typing import Any, Callable, Dict, List, Optional, Union

from src.incidents.schemas import (
    FalseAlarmDetails,
    FalseAlarmReason,
    FalseAlarmRequest,
    GuardDispatchInfo,
    DispatchGuardRequest,
    IncidentResolutionInfo,
    IncidentStatus,
    IncidentTransitionEvent,
    InvalidIncidentTransitionError,
    ResolveIncidentRequest,
    VerifyIncidentRequest,
    can_transition,
    utc_now_iso,
)
from src.storage.db_manager import DatabaseManager, db_manager as default_db_manager
from src.storage.models import IncidentAuditLog, IncidentRecord
from src.utils.config_loader import load_events_config

logger = logging.getLogger(__name__)


class IncidentLifecycleHook:
    """Base class for incident lifecycle observer hooks."""

    def on_transition(self, event: IncidentTransitionEvent) -> None:
        """Invoked upon a successful incident state transition."""
        pass


class ConsoleDispatchLogger(IncidentLifecycleHook):
    """Logs tactical incident lifecycle transitions to system logger."""

    def on_transition(self, event: IncidentTransitionEvent) -> None:
        if event.new_status == IncidentStatus.GUARD_DISPATCHED:
            callsign = event.metadata.get("guard_callsign", "PATROL")
            zone = event.metadata.get("target_zone", "PERIMETER")
            logger.warning(
                f"🚨 [TACTICAL DISPATCH] Guard '{callsign}' deployed to Zone '{zone}' "
                f"for Incident '{event.incident_id}' by Operator '{event.operator_id}'."
            )
        elif event.new_status == IncidentStatus.RESOLVED:
            logger.info(
                f"✅ [PERIMETER SECURED] Incident '{event.incident_id}' resolved by '{event.operator_id}'."
            )
        elif event.new_status == IncidentStatus.FALSE_ALARM:
            reason = event.metadata.get("false_alarm_reason", "OTHER")
            logger.info(
                f"ℹ️ [FALSE ALARM] Incident '{event.incident_id}' classified as '{reason}' by '{event.operator_id}'."
            )
        else:
            logger.info(
                f"🔄 [INCIDENT LIFECYCLE] '{event.incident_id}' transitioned from "
                f"'{event.previous_status.value}' to '{event.new_status.value}' by '{event.operator_id}'."
            )


class IncidentService:
    """Enterprise service managing physical security incident lifecycles and guard dispatch."""

    def __init__(self, db: Optional[DatabaseManager] = None):
        self.db = db or default_db_manager
        self._hooks: List[Callable[[IncidentTransitionEvent], None]] = []
        incident_cfg = load_events_config().get("incidents", {})
        try:
            self.dedup_window_seconds = max(
                0.0,
                float(os.getenv("INCIDENT_DEDUP_WINDOW_SECONDS", incident_cfg.get("dedup_window_seconds", 600))),
            )
        except (TypeError, ValueError):
            self.dedup_window_seconds = 600.0
        # Register default console logger hook
        self.register_hook(ConsoleDispatchLogger())

    def register_hook(
        self, hook: Union[IncidentLifecycleHook, Callable[[IncidentTransitionEvent], None]]
    ) -> None:
        """Register an observer hook or callback for state change notifications."""
        if isinstance(hook, IncidentLifecycleHook):
            self._hooks.append(hook.on_transition)
        elif callable(hook):
            self._hooks.append(hook)

    def _notify_hooks(self, event: IncidentTransitionEvent) -> None:
        """Notify registered observer hooks with error isolation."""
        for hook in self._hooks:
            try:
                hook(event)
            except Exception as e:
                logger.error(f"Error in incident lifecycle hook {hook}: {e}", exc_info=True)

    def _commit_transition(
        self,
        incident_id: str,
        current_status: str,
        target_status: str,
        operator_id: str,
        notes: str,
        details_patch: Dict[str, Any],
    ) -> None:
        """Persist a transition only if the status has not changed concurrently."""
        committed = self.db.update_incident_lifecycle(
            incident_id=incident_id,
            new_status=target_status,
            operator_id=operator_id,
            notes=notes,
            details_patch=details_patch,
            expected_statuses=[current_status],
        )
        if committed:
            return
        latest = self.get_incident(incident_id)
        if latest is None:
            raise KeyError(f"Incident with ID '{incident_id}' not found.")
        raise InvalidIncidentTransitionError(incident_id, latest.status, target_status)

    # =========================================================================
    # 1. INCIDENT INGESTION & CREATION
    # =========================================================================

    def create_incident(
        self,
        incident: Union[IncidentRecord, Any],
        camera_id: Optional[str] = None,
    ) -> IncidentRecord:
        """Persist an explicitly requested incident record.

        Detection ingestion should use ``create_or_update_incident`` so repeated
        telemetry is correlated atomically. Keeping this method's explicit-ID
        semantics is useful for API callers, imports, and lifecycle operations.
        """
        record = incident if isinstance(incident, IncidentRecord) else IncidentRecord.from_alert_decision(incident, camera_id=camera_id)
        record.camera_id = camera_id or record.camera_id
        self.db.log_incident(record)
        return record

    def create_or_update_incident(
        self,
        incident: Union[IncidentRecord, Any],
        camera_id: Optional[str] = None,
    ) -> tuple[IncidentRecord, bool]:
        """Atomically correlate one AI detection with an operational incident."""
        if not isinstance(incident, IncidentRecord):
            record = IncidentRecord.from_alert_decision(incident, camera_id=camera_id)
        else:
            record = incident

        record.camera_id = camera_id or record.camera_id
        record.status = IncidentStatus.DETECTED.value
        record.first_detected_at = record.timestamp
        record.last_detected_at = record.timestamp
        object_class = (record.object_class or "unknown").lower()
        if object_class in {"gun", "firearm", "rifle", "pistol", "knife", "blade", "weapon"}:
            family = "WEAPON"
        elif object_class in {"car", "truck", "bus", "motorcycle", "vehicle"}:
            family = "VEHICLE"
        else:
            family = "PERIMETER_INTRUSION"

        if record.track_id is not None:
            identity = f"track:{record.track_id}"
        else:
            location = record.zone_id or record.tripwire_id or "camera"
            identity = f"zone:{location}:event:{record.event_type}"
        raw_key = "|".join((record.camera_id or "unknown", family, object_class, identity))
        record.incident_key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        return self.db.upsert_incident_event(record, self.dedup_window_seconds)

    def get_incident(self, incident_id: str) -> Optional[IncidentRecord]:
        """Retrieve an incident by ID."""
        return self.db.get_incident(incident_id)

    # =========================================================================
    # 2. STATE TRANSITIONS & GUARD WORKFLOW
    # =========================================================================

    def verify_incident(
        self,
        incident_id: str,
        operator_id: str,
        notes: str = "",
    ) -> IncidentRecord:
        """Transition incident from DETECTED to VERIFIED by SOC operator."""
        record = self.get_incident(incident_id)
        if record is None:
            raise KeyError(f"Incident with ID '{incident_id}' not found.")

        current_status = record.status
        target_status = IncidentStatus.VERIFIED.value

        if not can_transition(current_status, target_status):
            raise InvalidIncidentTransitionError(incident_id, current_status, target_status)

        patch = {
            "verified_by": operator_id,
            "verified_at": utc_now_iso(),
        }

        self._commit_transition(
            incident_id, current_status, target_status, operator_id,
            notes or "Operator visually verified physical intrusion", patch,
        )

        event = IncidentTransitionEvent(
            incident_id=incident_id,
            previous_status=IncidentStatus(current_status),
            new_status=IncidentStatus.VERIFIED,
            operator_id=operator_id,
            notes=notes,
            metadata=patch,
        )
        self._notify_hooks(event)

        updated = self.get_incident(incident_id)
        assert updated is not None
        return updated

    def dispatch_guard(
        self,
        incident_id: str,
        dispatch_info: Union[GuardDispatchInfo, DispatchGuardRequest],
        operator_id: Optional[str] = None,
        notes: str = "",
        team_id: str = "",
    ) -> IncidentRecord:
        """Dispatch a security guard patrol to the physical breach location."""
        record = self.get_incident(incident_id)
        if record is None:
            raise KeyError(f"Incident with ID '{incident_id}' not found.")

        current_status = record.status
        target_status = IncidentStatus.GUARD_DISPATCHED.value

        if not can_transition(current_status, target_status):
            raise InvalidIncidentTransitionError(incident_id, current_status, target_status)

        # Standardize dispatch object
        if isinstance(dispatch_info, DispatchGuardRequest):
            op = operator_id or dispatch_info.operator_id
            target_zone = dispatch_info.target_zone or record.zone_id or "PERIMETER"
            info = GuardDispatchInfo(
                guard_callsign=dispatch_info.guard_callsign,
                target_zone=target_zone,
                dispatched_by=op,
                guard_name=dispatch_info.guard_name,
                estimated_arrival_minutes=dispatch_info.estimated_arrival_minutes,
                instructions=dispatch_info.instructions,
                contact_channel=dispatch_info.contact_channel,
                priority=dispatch_info.priority,
            )
            note_text = notes or dispatch_info.notes or f"Patrol {info.guard_callsign} dispatched to {info.target_zone}"
        elif isinstance(dispatch_info, GuardDispatchInfo):
            op = operator_id or dispatch_info.dispatched_by
            info = replace(dispatch_info, dispatched_by=op)
            note_text = notes or f"Patrol {info.guard_callsign} dispatched to {info.target_zone}"
        else:
            raise TypeError(f"Invalid dispatch_info type: {type(dispatch_info)}")

        receipt = simulated_dispatch(
            operator_id=op, incident_id=incident_id, camera_id=record.camera_id,
            channel=info.contact_channel or "Local simulation", callsign=info.guard_callsign,
            team_id=team_id, officer=info.guard_name or "", threat_level=record.threat_level,
            track_id=record.track_id or 0,
        )
        patch = {"guard_dispatch": info.to_dict(), "dispatch_record": receipt}

        self._commit_transition(incident_id, current_status, target_status, op, note_text, patch)

        event = IncidentTransitionEvent(
            incident_id=incident_id,
            previous_status=IncidentStatus(current_status),
            new_status=IncidentStatus.GUARD_DISPATCHED,
            operator_id=op,
            notes=note_text,
            metadata=info.to_dict(),
        )
        self._notify_hooks(event)

        updated = self.get_incident(incident_id)
        assert updated is not None
        return updated

    def resolve_incident(
        self,
        incident_id: str,
        resolution_info: Union[IncidentResolutionInfo, ResolveIncidentRequest],
        operator_id: Optional[str] = None,
        notes: str = "",
    ) -> IncidentRecord:
        """Conclude an incident and mark perimeter containment confirmed."""
        record = self.get_incident(incident_id)
        if record is None:
            raise KeyError(f"Incident with ID '{incident_id}' not found.")

        current_status = record.status
        target_status = IncidentStatus.RESOLVED.value

        if not can_transition(current_status, target_status):
            raise InvalidIncidentTransitionError(incident_id, current_status, target_status)

        if isinstance(resolution_info, ResolveIncidentRequest):
            op = operator_id or resolution_info.operator_id
            res = IncidentResolutionInfo(
                resolved_by=op,
                summary=resolution_info.summary,
                actions_taken=resolution_info.actions_taken,
                perimeter_status=resolution_info.perimeter_status,
            )
            note_text = notes or resolution_info.notes or res.summary
        elif isinstance(resolution_info, IncidentResolutionInfo):
            op = operator_id or resolution_info.resolved_by
            res = resolution_info
            note_text = notes or res.summary
        else:
            raise TypeError(f"Invalid resolution_info type: {type(resolution_info)}")

        patch = {
            "resolution": res.to_dict(),
        }

        self._commit_transition(incident_id, current_status, target_status, op, note_text, patch)

        event = IncidentTransitionEvent(
            incident_id=incident_id,
            previous_status=IncidentStatus(current_status),
            new_status=IncidentStatus.RESOLVED,
            operator_id=op,
            notes=note_text,
            metadata=res.to_dict(),
        )
        self._notify_hooks(event)

        updated = self.get_incident(incident_id)
        assert updated is not None
        return updated

    def mark_false_alarm(
        self,
        incident_id: str,
        false_alarm: Union[FalseAlarmDetails, FalseAlarmRequest],
        operator_id: Optional[str] = None,
        notes: str = "",
    ) -> IncidentRecord:
        """Classify an incident as a false alarm with structured taxonomy."""
        record = self.get_incident(incident_id)
        if record is None:
            raise KeyError(f"Incident with ID '{incident_id}' not found.")

        current_status = record.status
        target_status = IncidentStatus.FALSE_ALARM.value

        if not can_transition(current_status, target_status):
            raise InvalidIncidentTransitionError(incident_id, current_status, target_status)

        if isinstance(false_alarm, FalseAlarmRequest):
            op = operator_id or false_alarm.operator_id
            fa = FalseAlarmDetails(
                reason=false_alarm.reason,
                notes=false_alarm.notes,
                classified_by=op,
            )
            note_text = notes or false_alarm.notes or f"False alarm: {fa.reason}"
        elif isinstance(false_alarm, FalseAlarmDetails):
            op = operator_id or false_alarm.classified_by
            fa = false_alarm
            note_text = notes or fa.notes or f"False alarm: {fa.reason}"
        else:
            raise TypeError(f"Invalid false_alarm type: {type(false_alarm)}")

        patch = {
            "false_alarm": fa.to_dict(),
        }

        self._commit_transition(incident_id, current_status, target_status, op, note_text, patch)

        event = IncidentTransitionEvent(
            incident_id=incident_id,
            previous_status=IncidentStatus(current_status),
            new_status=IncidentStatus.FALSE_ALARM,
            operator_id=op,
            notes=note_text,
            metadata=fa.to_dict(),
        )
        self._notify_hooks(event)

        updated = self.get_incident(incident_id)
        assert updated is not None
        return updated

    # =========================================================================
    # 3. QUERYING, AUDIT TRAIL & METRICS
    # =========================================================================


    def search_incidents(
        self,
        camera_id: Optional[str] = None,
        zone_id: Optional[str] = None,
        tripwire_id: Optional[str] = None,
        threat_level: Optional[str] = None,
        status: Optional[str] = None,
        object_class: Optional[str] = None,
        query: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[IncidentRecord]:
        """Search incidents using multi-parameter forensic filters."""
        return self.db.search_incidents(
            camera_id=camera_id,
            zone_id=zone_id,
            tripwire_id=tripwire_id,
            threat_level=threat_level,
            status=status,
            object_class=object_class,
            query=query,
            start_time=start_time,
            end_time=end_time,
            limit=limit,
            offset=offset,
        )

    def count_search_incidents(
        self,
        camera_id: Optional[str] = None,
        zone_id: Optional[str] = None,
        tripwire_id: Optional[str] = None,
        threat_level: Optional[str] = None,
        status: Optional[str] = None,
        object_class: Optional[str] = None,
        query: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
    ) -> int:
        """Count total incidents matching forensic search filters."""
        return self.db.count_search_incidents(
            camera_id=camera_id,
            zone_id=zone_id,
            tripwire_id=tripwire_id,
            threat_level=threat_level,
            status=status,
            object_class=object_class,
            query=query,
            start_time=start_time,
            end_time=end_time,
        )

    def get_dossier(self, incident_id: str, *, snapshot_resolver=None) -> Optional[Dict[str, Any]]:
        """Build structured cryptographic dossier for an incident."""
        rec = self.get_incident(incident_id)
        if not rec:
            return None
        if snapshot_resolver and rec.snapshot_path:
            rec = replace(rec, snapshot_path=snapshot_resolver(rec.snapshot_path))
        audits = self.get_audit_history(incident_id)
        from src.analytics.dossier_generator import ForensicDossierGenerator
        return ForensicDossierGenerator.build_dossier_data(rec, audits)

    def get_dossier_html(self, incident_id: str, *, snapshot_resolver=None) -> Optional[str]:
        """Generate court-admissible standalone HTML dossier."""
        dossier = self.get_dossier(incident_id, snapshot_resolver=snapshot_resolver)
        if not dossier:
            return None
        from src.analytics.dossier_generator import ForensicDossierGenerator
        return ForensicDossierGenerator.generate_html_report(dossier)

    def list_incidents(
        self,
        camera_id: Optional[str] = None,
        zone_id: Optional[str] = None,
        threat_level: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[IncidentRecord]:
        """List and filter incidents."""
        return self.db.list_incidents(
            camera_id=camera_id,
            zone_id=zone_id,
            threat_level=threat_level,
            status=status,
            limit=limit,
            offset=offset,
        )

    def count_incidents(
        self,
        camera_id: Optional[str] = None,
        zone_id: Optional[str] = None,
        threat_level: Optional[str] = None,
        status: Optional[str] = None,
    ) -> int:
        """Count total matching incidents."""
        return self.db.count_incidents(
            camera_id=camera_id,
            zone_id=zone_id,
            threat_level=threat_level,
            status=status,
        )

    def get_audit_history(self, incident_id: str) -> List[IncidentAuditLog]:
        """Fetch chronological audit trail for an incident."""
        return self.db.list_incident_audits(incident_id)

    def get_lifecycle_metrics(self) -> Dict[str, Any]:
        """Compute operational lifecycle analytics and false-alarm taxonomy distribution."""
        db_metrics = self.db.get_incident_metrics()

        # Compute false alarm breakdown from stored incidents
        false_alarms = self.list_incidents(status=IncidentStatus.FALSE_ALARM.value, limit=500)
        taxonomy_counts: Dict[str, int] = {}
        for inc in false_alarms:
            fa_info = inc.details.get("false_alarm", {})
            reason = fa_info.get("reason", "OTHER")
            taxonomy_counts[reason] = taxonomy_counts.get(reason, 0) + 1

        db_metrics["false_alarm_taxonomy"] = taxonomy_counts
        return db_metrics
