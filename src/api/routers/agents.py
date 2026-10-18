"""FastAPI Router for Tactical SOC AI Agents and Wireless Radio Comms."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from src.agents.tactical_soc_agent import tactical_agent
from src.api.websocket_manager import ws_manager

router = APIRouter(prefix="/agents", tags=["Tactical AI SOC Agents"])


class ManualDispatchDrillRequest(BaseModel):
    """Payload to trigger an agent wireless dispatch drill."""

    camera_id: str = Field(default="cam-04", description="Target camera identifier")
    threat_class: str = Field(default="WEAPON", description="WEAPON, VEHICLE, RESTRICTED_ZONE, OBJECT")
    severity: str = Field(default="P0", description="P0, P1, P2")
    message: Optional[str] = Field(default=None, description="Optional custom alert message")


@router.get("/status")
def get_agent_status() -> Dict[str, Any]:
    """Retrieve operational health, mode, and statistics for the Tactical SOC AI Agent."""
    return tactical_agent.get_status()


@router.get("/duty-roster")
@router.get("/teams")
def get_duty_roster() -> List[Dict[str, Any]]:
    """Retrieve the active duty roster and radio channel frequencies of field security teams."""
    return tactical_agent.get_duty_roster()


@router.get("/dispatches")
def get_dispatches(limit: int = Query(default=50, ge=1, le=200)) -> List[Dict[str, Any]]:
    """Retrieve recent history of autonomous wireless radio dispatches."""
    return tactical_agent.get_dispatches(limit=limit)


@router.post("/dispatch-manual")
@router.post("/dispatch/manual")
async def trigger_manual_dispatch(req: ManualDispatchDrillRequest) -> Dict[str, Any]:
    """Simulate a tactical agent wireless dispatch drill and broadcast via WebSockets."""
    is_armed = req.threat_class == "WEAPON"
    is_tripwire = req.threat_class == "TRIPWIRE_BREACH"

    record = tactical_agent.evaluate_and_dispatch(
        camera_id=req.camera_id,
        event_type="SIMULATED_DRILL",
        severity=req.severity,
        object_class="gun" if is_armed else ("car" if req.threat_class == "VEHICLE" else "person"),
        track_id=999,
        zone_name="Zone A: West Critical Asset Depot",
        zone_tier="RESTRICTED_CORE",
        is_armed=is_armed,
        weapon_type="HANDGUN" if is_armed else None,
        is_tripwire=is_tripwire,
        tripwire_name="TW-01 North Laser Fence" if is_tripwire else None,
        speed_kmh=6.4,
        dwell_seconds=12.0,
    )

    if record is None:
        # If cooldown blocked, force a fresh dispatch ID for manual drill
        team = tactical_agent.find_assigned_team_for_camera(req.camera_id)
        dispatch_num = len(tactical_agent.dispatch_history) + 101
        import time

        now = time.time()
        iso_str = time.strftime("%H:%M:%S Zulu", time.gmtime(now))
        radio_text = (
            f"[TACTICAL WIRELESS DISPATCH // {team.radio_channel}] "
            f"MANUAL DRILL: ALL STATIONS BREAK-BREAK. THIS IS {tactical_agent.agent_id} SOC AI-AGENT. "
            f"PRIORITY DRILL TRANSMISSION TO {team.callsign} ({team.lead_officer}). "
            f"SECTOR: {req.camera_id.upper()} | DRILL CLASSIFICATION: {req.threat_class}. "
            f"ACKNOWLEDGE RECEIPT OVER."
        )
        from src.agents.tactical_soc_agent import WirelessDispatchRecord

        record = WirelessDispatchRecord(
            dispatch_id=f"DSP-MANUAL-{dispatch_num}",
            timestamp=now,
            iso_time=iso_str,
            camera_id=req.camera_id,
            sector=req.camera_id.upper(),
            threat_level=req.severity,
            threat_class=req.threat_class,
            target_track_id=999,
            recipient_team_id=team.team_id,
            recipient_callsign=team.callsign,
            recipient_officer=team.lead_officer,
            radio_channel=f"{team.radio_channel} ({team.radio_freq})",
            radio_transmission_text=radio_text,
            siren_tone=(
                "WEAPON_WARBLE"
                if is_armed
                else (
                    "VEHICLE_KLAXON"
                    if req.threat_class == "VEHICLE"
                    else ("OBJECT_SONAR" if req.threat_class == "OBJECT" else "RESTRICTED_WAIL")
                )
            ),
            status="TRANSMITTED",
        )
        tactical_agent.dispatch_history.append(record)

    # Broadcast via WebSocket so all connected operator consoles immediately hear the radio chirp & siren
    broadcast_data = {
        "type": "AGENT_WIRELESS_DISPATCH",
        **record.to_dict(),
    }
    await ws_manager.broadcast_json(broadcast_data)

    return {
        "status": "DISPATCH_TRANSMITTED",
        "record": record.to_dict(),
    }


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
async def submit_guard_debrief(req: GuardDebriefRequest) -> Dict[str, Any]:
    """Submit field patrol post-incident debriefing, conclude incident, and generate After-Action Report (AAR)."""
    report = tactical_agent.submit_guard_debrief(
        dispatch_id=req.dispatch_id,
        resolution=req.resolution,
        guard_notes=req.guard_notes,
        action_taken=req.action_taken,
        officer_name=req.officer_name,
        incident_id=req.incident_id,
    )

    # Broadcast debrief completion event across WebSockets so consoles refresh their status
    await ws_manager.broadcast_json({
        "type": "AGENT_DEBRIEF_COMPLETED",
        "report": report.to_dict(),
    })

    return {
        "status": "AAR_COMPILED",
        "report": report.to_dict(),
    }


@router.get("/reports")
def get_after_action_reports(limit: int = Query(default=50, ge=1, le=200)) -> List[Dict[str, Any]]:
    """Retrieve history of completed After-Action Reports (AAR)."""
    return tactical_agent.get_after_action_reports(limit=limit)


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

