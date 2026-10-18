"""Virtual Directional Tripwires Management Router."""

from __future__ import annotations

from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query, status

from src.api.schemas import TripwireCreateDTO, TripwireResponse
from src.storage.db_manager import db_manager
from src.storage.models import TripwireRecord

router = APIRouter(prefix="/tripwires", tags=["Tripwires"])


def _to_tripwire_response(rec: TripwireRecord) -> TripwireResponse:
    return TripwireResponse(
        id=rec.id,
        camera_id=rec.camera_id,
        name=rec.name,
        description=rec.description,
        coordinate_mode=rec.coordinate_mode,
        line_coordinates=rec.line_coordinates,
        directional_vector=rec.directional_vector,
        severity=rec.severity,
        active=rec.active,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


@router.get("", response_model=List[TripwireResponse])
def list_tripwires(
    camera_id: Optional[str] = Query(default=None, description="Filter by camera ID"),
    active_only: bool = Query(default=False, description="Filter only active tripwires"),
):
    """List virtual perimeter tripwires."""
    records = db_manager.list_tripwires(camera_id=camera_id, active_only=active_only)
    return [_to_tripwire_response(r) for r in records]


@router.post("", response_model=TripwireResponse, status_code=status.HTTP_201_CREATED)
def register_tripwire(dto: TripwireCreateDTO):
    """Register or update a virtual directional tripwire."""
    rec = TripwireRecord(
        id=dto.id,
        name=dto.name,
        camera_id=dto.camera_id,
        description=dto.description,
        coordinate_mode=dto.coordinate_mode,
        line_coordinates=dto.line_coordinates,
        directional_vector=dto.directional_vector,
        severity=dto.severity,
        active=dto.active,
    )
    db_manager.register_tripwire(rec)
    saved = db_manager.get_tripwire(rec.id)
    assert saved is not None
    return _to_tripwire_response(saved)


@router.get("/{tripwire_id}", response_model=TripwireResponse)
def get_tripwire(tripwire_id: str):
    """Retrieve details for a specific virtual tripwire."""
    rec = db_manager.get_tripwire(tripwire_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Tripwire '{tripwire_id}' not found.")
    return _to_tripwire_response(rec)


@router.delete("/{tripwire_id}", status_code=status.HTTP_200_OK)
def delete_tripwire(tripwire_id: str):
    """Delete a virtual tripwire."""
    deleted = db_manager.delete_tripwire(tripwire_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Tripwire '{tripwire_id}' not found.")
    return {"tripwire_id": tripwire_id, "deleted": True}
