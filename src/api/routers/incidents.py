"""Tactical Incident Lifecycle and Guard Dispatch Router."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query, status
from fastapi import Request
from fastapi.responses import HTMLResponse
from urllib.parse import quote
from src.api.evidence import evidence_candidate, evidence_response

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
from src.agents.tactical_soc_agent import tactical_agent
from src.api.websocket_manager import ws_manager
import asyncio
import logging

logger = logging.getLogger("incidents_router")
router = APIRouter(prefix="/incidents", tags=["Incidents"])
incident_service = IncidentService(db=db_manager)


def _web_image_path(incident_id: str, raw_path: Optional[str], is_thumb: bool = False) -> str:
    if not raw_path:
        return ""
    suffix = "thumbnail" if is_thumb else "snapshot"
    return f"/api/v1/incidents/{quote(incident_id, safe='')}/{suffix}"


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
        video_clip_path=f"/api/v1/incidents/{quote(rec.id, safe='')}/clip" if rec.video_clip_path else rec.video_clip_path,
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
    return incident_service.db.list_incident_events(incident_id)


@router.get("/{incident_id}/dossier")
def get_incident_dossier(incident_id: str, request: Request) -> Dict[str, Any]:
    """Retrieve structured cryptographic forensic dossier with SHA-256 chain of custody."""
    dossier = incident_service.get_dossier(incident_id, snapshot_resolver=_dossier_resolver(request))
    if dossier is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    return dossier


@router.get("/{incident_id}/dossier/html", response_class=HTMLResponse)
def get_incident_dossier_html(incident_id: str, request: Request):
    """Generate standalone, court-admissible HTML forensic dossier with embedded evidence."""
    html_content = incident_service.get_dossier_html(incident_id, snapshot_resolver=_dossier_resolver(request))
    if html_content is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    return HTMLResponse(content=html_content, headers={
        "Content-Security-Policy": "sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'",
        "Cache-Control": "private, no-store",
    })


def _dossier_resolver(request: Request):
    def resolve(location: str) -> str:
        path = evidence_candidate(request.app.state.evidence_root, location)
        if path is None:
            raise HTTPException(404, "Dossier evidence is unavailable")
        return str(path)
    return resolve


def _resolve_actual_incident_id(incident_id: str) -> str:
    """Resilient lookup for formatted IDs like INC-2026-001 to resolve real DB ID."""
    actual_id = incident_id
    if actual_id.startswith("INC-"):
        # Check if record with exact formatted ID exists in DB
        existing = incident_service.get_incident(actual_id)
        if existing:
            return actual_id
        suffix = actual_id.split("-")[-1].lstrip("0")
        with incident_service.db.get_connection() as conn:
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
def dispatch_all_active_incidents(request: Request):
    """Dispatch and clear all currently active (DETECTED, VERIFIED) incidents."""
    count = request.app.state.database.dispatch_all_incidents(request.state.principal.username)
    return {"ok": True, "dispatched_count": count}


@router.post("/resolve-all")
def resolve_all_active_incidents(request: Request):
    """Resolve and clear all currently active (DETECTED, VERIFIED, GUARD_DISPATCHED) incidents."""
    count = request.app.state.database.resolve_all_incidents(request.state.principal.username)
    return {"ok": True, "resolved_count": count}


@router.post("/deduplicate")
def deduplicate_incidents(request: Request):
    """Prune repetitive loop/replayed incidents from the database."""
    count = request.app.state.database.deduplicate_incidents()
    return {"ok": True, "pruned_count": count}


@router.post("/{incident_id}/verify", response_model=IncidentResponse)
def verify_incident(incident_id: str, dto: VerifyIncidentDTO, request: Request):
    """Operator visually confirms physical threat (DETECTED -> VERIFIED)."""
    try:
        actual_id = _resolve_actual_incident_id(incident_id)
        existing = incident_service.get_incident(actual_id)
        if existing and existing.status in ("VERIFIED", "GUARD_DISPATCHED", "RESOLVED"):
            return _to_incident_response(existing)

        updated = incident_service.verify_incident(
            incident_id=actual_id,
            operator_id=request.state.principal.username,
            notes=dto.notes,
        )
        return _to_incident_response(updated)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    except InvalidIncidentTransitionError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{incident_id}/dispatch", response_model=IncidentResponse)
async def dispatch_guard(incident_id: str, dto: DispatchGuardDTO, request: Request):
    """Dispatch tactical guard patrol to breach location (VERIFIED -> GUARD_DISPATCHED)."""
    try:
        actual_id = incident_id
        existing = incident_service.get_incident(actual_id)
        if existing and existing.status == "GUARD_DISPATCHED":
            return _to_incident_response(existing)

        if existing is None:
            raise KeyError(actual_id)
        team = tactical_agent.find_assigned_team_for_camera(existing.camera_id)
        req = DispatchGuardRequest(
            guard_callsign=dto.guard_callsign,
            operator_id=request.state.principal.username,
            target_zone=dto.target_zone,
            guard_name=dto.guard_name,
            instructions=dto.instructions,
            estimated_arrival_minutes=dto.estimated_arrival_minutes,
            contact_channel=dto.contact_channel or team.radio_channel,
            priority=dto.priority,
            notes=dto.notes,
        )
        updated = incident_service.dispatch_guard(
            incident_id=actual_id, dispatch_info=req, team_id=team.team_id,
        )
        tactical_agent.update_team_status(team.team_id, "RESPONDING")
        if dto.broadcast_radio:
            await ws_manager.broadcast_json({
                "type": "AGENT_WIRELESS_DISPATCH", **updated.details["dispatch_record"],
            })

        return _to_incident_response(updated)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    except InvalidIncidentTransitionError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{incident_id}/resolve", response_model=IncidentResponse)
def resolve_incident(incident_id: str, dto: ResolveIncidentDTO, request: Request):
    """Conclude an incident and confirm perimeter secured (GUARD_DISPATCHED -> RESOLVED)."""
    try:
        actual_id = _resolve_actual_incident_id(incident_id)
        existing = incident_service.get_incident(actual_id)
        if existing and existing.status in ("RESOLVED", "FALSE_ALARM"):
            return _to_incident_response(existing)

        req = ResolveIncidentRequest(
            operator_id=request.state.principal.username,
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
def mark_false_alarm(incident_id: str, dto: FalseAlarmDTO, request: Request):
    """Classify an incident as a false alarm with standardized taxonomy."""
    try:
        req = FalseAlarmRequest(
            operator_id=request.state.principal.username,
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
def get_incident_snapshot(incident_id: str, request: Request):
    """Serve evidence snapshot image file for an incident."""
    rec = incident_service.get_incident(incident_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    return evidence_response(request.app.state.evidence_root, rec.snapshot_path, rec.thumbnail_path)


@router.get("/{incident_id}/thumbnail")
def get_incident_thumbnail(incident_id: str, request: Request):
    """Serve intruder crop thumbnail image file for an incident."""
    rec = incident_service.get_incident(incident_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    return evidence_response(request.app.state.evidence_root, rec.thumbnail_path, rec.snapshot_path)


@router.get("/{incident_id}/clip")
def get_incident_clip(incident_id: str, request: Request):
    rec = incident_service.get_incident(incident_id)
    if not rec:
        raise HTTPException(404, "Incident not found")
    return evidence_response(request.app.state.evidence_root, rec.video_clip_path)

