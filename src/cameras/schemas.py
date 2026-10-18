"""Data schemas for camera registration, update, and connectivity probing."""

from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class CameraCreateRequest:
    """Payload to register a new camera in the multi-camera registry."""

    id: str
    name: str
    stream_url: str
    location: str = ""
    sub_stream_url: str = ""
    source_type: str = "rtsp"  # "rtsp", "webcam", "file"
    fps_target: float = 25.0
    is_enabled: bool = True
    configuration: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CameraUpdateRequest:
    """Payload to update an existing camera registration."""

    name: Optional[str] = None
    location: Optional[str] = None
    stream_url: Optional[str] = None
    sub_stream_url: Optional[str] = None
    source_type: Optional[str] = None
    status: Optional[str] = None
    fps_target: Optional[float] = None
    is_enabled: Optional[bool] = None
    configuration: Optional[Dict[str, Any]] = None


@dataclass
class CameraConnectionProbeResult:
    """Diagnostic outcome of probing camera reachability and stream health."""

    camera_id: str
    source_url: str
    is_online: bool
    width: int = 0
    height: int = 0
    native_fps: float = 0.0
    latency_ms: float = 0.0
    codec: str = ""
    error_message: Optional[str] = None
