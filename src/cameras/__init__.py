"""Multi-camera registry and lifecycle management module."""

from src.cameras.camera_manager import CameraManager
from src.cameras.schemas import (
    CameraConnectionProbeResult,
    CameraCreateRequest,
    CameraUpdateRequest,
)
from src.cameras.tamper_detector import (
    CameraTamperDetector,
    TamperDiagnosticResult,
    TamperType,
)

__all__ = [
    "CameraConnectionProbeResult",
    "CameraCreateRequest",
    "CameraManager",
    "CameraTamperDetector",
    "CameraUpdateRequest",
    "TamperDiagnosticResult",
    "TamperType",
]
