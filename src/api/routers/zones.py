"""Perimeter Spatial Zones Management Router."""

from __future__ import annotations

from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query, status

from src.api.schemas import ZoneCreateDTO, ZoneResponse
from src.storage.db_manager import db_manager
from src.storage.models import ZoneRecord

router = APIRouter(prefix="/zones", tags=["Zones"])


def _to_zone_response(rec: ZoneRecord) -> ZoneResponse:
    return ZoneResponse(
        id=rec.id,
        camera_id=rec.camera_id,
        name=rec.name,
        description=rec.description,
        coordinate_mode=rec.coordinate_mode,
        zone_type=rec.zone_type,
        security_level=rec.security_level,
        max_dwell_seconds=rec.max_dwell_seconds,
        max_occupancy=rec.max_occupancy,
        polygon=rec.polygon,
        color=rec.color,
        active=rec.active,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


@router.get("", response_model=List[ZoneResponse])
def list_zones(
    camera_id: Optional[str] = Query(default=None, description="Filter by camera ID"),
    active_only: bool = Query(default=False, description="Filter only active zones"),
):
    """List perimeter security zones."""
    records = db_manager.list_zones(camera_id=camera_id, active_only=active_only)
    return [_to_zone_response(r) for r in records]


@router.post("", response_model=ZoneResponse, status_code=status.HTTP_201_CREATED)
def register_zone(dto: ZoneCreateDTO):
    """Register or update a perimeter defense spatial zone."""
    rec = ZoneRecord(
        id=dto.id,
        name=dto.name,
        camera_id=dto.camera_id,
        description=dto.description,
        coordinate_mode=dto.coordinate_mode,
        zone_type=dto.zone_type,
        security_level=dto.security_level,
        max_dwell_seconds=dto.max_dwell_seconds,
        max_occupancy=dto.max_occupancy,
        polygon=dto.polygon,
        color=dto.color,
        active=dto.active,
    )
    db_manager.register_zone(rec)
    saved = db_manager.get_zone(rec.id)
    assert saved is not None
    return _to_zone_response(saved)


@router.get("/{zone_id}", response_model=ZoneResponse)
def get_zone(zone_id: str):
    """Retrieve details for a specific perimeter zone."""
    rec = db_manager.get_zone(zone_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Zone '{zone_id}' not found.")
    return _to_zone_response(rec)


@router.delete("/{zone_id}", status_code=status.HTTP_200_OK)
def delete_zone(zone_id: str):
    """Delete a perimeter zone."""
    deleted = db_manager.delete_zone(zone_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Zone '{zone_id}' not found.")
    return {"zone_id": zone_id, "deleted": True}
