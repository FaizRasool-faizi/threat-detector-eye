"""FastAPI Router for Tactical SOC AI Agents and Wireless Radio Comms."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from uuid import uuid4

from src.agents.tactical_soc_agent import WirelessDispatchRecord, tactical_agent
from src.api.websocket_manager import ws_manager
from src.dispatch import simulated_dispatch
from src.incidents.incident_service import IncidentService
from src.incidents.schemas import FalseAlarmRequest, InvalidIncidentTransitionError, ResolveIncidentRequest

router = APIRouter(prefix="/agents", tags=["Tactical AI SOC Agents"])


class ManualDispatchDrillRequest(BaseModel):
    """Payload to trigger an agent wireless dispatch drill."""

    camera_id: str = Field(default="cam-04", description="Target camera identifier")
    threat_class: str = Field(default="WEAPON", description="WEAPON, VEHICLE, RESTRICTED_ZONE, OBJECT")
    severity: str = Field(default="P0", description="P0, P1, P2")
    message: Optional[str] = Field(default=None, description="Optional custom alert message")


@router.get("/status")
def get_agent_status(request: Request) -> Dict[str, Any]:
    """Retrieve operational health, mode, and statistics for the Tactical SOC AI Agent."""
    database = request.app.state.database
    latest = database.list_dispatches(1)
    return {**tactical_agent.get_status(), "mode": "SIMULATION", "delivery_mode": "simulation",
            "total_dispatches": database.dispatch_count(), "last_dispatch": latest[0] if latest else None}


@router.get("/duty-roster")
@router.get("/teams")
def get_duty_roster() -> List[Dict[str, Any]]:
    """Retrieve the active duty roster and radio channel frequencies of field security teams."""
    return tactical_agent.get_duty_roster()


@router.get("/dispatches")
def get_dispatches(request: Request, limit: int = Query(default=50, ge=1, le=200)) -> List[Dict[str, Any]]:
    """Retrieve durable simulated dispatch receipts."""
    return request.app.state.database.list_dispatches(limit)


@router.post("/dispatch-manual")
@router.post("/dispatch/manual")
async def trigger_manual_dispatch(req: ManualDispatchDrillRequest, request: Request) -> Dict[str, Any]:
    """Record a manual drill and notify authenticated consoles."""
    database = request.app.state.database
    if database.get_camera(req.camera_id) is None:
        raise HTTPException(404, "Camera not found")
    team = tactical_agent.find_assigned_team_for_camera(req.camera_id)
    record = simulated_dispatch(
        operator_id=request.state.principal.username, camera_id=req.camera_id,
        channel=team.radio_channel, callsign=team.callsign, team_id=team.team_id,
        officer=team.lead_officer, threat_level=req.severity, threat_class=req.threat_class,
        message=req.message or "Operator started a drill.",
    )
    database.save_dispatch(record)
    tactical_agent.update_team_status(team.team_id, "RESPONDING")
    await ws_manager.broadcast_json({"type": "AGENT_WIRELESS_DISPATCH", **record})
    return {"status": "DISPATCH_SIMULATED", "record": record}


class GuardDebriefRequest(BaseModel):
    """Payload submitted by field squad lead or operator following target interdiction."""

    dispatch_id: str = Field(description="Associated wireless dispatch record ID (e.g. DSP-101)")
    resolution: str = Field(
        default="TARGET_APPREHENDED",
        description="TARGET_APPREHENDED, FALSE_ALARM_VERIFIED, SUSPECT_FLED, ESCALATION_REQUIRED",
    )
    guard_notes: str = Field(default="Suspect neutralized, sector boundary secure.", description="Field report findings")
    action_taken: str = Field(default="Standard tactical interdiction procedure executed.", description="Summary of action taken")
    officer_name: Optional[str] = Field(default=None, description="Name of reporting officer")
    incident_id: Optional[str] = Field(default=None, description="Database incident ID to automatically close")


@router.post("/debrief")
async def submit_guard_debrief(req: GuardDebriefRequest, request: Request) -> Dict[str, Any]:
    """Submit field patrol post-incident debriefing, conclude incident, and generate After-Action Report (AAR)."""
    database = request.app.state.database
    operator = request.state.principal.username
    record = database.get_dispatch(req.dispatch_id)
    if record is None:
        raise HTTPException(404, "Dispatch receipt not found")
    incident_id = record["incident_id"]
    if req.incident_id and req.incident_id != incident_id:
        raise HTTPException(409, "Dispatch belongs to a different incident")
    if incident_id:
        service = IncidentService(db=database)
        incident = service.get_incident(incident_id)
        try:
            if incident and incident.status not in {"RESOLVED", "FALSE_ALARM"}:
                if req.resolution == "FALSE_ALARM_VERIFIED":
                    service.mark_false_alarm(incident_id, FalseAlarmRequest(
                        operator_id=operator, reason="OTHER", notes=req.guard_notes,
                    ))
                else:
                    service.resolve_incident(incident_id, ResolveIncidentRequest(
                        operator_id=operator, summary=req.guard_notes, actions_taken=[req.action_taken],
                    ))
        except InvalidIncidentTransitionError as exc:
            raise HTTPException(409, str(exc)) from exc
    report = tactical_agent.submit_guard_debrief(
        dispatch_id=req.dispatch_id,
        resolution=req.resolution,
        guard_notes=req.guard_notes,
        action_taken=req.action_taken,
        officer_name=req.officer_name,
        dispatch_record=WirelessDispatchRecord(**{
            key: value for key, value in record.items() if key in WirelessDispatchRecord.__dataclass_fields__
        }),
    )
    report_payload = database.acknowledge_dispatch(req.dispatch_id, operator, {
        **report.to_dict(), "report_id": "AAR-" + uuid4().hex, "incident_id": incident_id,
        "operator_id": operator, "delivery_mode": "simulation",
    })

    # Broadcast debrief completion event across WebSockets so consoles refresh their status
    await ws_manager.broadcast_json({
        "type": "AGENT_DEBRIEF_COMPLETED",
        "report": report_payload,
    })

    return {
        "status": "AAR_COMPILED",
        "report": report_payload,
    }


@router.get("/reports")
def get_after_action_reports(request: Request, limit: int = Query(default=50, ge=1, le=200)) -> List[Dict[str, Any]]:
    """Retrieve history of completed After-Action Reports (AAR)."""
    return request.app.state.database.list_dispatch_debriefs(limit)


class TeamStatusUpdateRequest(BaseModel):
    """Payload to update an on-duty squad's operational status."""

    status: str = Field(description="ON_PATROL, STANDBY, RESPONDING, ENGAGED")


@router.post("/teams/{team_id}/status")
async def update_duty_team_status(team_id: str, req: TeamStatusUpdateRequest) -> Dict[str, Any]:
    """Update field squad status and broadcast to tactical console."""
    updated = tactical_agent.update_team_status(team_id, req.status)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Team '{team_id}' not found in duty roster.")

    await ws_manager.broadcast_json({
        "type": "TEAM_STATUS_UPDATED",
        "team": updated.to_dict(),
    })

    return {
        "status": "STATUS_UPDATED",
        "team": updated.to_dict(),
    }

