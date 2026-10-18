"""Camera Management and Stream Control Router."""

from __future__ import annotations

from typing import List, Optional
from urllib.parse import urlsplit, urlunsplit
from fastapi import APIRouter, HTTPException, Query, status

from src.api.schemas import (
    CameraCreateDTO,
    CameraProbeResponse,
    CameraProbeUrlDTO,
    CameraResponse,
    CameraUpdateDTO,
)
from src.cameras.camera_manager import CameraManager
from src.cameras.schemas import CameraCreateRequest, CameraUpdateRequest
from src.storage.db_manager import db_manager

router = APIRouter(prefix="/cameras", tags=["Cameras"])
camera_manager = CameraManager.get_instance(db=db_manager)


def _redact_source_url(url: str) -> str:
    """Keep probe responses useful without returning embedded camera credentials."""
    try:
        parts = urlsplit(url)
        if not parts.username and not parts.password:
            return url
        hostname = parts.hostname or ""
        if ":" in hostname and not hostname.startswith("["):
            hostname = f"[{hostname}]"
        if parts.port:
            hostname = f"{hostname}:{parts.port}"
        return urlunsplit((parts.scheme, hostname, parts.path, parts.query, parts.fragment))
    except ValueError:
        return "configured stream"


def _to_camera_response(record) -> CameraResponse:
    """Helper to convert CameraRecord to CameraResponse DTO."""
    return CameraResponse(
        id=record.id,
        name=record.name,
        location=record.location,
        stream_url=record.stream_url,
        sub_stream_url=record.sub_stream_url,
        source_type=record.source_type,
        status=record.status,
        fps_target=record.fps_target,
        is_enabled=record.is_enabled,
        configuration=record.configuration,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


@router.get("", response_model=List[CameraResponse])
def list_cameras(enabled_only: bool = Query(default=False, description="Filter only enabled cameras")):
    """List all registered perimeter cameras."""
    records = camera_manager.list_cameras(enabled_only=enabled_only)
    return [_to_camera_response(r) for r in records]


@router.post("", response_model=CameraResponse, status_code=status.HTTP_201_CREATED)
def register_camera(dto: CameraCreateDTO, autostart: bool = Query(default=False)):
    """Register a new camera in the persistent multi-camera registry."""
    req = CameraCreateRequest(
        id=dto.id,
        name=dto.name,
        stream_url=dto.stream_url,
        location=dto.location,
        sub_stream_url=dto.sub_stream_url,
        source_type=dto.source_type,
        fps_target=dto.fps_target,
        is_enabled=dto.is_enabled,
        configuration=dto.configuration,
    )
    rec = camera_manager.register_camera(req, autostart=autostart)
    return _to_camera_response(rec)


@router.post("/probe-url", response_model=CameraProbeResponse)
def probe_stream_url(dto: CameraProbeUrlDTO, timeout_seconds: float = Query(default=5.0)):
    """Probe any RTSP/HTTP/file URL before saving it to a camera slot."""
    probe = camera_manager.test_camera_connection(dto.stream_url, timeout_seconds=timeout_seconds)
    return CameraProbeResponse(
        camera_id=probe.camera_id,
        source_url=_redact_source_url(probe.source_url),
        is_online=probe.is_online,
        width=probe.width,
        height=probe.height,
        native_fps=probe.native_fps,
        latency_ms=probe.latency_ms,
        codec=probe.codec,
        error_message=probe.error_message,
    )


@router.get("/health-summary")
def cameras_health_summary():
    """Bulk camera health snapshot for SOC wall polling (status, FPS, latency)."""
    import time as _time

    records = camera_manager.list_cameras(enabled_only=False)
    cameras_out = []
    for rec in records:
        telem = camera_manager.get_camera_telemetry(rec.id)
        running = camera_manager.is_camera_running(rec.id)
        status = rec.status
        if running and telem is not None:
            worker_status = telem.status.value if hasattr(telem.status, "value") else str(telem.status)
            if worker_status == "STREAMING":
                status = "ONLINE"
            elif worker_status in ("RECONNECTING", "CONNECTING"):
                status = "DEGRADED"
            elif worker_status in ("DISCONNECTED", "STOPPED"):
                status = "OFFLINE"
        elif rec.is_enabled:
            # A persisted ONLINE flag is not proof of a live capture. Require a
            # running worker with a fresh STREAMING health response above.
            status = "OFFLINE" if str(rec.status).upper() == "ONLINE" else str(rec.status).upper()

        fps_val = round(float(telem.ingestion_fps), 2) if telem else 0.0
        latency_val = round(float(telem.latency_ms), 2) if telem else 0.0

        cameras_out.append(
            {
                "id": rec.id,
                "name": rec.name,
                "location": rec.location or "Unassigned",
                "status": status,
                "is_enabled": rec.is_enabled,
                "is_running": running,
                "source_type": rec.source_type,
                "fps": fps_val,
                "latency_ms": latency_val,
                "frames_dropped": int(telem.frames_dropped) if telem else 0,
                "worker_status": (
                    telem.status.value
                    if telem and hasattr(telem.status, "value")
                    else (str(telem.status) if telem else ("STREAMING" if running else status))
                ),
                "last_error": telem.last_error if telem else None,
            }
        )

    attention = [
        c["id"]
        for c in cameras_out
        if c["status"] in ("OFFLINE", "TAMPER_DETECTED", "DEGRADED")
    ]
    return {
        "total": len(cameras_out),
        "online": sum(1 for c in cameras_out if c["status"] == "ONLINE"),
        "attention_required": attention,
        "cameras": cameras_out,
        "timestamp": _time.time(),
    }


@router.get("/{camera_id}", response_model=CameraResponse)
def get_camera(camera_id: str):
    """Retrieve detailed metadata for a registered camera."""
    rec = camera_manager.get_camera(camera_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not found.")
    return _to_camera_response(rec)


@router.patch("/{camera_id}", response_model=CameraResponse)
def update_camera(camera_id: str, dto: CameraUpdateDTO):
    """Update camera configuration or streaming parameters."""
    req = CameraUpdateRequest(
        name=dto.name,
        location=dto.location,
        stream_url=dto.stream_url,
        sub_stream_url=dto.sub_stream_url,
        source_type=dto.source_type,
        status=dto.status,
        fps_target=dto.fps_target,
        is_enabled=dto.is_enabled,
        configuration=dto.configuration,
    )
    updated = camera_manager.update_camera(camera_id, req)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not found.")
    return _to_camera_response(updated)


@router.delete("/{camera_id}", status_code=status.HTTP_200_OK)
def delete_camera(camera_id: str):
    """Delete a camera and terminate its background capture worker."""
    deleted = camera_manager.delete_camera(camera_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not found.")
    return {"camera_id": camera_id, "deleted": True}


@router.post("/{camera_id}/probe", response_model=CameraProbeResponse)
def probe_camera_connection(camera_id: str, timeout_seconds: float = Query(default=3.0)):
    """Probe camera reachability, latency, resolution, and native FPS."""
    rec = camera_manager.get_camera(camera_id)
    source = rec if rec is not None else camera_id
    probe = camera_manager.test_camera_connection(source, timeout_seconds=timeout_seconds)
    probe_id = rec.id if rec is not None else camera_id
    return CameraProbeResponse(
        camera_id=probe_id,
        source_url=_redact_source_url(probe.source_url),
        is_online=probe.is_online,
        width=probe.width,
        height=probe.height,
        native_fps=probe.native_fps,
        latency_ms=probe.latency_ms,
        codec=probe.codec,
        error_message=probe.error_message,
    )


@router.post("/{camera_id}/start")
def start_camera_stream(camera_id: str, buffer_size: int = Query(default=2)):
    """Start the asynchronous background frame capture worker for this camera."""
    rec = camera_manager.get_camera(camera_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not found.")
    success = camera_manager.start_camera(camera_id, buffer_size=buffer_size)
    return {"camera_id": camera_id, "started": success}


@router.post("/{camera_id}/stop")
def stop_camera_stream(camera_id: str):
    """Stop the background capture worker for this camera."""
    success = camera_manager.stop_camera(camera_id)
    return {"camera_id": camera_id, "stopped": success}


@router.get("/{camera_id}/health")
def get_camera_health(camera_id: str):
    """Fetch the latest health log and active capture telemetry for a camera."""
    rec = camera_manager.get_camera(camera_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not found.")

    telemetry = camera_manager.get_camera_telemetry(camera_id)
    health_log = camera_manager.db.get_latest_camera_health(camera_id)

    return {
        "camera_id": camera_id,
        "is_running": camera_manager.is_camera_running(camera_id),
        "telemetry": telemetry.to_dict() if telemetry else None,
        "latest_health_log": health_log.to_dict() if health_log else None,
    }


@router.post("/{camera_id}/tamper-check")
def check_camera_tamper(camera_id: str):
    """Evaluate camera frame for physical tampering, occlusion, blur, or frozen video feed."""
    rec = camera_manager.get_camera(camera_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not found.")

    diag = camera_manager.check_camera_tamper(camera_id)
    return diag.to_dict()


# =============================================================================
# ZERO-TOUCH AUTO-DISCOVERY & ENTERPRISE BATCH ADOPTION (LGITE 40+ CAMERAS)
# =============================================================================

from pydantic import BaseModel, Field
from typing import Any, Dict


class DiscoveryScanRequest(BaseModel):
    """Payload to configure zero-touch CCTV network discovery."""

    mode: str = Field(default="all", description="all, onvif, subnet, nvr, usb")
    subnet: Optional[str] = Field(default=None, description="Custom subnet prefix e.g. 192.168.1")
    nvr_ip: Optional[str] = Field(default="192.168.1.100", description="IP of central NVR/DVR")
    nvr_port: int = Field(default=554, description="RTSP port of NVR")
    channel_count: int = Field(default=40, ge=1, le=128, description="Number of channels to scan/adopt")
    username: str = Field(default="admin", description="Camera username")
    password: str = Field(default="admin123", description="Camera password")
    brand: str = Field(default="HIKVISION", description="HIKVISION, DAHUA, UNIVIEW, GENERIC")
    base_lat: float = Field(default=33.6844, description="Base GPS Latitude for facility")
    base_lon: float = Field(default=73.0479, description="Base GPS Longitude for facility")


class AdoptBatchRequest(BaseModel):
    """Payload to batch adopt multiple discovered cameras into the live tactical grid."""

    cameras: List[Dict[str, Any]] = Field(description="List of discovered camera dictionaries to register")
    autostart: bool = Field(default=True, description="Autostart camera capture pipelines")


@router.post("/discover")
def discover_cctv_cameras(req: DiscoveryScanRequest) -> Dict[str, Any]:
    """Execute zero-touch discovery of local CCTV cameras via ONVIF, Subnet RTSP scan, USB webcams, or NVR bulk channels."""
    from src.cameras.discovery import CCTVDiscoveryEngine

    engine = CCTVDiscoveryEngine(base_lat=req.base_lat, base_lon=req.base_lon)
    discovered: List[Dict[str, Any]] = []

    # 1. USB hardware capture
    if req.mode in ("all", "usb"):
        usb_cams = engine.discover_usb_cameras(max_devices=2)
        discovered.extend([c.to_dict() for c in usb_cams])

    # 2. ONVIF WS-Discovery (UDP Multicast)
    if req.mode in ("all", "onvif"):
        onvif_cams = engine.discover_onvif_multicast(timeout_seconds=1.2)
        discovered.extend([c.to_dict() for c in onvif_cams])

    # 3. Fast Subnet Port Scan
    if req.mode in ("subnet",):
        scanned = engine.scan_subnet_rtsp(subnet_prefix=req.subnet, timeout=0.25)
        discovered.extend([c.to_dict() for c in scanned])

    # 4. Enterprise NVR / DVR Bulk Ingestion (Default for LGITE 40+ Camera Demonstrations)
    if req.mode in ("all", "nvr") or (len(discovered) == 0 and req.nvr_ip):
        nvr_cams = engine.generate_nvr_channels(
            nvr_ip=req.nvr_ip or "192.168.1.100",
            port=req.nvr_port,
            channel_count=req.channel_count,
            username=req.username,
            password=req.password,
            brand=req.brand,
        )
        discovered.extend([c.to_dict() for c in nvr_cams])

    return {
        "status": "DISCOVERY_COMPLETE",
        "total_discovered": len(discovered),
        "mode": req.mode,
        "base_coordinates": {"lat": req.base_lat, "lon": req.base_lon},
        "cameras": discovered,
    }


@router.post("/adopt-batch")
def adopt_cameras_batch(req: AdoptBatchRequest) -> Dict[str, Any]:
    """Adopt and persist a batch of discovered cameras (up to 40+) into the live SOC database."""
    adopted_ids: List[str] = []
    failed_ids: List[str] = []

    for cam in req.cameras:
        cam_id = str(cam.get("id") or f"cam-{len(adopted_ids)+1:02d}").lower()
        name = cam.get("name") or f"Sector Camera {cam_id}"
        stream_url = cam.get("stream_url") or "recordings/input/sample_perimeter_cctv.mp4"
        sub_stream_url = cam.get("sub_stream_url") or ""
        location = cam.get("location_label") or "Facility Perimeter"

        config = {
            "gps_latitude": cam.get("gps_latitude", 33.6844),
            "gps_longitude": cam.get("gps_longitude", 73.0479),
            "azimuth_deg": cam.get("azimuth_deg", 0.0),
            "fov_deg": cam.get("fov_deg", 90.0),
            "range_meters": cam.get("range_meters", 75.0),
            "ip_address": cam.get("ip_address", "127.0.0.1"),
            "brand": cam.get("brand", "GENERIC"),
            "channel_number": cam.get("channel_number"),
        }

        create_req = CameraCreateRequest(
            id=cam_id,
            name=name,
            stream_url=stream_url,
            sub_stream_url=sub_stream_url,
            location=location,
            source_type="rtsp" if "rtsp://" in stream_url else ("webcam" if stream_url.isdigit() else "file"),
            fps_target=float(cam.get("fps", 25.0)),
            is_enabled=True,
            configuration=config,
        )

        try:
            existing = camera_manager.get_camera(cam_id)
            if existing:
                camera_manager.update_camera(
                    cam_id,
                    CameraUpdateRequest(
                        name=name,
                        stream_url=stream_url,
                        sub_stream_url=sub_stream_url,
                        location=location,
                        configuration=config,
                    ),
                )
            else:
                camera_manager.register_camera(create_req)

            adopted_ids.append(cam_id)
        except Exception as e:
            logger.warning("Failed to adopt camera %s: %s", cam_id, e)
            failed_ids.append(cam_id)

    return {
        "status": "BATCH_ADOPTION_COMPLETE",
        "total_requested": len(req.cameras),
        "total_adopted": len(adopted_ids),
        "adopted_ids": adopted_ids,
        "failed_ids": failed_ids,
    }
