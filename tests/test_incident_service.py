"""Unit and integration tests for Tactical Incident Lifecycle & Guard Dispatch Workflow."""

from __future__ import annotations

import os
import tempfile
import time
import pytest

from src.incidents import (
    DispatchGuardRequest,
    FalseAlarmDetails,
    FalseAlarmReason,
    FalseAlarmRequest,
    GuardDispatchInfo,
    IncidentLifecycleHook,
    IncidentResolutionInfo,
    IncidentService,
    IncidentStatus,
    IncidentTransitionEvent,
    InvalidIncidentTransitionError,
    ResolveIncidentRequest,
    can_transition,
)
from src.storage.db_manager import DatabaseManager
from src.storage.models import IncidentRecord


@pytest.fixture
def temp_db():
    """Create an isolated, temporary SQLite database manager for incident lifecycle testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test_incidents.db")
        db = DatabaseManager(db_path=db_path)
        yield db
        db.close()


@pytest.fixture
def incident_service(temp_db):
    """Instantiate an IncidentService backed by the isolated temporary database."""
    return IncidentService(db=temp_db)


def _create_sample_incident(service: IncidentService, incident_id: str = "inc_test_01", threat_level: str = "P1") -> IncidentRecord:
    """Helper to populate a test incident."""
    rec = IncidentRecord(
        id=incident_id,
        event_type="zone_intrusion",
        timestamp=time.time(),
        camera_id="cam_north_gate",
        zone_id="zone_sterile_buffer",
        threat_level=threat_level,
        threat_score=82.5,
        object_class="person",
        track_id=14,
        confidence=0.94,
        status=IncidentStatus.DETECTED.value,
        details={"location": "North Fence Segment 2"},
    )
    return service.create_incident(rec)


def test_repeated_detections_correlate_to_one_incident_and_preserve_dispatch(incident_service):
    now = time.time()
    first = IncidentRecord(
        id="inc_replay_1", event_type="OBJECT_ENTERED_ZONE", timestamp=now,
        camera_id="cam_loop", zone_id="restricted", threat_level="P2",
        threat_score=60, object_class="person", track_id=7, confidence=0.8,
    )
    incident, created = incident_service.create_or_update_incident(first)
    assert created is True

    for index in range(50):
        repeated = IncidentRecord(
            id=f"inc_replay_{index + 2}",
            event_type="VIRTUAL_TRIPWIRE_BREACH" if index % 2 else "OBJECT_ENTERED_ZONE",
            timestamp=now + index + 1, camera_id="cam_loop", zone_id="restricted",
            threat_level="P1", threat_score=90, object_class="person", track_id=7,
            confidence=0.95,
        )
        correlated, created = incident_service.create_or_update_incident(repeated)
        assert created is False
        assert correlated.id == incident.id

    incident_service.verify_incident(incident.id, "operator")
    incident_service.dispatch_guard(
        incident.id,
        GuardDispatchInfo(guard_callsign="PATROL-01", target_zone="restricted"),
    )
    repeated_after_dispatch = IncidentRecord(
        id="inc_replay_after_dispatch", event_type="OBJECT_PRESENT_TOO_LONG",
        timestamp=now + 60, camera_id="cam_loop", zone_id="restricted",
        threat_level="P1", threat_score=95, object_class="person", track_id=7,
        confidence=0.98,
    )
    correlated, created = incident_service.create_or_update_incident(repeated_after_dispatch)
    assert created is False
    assert correlated.id == incident.id
    assert correlated.status == IncidentStatus.GUARD_DISPATCHED.value
    assert len(incident_service.db.list_incidents(limit=100)) == 1
    assert {event["event_type"] for event in incident_service.db.list_incident_events(incident.id)} == {
        "OBJECT_ENTERED_ZONE", "VIRTUAL_TRIPWIRE_BREACH", "OBJECT_PRESENT_TOO_LONG",
    }


def test_closed_incident_can_rearm_after_dedup_window(incident_service):
    incident_service.dedup_window_seconds = 0
    now = time.time()
    first = IncidentRecord(
        id="inc_rearm_1", event_type="OBJECT_ENTERED_ZONE", timestamp=now,
        camera_id="cam_rearm", zone_id="restricted", object_class="person", track_id=4,
    )
    incident, created = incident_service.create_or_update_incident(first)
    assert created is True
    incident_service.resolve_incident(incident.id, IncidentResolutionInfo(resolved_by="operator", summary="Cleared"))

    later = IncidentRecord(
        id="inc_rearm_2", event_type="OBJECT_ENTERED_ZONE", timestamp=now + 2,
        camera_id="cam_rearm", zone_id="restricted", object_class="person", track_id=4,
    )
    new_incident, created = incident_service.create_or_update_incident(later)
    assert created is True
    assert new_incident.id != incident.id


class TestIncidentStateMachineTransitions:
    """Tests for transition legality matrix and can_transition helper."""

    def test_valid_transitions_from_detected(self):
        assert can_transition(IncidentStatus.DETECTED, IncidentStatus.VERIFIED)
        assert can_transition(IncidentStatus.DETECTED, IncidentStatus.GUARD_DISPATCHED)
        assert can_transition(IncidentStatus.DETECTED, IncidentStatus.RESOLVED)
        assert can_transition(IncidentStatus.DETECTED, IncidentStatus.FALSE_ALARM)
        assert not can_transition(IncidentStatus.DETECTED, IncidentStatus.DETECTED)

    def test_valid_transitions_from_verified(self):
        assert can_transition(IncidentStatus.VERIFIED, IncidentStatus.GUARD_DISPATCHED)
        assert can_transition(IncidentStatus.VERIFIED, IncidentStatus.RESOLVED)
        assert can_transition(IncidentStatus.VERIFIED, IncidentStatus.FALSE_ALARM)
        assert not can_transition(IncidentStatus.VERIFIED, IncidentStatus.DETECTED)

    def test_valid_transitions_from_dispatched(self):
        assert can_transition(IncidentStatus.GUARD_DISPATCHED, IncidentStatus.RESOLVED)
        assert can_transition(IncidentStatus.GUARD_DISPATCHED, IncidentStatus.FALSE_ALARM)
        assert not can_transition(IncidentStatus.GUARD_DISPATCHED, IncidentStatus.DETECTED)
        assert not can_transition(IncidentStatus.GUARD_DISPATCHED, IncidentStatus.VERIFIED)

    def test_terminal_states_reject_all(self):
        for target in [IncidentStatus.DETECTED, IncidentStatus.VERIFIED, IncidentStatus.GUARD_DISPATCHED, IncidentStatus.RESOLVED]:
            assert not can_transition(IncidentStatus.RESOLVED, target)
            assert not can_transition(IncidentStatus.FALSE_ALARM, target)


class TestIncidentLifecycleWorkflow:
    """Integration tests verifying full incident lifecycle and dispatch workflow."""

    def test_incident_creation(self, incident_service):
        rec = _create_sample_incident(incident_service, "inc_001")
        assert rec.id == "inc_001"
        assert rec.status == IncidentStatus.DETECTED.value

        retrieved = incident_service.get_incident("inc_001")
        assert retrieved is not None
        assert retrieved.id == "inc_001"
        assert retrieved.threat_level == "P1"

    def test_verify_incident(self, incident_service):
        _create_sample_incident(incident_service, "inc_002")

        updated = incident_service.verify_incident(
            incident_id="inc_002",
            operator_id="operator_sarah",
            notes="Confirmed human climbing sterile fence",
        )
        assert updated.status == IncidentStatus.VERIFIED.value
        assert updated.details.get("verified_by") == "operator_sarah"
        assert "verified_at" in updated.details

        # Check audit trail
        audits = incident_service.get_audit_history("inc_002")
        assert len(audits) == 1
        assert audits[0].previous_status == IncidentStatus.DETECTED.value
        assert audits[0].new_status == IncidentStatus.VERIFIED.value
        assert audits[0].operator_id == "operator_sarah"

    def test_dispatch_guard_workflow(self, incident_service):
        _create_sample_incident(incident_service, "inc_003")
        incident_service.verify_incident("inc_003", operator_id="operator_sarah")

        dispatch = GuardDispatchInfo(
            guard_callsign="PATROL-DELTA-4",
            target_zone="zone_sterile_buffer",
            dispatched_by="operator_sarah",
            guard_name="Officer Ahmad",
            estimated_arrival_minutes=2.5,
            instructions="Approach perimeter gate 3 with flashlight; suspect moving east.",
            contact_channel="TACTICAL-CH-2",
            priority="P0",
        )

        updated = incident_service.dispatch_guard(
            incident_id="inc_003",
            dispatch_info=dispatch,
            operator_id="operator_sarah",
        )
        assert updated.status == IncidentStatus.GUARD_DISPATCHED.value
        assert "guard_dispatch" in updated.details
        assert updated.details["guard_dispatch"]["guard_callsign"] == "PATROL-DELTA-4"
        assert updated.details["guard_dispatch"]["estimated_arrival_minutes"] == 2.5

        # Check audit trail has 2 entries
        audits = incident_service.get_audit_history("inc_003")
        assert len(audits) == 2
        assert audits[1].previous_status == IncidentStatus.VERIFIED.value
        assert audits[1].new_status == IncidentStatus.GUARD_DISPATCHED.value

    def test_fast_track_emergency_dispatch(self, incident_service):
        # Emergency P0 incident can dispatch guard directly from DETECTED without separate manual verify step
        _create_sample_incident(incident_service, "inc_fast_p0", threat_level="P0")

        req = DispatchGuardRequest(
            guard_callsign="RAPID-RESPONSE-1",
            operator_id="operator_tariq",
            target_zone="zone_sterile_buffer",
            instructions="Immediate breach intervention",
        )
        updated = incident_service.dispatch_guard("inc_fast_p0", req)
        assert updated.status == IncidentStatus.GUARD_DISPATCHED.value
        assert updated.details["guard_dispatch"]["guard_callsign"] == "RAPID-RESPONSE-1"

    def test_resolve_incident_workflow(self, incident_service):
        _create_sample_incident(incident_service, "inc_004")
        incident_service.verify_incident("inc_004", "op_1")
        incident_service.dispatch_guard(
            "inc_004",
            GuardDispatchInfo(guard_callsign="PATROL-1", target_zone="zone_buffer"),
            operator_id="op_1",
        )

        res = IncidentResolutionInfo(
            resolved_by="op_1",
            summary="Intruder apprehended by Patrol-1 and escorted off-site.",
            actions_taken=["Intruder challenged", "ID checked", "Fence sensor reset"],
            perimeter_status="SECURED",
        )
        updated = incident_service.resolve_incident("inc_004", res)
        assert updated.status == IncidentStatus.RESOLVED.value
        assert updated.details["resolution"]["perimeter_status"] == "SECURED"
        assert len(updated.details["resolution"]["actions_taken"]) == 3

        # Audit trail must have 3 steps
        audits = incident_service.get_audit_history("inc_004")
        assert len(audits) == 3
        assert audits[2].new_status == IncidentStatus.RESOLVED.value

    def test_mark_false_alarm_with_taxonomy(self, incident_service):
        _create_sample_incident(incident_service, "inc_fa_01")

        fa = FalseAlarmDetails(
            reason=FalseAlarmReason.ANIMAL_WILDLIFE,
            notes="Stray dog triggered perimeter fence motion sensor.",
            classified_by="operator_ali",
        )
        updated = incident_service.mark_false_alarm("inc_fa_01", fa)
        assert updated.status == IncidentStatus.FALSE_ALARM.value
        assert updated.details["false_alarm"]["reason"] == "ANIMAL_WILDLIFE"
        assert "dog triggered" in updated.details["false_alarm"]["notes"]

        audits = incident_service.get_audit_history("inc_fa_01")
        assert len(audits) == 1
        assert audits[0].new_status == IncidentStatus.FALSE_ALARM.value

    def test_reject_illegal_transitions(self, incident_service):
        _create_sample_incident(incident_service, "inc_err_01")
        incident_service.resolve_incident(
            "inc_err_01",
            IncidentResolutionInfo(resolved_by="op_1", summary="Resolved directly"),
        )

        # Attempting to re-open or dispatch on a RESOLVED incident must raise InvalidIncidentTransitionError
        with pytest.raises(InvalidIncidentTransitionError) as exc_info:
            incident_service.dispatch_guard(
                "inc_err_01",
                GuardDispatchInfo(guard_callsign="PATROL-1", target_zone="zone_buffer"),
            )
        assert "Cannot move from 'RESOLVED' to 'GUARD_DISPATCHED'" in str(exc_info.value)

    def test_nonexistent_incident_raises_key_error(self, incident_service):
        with pytest.raises(KeyError):
            incident_service.verify_incident("non_existent_id", operator_id="op_1")


class TestIncidentHooksAndMetrics:
    """Tests for observer hooks and operational lifecycle analytics."""

    def test_lifecycle_observer_hook(self, incident_service):
        events_received = []

        class TestHook(IncidentLifecycleHook):
            def on_transition(self, event: IncidentTransitionEvent) -> None:
                events_received.append(event)

        incident_service.register_hook(TestHook())

        _create_sample_incident(incident_service, "inc_hook_test")
        incident_service.verify_incident("inc_hook_test", operator_id="operator_hook")

        assert len(events_received) == 1
        ev = events_received[0]
        assert ev.incident_id == "inc_hook_test"
        assert ev.previous_status == IncidentStatus.DETECTED
        assert ev.new_status == IncidentStatus.VERIFIED
        assert ev.operator_id == "operator_hook"

    def test_lifecycle_metrics_aggregation(self, incident_service):
        _create_sample_incident(incident_service, "m_01", threat_level="P0")
        _create_sample_incident(incident_service, "m_02", threat_level="P1")
        _create_sample_incident(incident_service, "m_03", threat_level="P2")

        # Verify m_01 and dispatch
        incident_service.verify_incident("m_01", "op_1")
        incident_service.dispatch_guard(
            "m_01",
            GuardDispatchInfo(guard_callsign="UNIT-1", target_zone="Z1"),
        )

        # Mark m_02 as false alarm
        incident_service.mark_false_alarm(
            "m_02",
            FalseAlarmRequest(
                operator_id="op_2",
                reason=FalseAlarmReason.WEATHER_ENVIRONMENTAL,
                notes="Tree branch swayed by storm",
            ),
        )

        metrics = incident_service.get_lifecycle_metrics()
        assert metrics["total_incidents"] == 3
        assert metrics["status_breakdown"][IncidentStatus.GUARD_DISPATCHED.value] == 1
        assert metrics["status_breakdown"][IncidentStatus.FALSE_ALARM.value] == 1
        assert metrics["status_breakdown"][IncidentStatus.DETECTED.value] == 1
        assert metrics["guard_dispatches_total"] >= 1
        assert metrics["false_alarm_taxonomy"].get("WEATHER_ENVIRONMENTAL") == 1
