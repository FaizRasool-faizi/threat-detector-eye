"""Pydantic Data Transfer Objects (DTOs) for the Perimeter Awareness REST & WebSocket API."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# =============================================================================
# 1. CAMERA DTOs
# =============================================================================

class CameraCreateDTO(BaseModel):
    """Payload to register a new camera."""

    id: str = Field(..., min_length=1, max_length=64, description="Unique camera ID")
    name: str = Field(..., min_length=1, max_length=128, description="Camera friendly name")
    stream_url: str = Field(..., min_length=1, description="Primary RTSP/HTTP/file stream URL")
    location: str = Field(default="", max_length=128, description="Physical installation location")
    sub_stream_url: str = Field(default="", description="Low-bandwidth substream URL")
    source_type: str = Field(default="rtsp", description="Source format: rtsp, webcam, file")
    fps_target: float = Field(default=25.0, ge=1.0, le=120.0)
    is_enabled: bool = Field(default=True)
    configuration: Dict[str, Any] = Field(default_factory=dict)


class CameraUpdateDTO(BaseModel):
    """Payload for partial camera updates."""

    name: Optional[str] = None
    location: Optional[str] = None
    stream_url: Optional[str] = None
    sub_stream_url: Optional[str] = None
    source_type: Optional[str] = None
    status: Optional[str] = None
    fps_target: Optional[float] = Field(default=None, ge=1.0, le=120.0)
    is_enabled: Optional[bool] = None
    configuration: Optional[Dict[str, Any]] = None


class CameraResponse(BaseModel):
    """Camera entity response."""

    id: str
    name: str
    location: str
    stream_url: str
    sub_stream_url: str
    source_type: str
    status: str
    fps_target: float
    is_enabled: bool
    configuration: Dict[str, Any]
    created_at: str
    updated_at: str


class CameraProbeResponse(BaseModel):
    """Connection probe diagnostic response."""

    camera_id: str
    source_url: str
    is_online: bool
    width: int
    height: int
    native_fps: float
    latency_ms: float
    codec: str
    error_message: Optional[str] = None


class CameraProbeUrlDTO(BaseModel):
    """Probe an arbitrary RTSP/HTTP/file source before registering it."""

    stream_url: str = Field(..., min_length=1, description="RTSP/HTTP/file URL or webcam index")


# =============================================================================
# 2. ZONE DTOs
# =============================================================================

class ZoneCreateDTO(BaseModel):
    """Payload to register a perimeter zone."""

    id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=128)
    camera_id: Optional[str] = None
    description: str = ""
    coordinate_mode: str = "normalized"
    zone_type: str = "transit"
    security_level: str = "NORMAL"
    max_dwell_seconds: float = 15.0
    max_occupancy: int = 5
    polygon: List[List[float]] = Field(..., min_length=3, description="List of [x, y] coordinates")
    color: List[int] = Field(default=[0, 220, 0], min_length=3, max_length=3)
    active: bool = True


class ZoneResponse(BaseModel):
    """Zone entity response."""

    id: str
    camera_id: Optional[str]
    name: str
    description: str
    coordinate_mode: str
    zone_type: str
    security_level: str
    max_dwell_seconds: float
    max_occupancy: int
    polygon: List[List[float]]
    color: List[int]
    active: bool
    created_at: str
    updated_at: str


# =============================================================================
# 3. TRIPWIRE DTOs
# =============================================================================

class TripwireCreateDTO(BaseModel):
    """Payload to register a virtual tripwire."""

    id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=128)
    camera_id: Optional[str] = None
    description: str = ""
    coordinate_mode: str = "normalized"
    line_coordinates: List[List[float]] = Field(..., min_length=2, description="List of [x, y] points")
    directional_vector: str = "INBOUND"
    severity: str = "HIGH"
    active: bool = True


class TripwireResponse(BaseModel):
    """Tripwire entity response."""

    id: str
    camera_id: Optional[str]
    name: str
    description: str
    coordinate_mode: str
    line_coordinates: List[List[float]]
    directional_vector: str
    severity: str
    active: bool
    created_at: str
    updated_at: str


# =============================================================================
# 4. INCIDENT & LIFECYCLE DTOs
# =============================================================================

class IncidentResponse(BaseModel):
    """Perimeter incident response."""

    id: str
    event_type: str
    timestamp: float
    camera_id: Optional[str]
    zone_id: Optional[str]
    tripwire_id: Optional[str]
    threat_level: str
    threat_score: float
    object_class: str
    track_id: Optional[int]
    confidence: float
    status: str
    snapshot_path: str
    thumbnail_path: str
    video_clip_path: str
    details: Dict[str, Any]
    incident_key: Optional[str] = None
    first_detected_at: Optional[float] = None
    last_detected_at: Optional[float] = None
    resolved_at: Optional[str] = None
    created_at: str
    updated_at: str


class IncidentSearchResponse(BaseModel):
    """Forensic incident search result with pagination metadata."""

    total: int
    items: List[IncidentResponse]
    limit: int
    offset: int


class IncidentAuditResponse(BaseModel):
    """Incident audit log entry response."""

    id: Optional[int]
    incident_id: str
    operator_id: str
    previous_status: str
    new_status: str
    notes: str
    timestamp: str


class VerifyIncidentDTO(BaseModel):
    """Payload to verify an incident."""

    operator_id: str
    notes: str = "Operator verified visual intrusion"


class DispatchGuardDTO(BaseModel):
    """Payload to dispatch tactical guard patrol."""

    guard_callsign: str
    operator_id: str
    target_zone: Optional[str] = None
    guard_name: Optional[str] = None
    instructions: Optional[str] = None
    estimated_arrival_minutes: Optional[float] = None
    contact_channel: str = "RADIO-CH-1"
    priority: str = "P0"
    notes: str = ""
    broadcast_radio: bool = True


class ResolveIncidentDTO(BaseModel):
    """Payload to conclude an incident."""

    operator_id: str
    summary: str
    actions_taken: List[str] = Field(default_factory=list)
    perimeter_status: str = "SECURED"
    notes: str = ""


class FalseAlarmDTO(BaseModel):
    """Payload to classify incident as false alarm."""

    operator_id: str
    reason: str
    notes: str


# =============================================================================
# 5. ANALYTICS & SYSTEM DTOs
# =============================================================================

class LifecycleMetricsResponse(BaseModel):
    """High-level operational lifecycle metrics."""

    total_incidents: int
    status_breakdown: Dict[str, int]
    threat_breakdown: Dict[str, int]
    guard_dispatches_total: int
    active_threats: int
    false_alarm_taxonomy: Dict[str, int]


class SystemHealthResponse(BaseModel):
    """System overall health status."""

    status: str
    version: str = "2.0.0"
    active_cameras: int
    database_connected: bool
    gpu_available: bool
