"""Tactical Incident Lifecycle and Guard Dispatch Router."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query, status
from pathlib import Path
from fastapi.responses import HTMLResponse, FileResponse
from src.utils.config_loader import get_project_root

from src.api.schemas import (
    DispatchGuardDTO,
    FalseAlarmDTO,
    IncidentAuditResponse,
    IncidentResponse,
    IncidentSearchResponse,
    ResolveIncidentDTO,
    VerifyIncidentDTO,
)
from src.incidents.incident_service import IncidentService
from src.incidents.schemas import (
    DispatchGuardRequest,
    FalseAlarmRequest,
    InvalidIncidentTransitionError,
    ResolveIncidentRequest,
    VerifyIncidentRequest,
)
from src.storage.db_manager import db_manager
from src.storage.models import IncidentRecord
from src.agents.tactical_soc_agent import tactical_agent, WirelessDispatchRecord
from src.api.websocket_manager import ws_manager
import asyncio
import time
import logging

logger = logging.getLogger("incidents_router")
router = APIRouter(prefix="/incidents", tags=["Incidents"])
incident_service = IncidentService(db=db_manager)


def _web_image_path(incident_id: str, raw_path: Optional[str], is_thumb: bool = False) -> str:
    if not raw_path:
        return ""
    norm = str(raw_path).replace("\\", "/")
    if "outputs/snapshots/" in norm:
        sub = norm.split("outputs/snapshots/")[1]
        return f"/outputs/snapshots/{sub}"
    return f"/api/v1/incidents/{incident_id}/thumbnail" if is_thumb else f"/api/v1/incidents/{incident_id}/snapshot"


def _to_incident_response(rec: IncidentRecord) -> IncidentResponse:
    snap = _web_image_path(rec.id, rec.snapshot_path, is_thumb=False)
    thumb = _web_image_path(rec.id, rec.thumbnail_path or rec.snapshot_path, is_thumb=True)
    return IncidentResponse(
        id=rec.id,
        event_type=rec.event_type,
        timestamp=rec.timestamp,
        camera_id=rec.camera_id,
        zone_id=rec.zone_id,
        tripwire_id=rec.tripwire_id,
        threat_level=rec.threat_level,
        threat_score=rec.threat_score,
        object_class=rec.object_class,
        track_id=rec.track_id,
        confidence=rec.confidence,
        status=rec.status,
        snapshot_path=snap,
        thumbnail_path=thumb,
        video_clip_path=rec.video_clip_path,
        details=rec.details,
        incident_key=rec.incident_key,
        first_detected_at=rec.first_detected_at,
        last_detected_at=rec.last_detected_at,
        resolved_at=rec.resolved_at,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


@router.get("", response_model=List[IncidentResponse])
def list_incidents(
    camera_id: Optional[str] = Query(default=None),
    zone_id: Optional[str] = Query(default=None),
    threat_level: Optional[str] = Query(default=None, description="P0, P1, P2, P3, P4"),
    status: Optional[str] = Query(default=None, description="DETECTED, VERIFIED, GUARD_DISPATCHED, RESOLVED, FALSE_ALARM"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    """Query and filter perimeter security incidents."""
    records = incident_service.list_incidents(
        camera_id=camera_id,
        zone_id=zone_id,
        threat_level=threat_level,
        status=status,
        limit=limit,
        offset=offset,
    )
    return [_to_incident_response(r) for r in records]


@router.get("/search", response_model=IncidentSearchResponse)
def search_incidents(
    query: Optional[str] = Query(default=None, description="Free text keyword search over ID, notes, zone, tripwire"),
    camera_id: Optional[str] = Query(default=None),
    zone_id: Optional[str] = Query(default=None),
    tripwire_id: Optional[str] = Query(default=None),
    threat_level: Optional[str] = Query(default=None, description="P0, P1, P2, P3, P4"),
    status: Optional[str] = Query(default=None, description="DETECTED, VERIFIED, GUARD_DISPATCHED, RESOLVED, FALSE_ALARM"),
    object_class: Optional[str] = Query(default=None, description="person, vehicle, animal, etc."),
    start_time: Optional[float] = Query(default=None, description="Start timestamp in unix epoch seconds"),
    end_time: Optional[float] = Query(default=None, description="End timestamp in unix epoch seconds"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    """Forensic multi-parameter incident search engine executing in <50ms."""
    records = incident_service.search_incidents(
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
    total = incident_service.count_search_incidents(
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
    return IncidentSearchResponse(
        total=total,
        items=[_to_incident_response(r) for r in records],
        limit=limit,
        offset=offset,
    )


@router.get("/{incident_id}", response_model=IncidentResponse)
def get_incident(incident_id: str):
    """Retrieve details for a specific incident."""
    rec = incident_service.get_incident(incident_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    return _to_incident_response(rec)


@router.get("/{incident_id}/audits", response_model=List[IncidentAuditResponse])
def get_incident_audits(incident_id: str):
    """Retrieve chronological audit trail for an incident."""
    rec = incident_service.get_incident(incident_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")

    audits = incident_service.get_audit_history(incident_id)
    return [
        IncidentAuditResponse(
            id=a.id,
            incident_id=a.incident_id,
            operator_id=a.operator_id,
            previous_status=a.previous_status,
            new_status=a.new_status,
            notes=a.notes,
            timestamp=a.timestamp,
        )
        for a in audits
    ]


@router.get("/{incident_id}/events")
def get_incident_events(incident_id: str) -> List[Dict[str, Any]]:
    """Return AI event summaries correlated with one operational incident."""
    if incident_service.get_incident(incident_id) is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    return db_manager.list_incident_events(incident_id)


@router.get("/{incident_id}/dossier")
def get_incident_dossier(incident_id: str) -> Dict[str, Any]:
    """Retrieve structured cryptographic forensic dossier with SHA-256 chain of custody."""
    dossier = incident_service.get_dossier(incident_id)
    if dossier is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    return dossier


@router.get("/{incident_id}/dossier/html", response_class=HTMLResponse)
def get_incident_dossier_html(incident_id: str):
    """Generate standalone, court-admissible HTML forensic dossier with embedded evidence."""
    html_content = incident_service.get_dossier_html(incident_id)
    if html_content is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    return HTMLResponse(content=html_content, media_type="text/html")


def _resolve_actual_incident_id(incident_id: str) -> str:
    """Resilient lookup for formatted IDs like INC-2026-001 to resolve real DB ID."""
    actual_id = incident_id
    if actual_id.startswith("INC-"):
        # Check if record with exact formatted ID exists in DB
        existing = incident_service.get_incident(actual_id)
        if existing:
            return actual_id
        suffix = actual_id.split("-")[-1].lstrip("0")
        with db_manager.get_connection() as conn:
            cur = conn.cursor()
            if suffix:
                cur.execute(
                    "SELECT id FROM incidents WHERE id LIKE ? OR id LIKE ? OR id LIKE ? ORDER BY timestamp DESC LIMIT 1",
                    (f"%_{suffix}", f"%_{suffix}_%", f"%{actual_id}%"),
                )
            else:
                cur.execute("SELECT id FROM incidents WHERE status IN ('DETECTED', 'VERIFIED') ORDER BY timestamp DESC LIMIT 1")
            row = cur.fetchone()
            if row:
                return row[0]
    return actual_id


@router.post("/dispatch-all")
def dispatch_all_active_incidents():
    """Dispatch and clear all currently active (DETECTED, VERIFIED) incidents."""
    count = db_manager.dispatch_all_incidents()
    return {"ok": True, "dispatched_count": count}


@router.post("/resolve-all")
def resolve_all_active_incidents():
    """Resolve and clear all currently active (DETECTED, VERIFIED, GUARD_DISPATCHED) incidents."""
    count = db_manager.resolve_all_incidents()
    return {"ok": True, "resolved_count": count}


@router.post("/deduplicate")
def deduplicate_incidents():
    """Prune repetitive loop/replayed incidents from the database."""
    count = db_manager.deduplicate_incidents()
    return {"ok": True, "pruned_count": count}


@router.post("/{incident_id}/verify", response_model=IncidentResponse)
def verify_incident(incident_id: str, dto: VerifyIncidentDTO):
    """Operator visually confirms physical threat (DETECTED -> VERIFIED)."""
    try:
        actual_id = _resolve_actual_incident_id(incident_id)
        existing = incident_service.get_incident(actual_id)
        if existing and existing.status in ("VERIFIED", "GUARD_DISPATCHED", "RESOLVED"):
            return _to_incident_response(existing)

        updated = incident_service.verify_incident(
            incident_id=actual_id,
            operator_id=dto.operator_id,
            notes=dto.notes,
        )
        return _to_incident_response(updated)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    except InvalidIncidentTransitionError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{incident_id}/dispatch", response_model=IncidentResponse)
async def dispatch_guard(incident_id: str, dto: DispatchGuardDTO):
    """Dispatch tactical guard patrol to breach location (VERIFIED -> GUARD_DISPATCHED)."""
    try:
        actual_id = _resolve_actual_incident_id(incident_id)
        existing = incident_service.get_incident(actual_id)
        if existing and existing.status == "GUARD_DISPATCHED":
            return _to_incident_response(existing)

        req = DispatchGuardRequest(
            guard_callsign=dto.guard_callsign,
            operator_id=dto.operator_id,
            target_zone=dto.target_zone,
            guard_name=dto.guard_name,
            instructions=dto.instructions,
            estimated_arrival_minutes=dto.estimated_arrival_minutes,
            contact_channel=dto.contact_channel,
            priority=dto.priority,
            notes=dto.notes,
        )
        updated = incident_service.dispatch_guard(incident_id=actual_id, dispatch_info=req)

        # Trigger Tactical SOC AI Agent wireless radio dispatch & WebSocket broadcast
        try:
            team = tactical_agent.find_assigned_team_for_camera(updated.camera_id)
            now = time.time()
            iso_str = time.strftime("%H:%M:%S Zulu", time.gmtime(now))
            dispatch_num = len(tactical_agent.dispatch_history) + 101
            details = updated.details or {}
            event_name = (updated.event_type or "security incident").replace("_", " ").lower()
            location = details.get("zone_name") or details.get("zone") or updated.zone_id or updated.camera_id
            target = f" Track {updated.track_id}." if updated.track_id is not None else ""
            radio_text = (
                f"[TACTICAL WIRELESS DISPATCH // {team.radio_channel}] "
                f"Incident {updated.id}: {event_name} reported in {location}, sector {updated.camera_id.upper()}. "
                f"Severity {updated.threat_level}.{target} "
                f"{team.callsign}, led by {team.lead_officer}, dispatched. Estimated arrival 2 minutes. Acknowledge, over."
            )
            rec = WirelessDispatchRecord(
                dispatch_id=f"DSP-INC-{dispatch_num}",
                timestamp=now,
                iso_time=iso_str,
                camera_id=updated.camera_id,
                sector=updated.camera_id.upper(),
                threat_level=updated.threat_level,
                threat_class="RESTRICTED_ZONE",
                target_track_id=updated.track_id or 0,
                recipient_team_id=team.team_id,
                recipient_callsign=team.callsign,
                recipient_officer=team.lead_officer,
                radio_channel=f"{team.radio_channel} ({team.radio_freq})",
                radio_transmission_text=radio_text,
                siren_tone="RESTRICTED_WAIL",
                status="TRANSMITTED",
            )
            tactical_agent.dispatch_history.append(rec)
            with tactical_agent._lock:
                team.status = "RESPONDING"

            if dto.broadcast_radio:
                await ws_manager.broadcast_json({
                    "type": "AGENT_WIRELESS_DISPATCH",
                    **rec.to_dict(),
                    "incident_id": updated.id,
                })
        except Exception as ex:
            logger.warning("Tactical agent wireless dispatch integration error: %s", ex)

        return _to_incident_response(updated)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    except InvalidIncidentTransitionError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{incident_id}/resolve", response_model=IncidentResponse)
def resolve_incident(incident_id: str, dto: ResolveIncidentDTO):
    """Conclude an incident and confirm perimeter secured (GUARD_DISPATCHED -> RESOLVED)."""
    try:
        actual_id = _resolve_actual_incident_id(incident_id)
        existing = incident_service.get_incident(actual_id)
        if existing and existing.status in ("RESOLVED", "FALSE_ALARM"):
            return _to_incident_response(existing)

        req = ResolveIncidentRequest(
            operator_id=dto.operator_id,
            summary=dto.summary,
            actions_taken=dto.actions_taken,
            perimeter_status=dto.perimeter_status,
            notes=dto.notes,
        )
        updated = incident_service.resolve_incident(incident_id=actual_id, resolution_info=req)
        return _to_incident_response(updated)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    except InvalidIncidentTransitionError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{incident_id}/false-alarm", response_model=IncidentResponse)
def mark_false_alarm(incident_id: str, dto: FalseAlarmDTO):
    """Classify an incident as a false alarm with standardized taxonomy."""
    try:
        req = FalseAlarmRequest(
            operator_id=dto.operator_id,
            reason=dto.reason,
            notes=dto.notes,
        )
        updated = incident_service.mark_false_alarm(incident_id=incident_id, false_alarm=req)
        return _to_incident_response(updated)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    except InvalidIncidentTransitionError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{incident_id}/snapshot")
def get_incident_snapshot(incident_id: str):
    """Serve evidence snapshot image file for an incident."""
    actual_id = _resolve_actual_incident_id(incident_id)
    rec = incident_service.get_incident(actual_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    target_path = rec.snapshot_path or rec.thumbnail_path
    if not target_path:
        raise HTTPException(status_code=404, detail="No snapshot registered for this incident.")
    path = Path(target_path)
    if not path.is_absolute():
        path = get_project_root() / path
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Snapshot file not found on disk: {target_path}")
    return FileResponse(str(path), media_type="image/jpeg")


@router.get("/{incident_id}/thumbnail")
def get_incident_thumbnail(incident_id: str):
    """Serve intruder crop thumbnail image file for an incident."""
    actual_id = _resolve_actual_incident_id(incident_id)
    rec = incident_service.get_incident(actual_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    target_path = rec.thumbnail_path or rec.snapshot_path
    if not target_path:
        raise HTTPException(status_code=404, detail="No thumbnail registered for this incident.")
    path = Path(target_path)
    if not path.is_absolute():
        path = get_project_root() / path
    if not path.exists():
        if rec.snapshot_path:
            alt_path = Path(rec.snapshot_path)
            if not alt_path.is_absolute():
                alt_path = get_project_root() / alt_path
            if alt_path.exists():
                return FileResponse(str(alt_path), media_type="image/jpeg")
        raise HTTPException(status_code=404, detail=f"Thumbnail file not found on disk: {target_path}")
    return FileResponse(str(path), media_type="image/jpeg")

