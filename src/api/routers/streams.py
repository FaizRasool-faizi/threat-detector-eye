"""MJPEG Live Streaming and WebSocket Real-Time Telemetry Gateway."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Dict, Optional, Tuple
import cv2
from pathlib import Path
from fastapi import APIRouter, HTTPException, Query, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
import numpy as np

from src.api.routers.cameras import camera_manager
from src.api.websocket_manager import ws_manager

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Streaming & WebSockets"])

SAMPLE_VIDEO_PATH = Path("recordings/input/sample_perimeter.mp4")


def _generate_placeholder_frame(camera_id: str, message: str = "CAMERA STANDBY") -> bytes:
    """Generate a clean synthetic placeholder frame when camera stream is standby/offline."""
    img = np.zeros((480, 640, 3), dtype=np.uint8)
    for y in range(480):
        img[y, :] = int(30 + 15 * (y / 480))

    cv2.rectangle(img, (20, 20), (620, 460), (60, 60, 60), 2)
    cv2.putText(img, "PERIMETER AWARENESS SOC", (150, 200), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 220, 0), 2)
    cv2.putText(img, f"CAMERA: {camera_id}", (150, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 2)
    cv2.putText(img, f"STATUS: {message}", (150, 280), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 180, 255), 2)

    _, jpeg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return jpeg.tobytes()


_last_worker_start_attempts: Dict[str, float] = {}


def _apply_tactical_osd(frame: np.ndarray, camera_id: str, rec: Optional[Any] = None) -> np.ndarray:
    """Burn realistic military HUD / CCTV timestamp and sector label onto frame."""
    out = frame.copy()
    h, w = out.shape[:2]
    now_str = time.strftime("%Y-%m-%d %H:%M:%S")
    title = (rec.name if rec and rec.name else f"LGITE SECTOR {camera_id.upper()}").upper()

    # Top banner bar
    cv2.rectangle(out, (0, 0), (w, 32), (10, 15, 20), -1)
    cv2.circle(out, (16, 16), 5, (0, 0, 235), -1)  # Red REC indicator
    cv2.putText(out, "REC", (28, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 0, 255), 2)
    cv2.putText(out, f"{title}", (68, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (0, 235, 255), 1)
    cv2.putText(out, now_str, (max(w - 200, 250), 21), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (220, 220, 220), 1)

    # Bottom status bar
    cv2.rectangle(out, (0, h - 24), (w, h), (10, 15, 20), -1)
    loc = (rec.location if rec and rec.location else "Facility Perimeter").upper()
    cv2.putText(out, f"SECTOR: {loc}", (12, h - 7), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 230, 0), 1)
    cv2.putText(out, "LGITE COMMAND // 25 FPS // DEFCON-1", (max(w - 270, 200), h - 7), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 230, 255), 1)
    return out


def _ensure_camera_worker(camera_id: str) -> bool:
    """Start a registered camera worker on-demand for live MJPEG streaming with attempt rate-limiting."""
    rec = camera_manager.get_camera(camera_id)
    if rec is None or not rec.is_enabled:
        return False
    if camera_manager.is_camera_running(camera_id):
        return True

    # Do not spin up blocking capture worker for remote offline RTSP
    if rec.stream_url and rec.stream_url.lower().startswith("rtsp://"):
        return False

    now = time.perf_counter()
    last_attempt = _last_worker_start_attempts.get(camera_id, 0.0)
    if (now - last_attempt) < 5.0:
        return False

    _last_worker_start_attempts[camera_id] = now
    return camera_manager.start_camera(camera_id, buffer_size=1)


class _LoopedFileCapture:
    """Thread-safe time-synchronized looping reader for facility perimeter sample video.

    Ensures that multiple camera streams sharing the same video file play at natural 1.0x speed (25 FPS).
    """

    def __init__(self, path: Path, fps: float = 25.0):
        self.path = str(path)
        self.fps = fps
        self._cap = cv2.VideoCapture(self.path) if path.exists() else None
        self._lock = threading.Lock()
        self._last_frame: Optional[np.ndarray] = None
        self._last_frame_time = 0.0
        self.loop_count = 0

    def read_frame(self) -> Optional[np.ndarray]:
        with self._lock:
            if self._cap is None or not self._cap.isOpened():
                if Path(self.path).exists():
                    self._cap = cv2.VideoCapture(self.path)
                else:
                    return None

            now = time.perf_counter()
            frame_duration = 1.0 / self.fps
            # Only advance to the next video frame if 1/25th of a second has elapsed
            if (now - self._last_frame_time) >= frame_duration or self._last_frame is None:
                ret, frame = self._cap.read()
                if not ret or frame is None:
                    self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    self.loop_count += 1
                    ret, frame = self._cap.read()
                if ret and frame is not None:
                    self._last_frame = frame
                    self._last_frame_time = now
            return self._last_frame


_loop_captures: Dict[str, _LoopedFileCapture] = {}
UNKNOWN_VIDEO_PATH = Path("recordings/input/unknown_test_perimeter.mp4")


def _get_loop_capture(path: Path, fps: float = 25.0) -> _LoopedFileCapture:
    """Retrieve or instantiate a synchronized video loop reader for any local video path."""
    p_str = str(path.resolve()) if path.exists() else str(path)
    if p_str not in _loop_captures:
        _loop_captures[p_str] = _LoopedFileCapture(path, fps=fps)
    return _loop_captures[p_str]


# Global frame cache holds only this camera's last frame during brief Wi-Fi jitter.
_last_valid_frames: Dict[str, Tuple[np.ndarray, float]] = {}
_cache_lock = threading.Lock()


async def _stream_mjpeg_frames(
    camera_id: str, fps: float = 20.0, max_frames: Optional[int] = None, source_video: Optional[str] = None
):
    """Asynchronous generator yielding multipart MJPEG frames for real-time browser streaming.

    Features zero-latency ring buffer ingestion and frame-hold caching to eliminate flicker and delay.
    """
    frame_interval = 1.0 / max(fps, 1.0)
    boundary = b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
    frames_yielded = 0

    # Disabled cameras must never fall through to a configured local MP4 or an
    # explicit source_video override. Serve a standby card until the operator
    # enables the camera again.
    camera = camera_manager.get_camera(camera_id)
    if camera is not None and not camera.is_enabled:
        jpeg_bytes = _generate_placeholder_frame(camera_id, message="CAMERA DISABLED")
        while max_frames is None or frames_yielded < max_frames:
            yield boundary + jpeg_bytes + b"\r\n"
            frames_yielded += 1
            await asyncio.sleep(frame_interval)
        return

    try:
        while True:
            loop_start = time.perf_counter()
            frame: Optional[np.ndarray] = None
            success = False

            # 1. Custom video file override (e.g. unknown test video)
            if source_video:
                sv_path = Path(source_video)
                if sv_path.exists():
                    v_loop = _get_loop_capture(sv_path, fps=fps)
                    frame = v_loop.read_frame()
                    success = frame is not None

            # 2. Prefer registered camera worker (operator-configured RTSP/HTTP/file/webcam)
            if not success and _ensure_camera_worker(camera_id):
                success, frame = camera_manager.get_camera_frame(camera_id, timeout=0.08)

            # 3. Check if camera record has a local video file configured
            if not (success and frame is not None and getattr(frame, "size", 0) > 0):
                rec = camera_manager.get_camera(camera_id)
                if rec and rec.stream_url and Path(rec.stream_url).exists():
                    v_loop = _get_loop_capture(Path(rec.stream_url), fps=fps)
                    frame = v_loop.read_frame()
                    success = frame is not None

            # Frame-hold caching: if a packet drops on Wi-Fi, hold the previous frame
            # for up to 3.0 seconds instead of abruptly flashing a "CONNECTING" placeholder!
            now = time.perf_counter()
            with _cache_lock:
                if success and frame is not None and frame.size > 0:
                    _last_valid_frames[camera_id] = (frame, now)
                elif camera_id in _last_valid_frames:
                    cached_frame, last_time = _last_valid_frames[camera_id]
                    if (now - last_time) <= 3.0:
                        frame = cached_frame
                        success = True

            if success and frame is not None and frame.size > 0:
                rec_cam = camera_manager.get_camera(camera_id)
                frame_osd = _apply_tactical_osd(frame, camera_id, rec_cam)
                _, jpeg = await asyncio.to_thread(
                    cv2.imencode, ".jpg", frame_osd, [cv2.IMWRITE_JPEG_QUALITY, 70]
                )
                jpeg_bytes = jpeg.tobytes()
            else:
                jpeg_bytes = _generate_placeholder_frame(camera_id, message="CONNECTING...")

            yield boundary + jpeg_bytes + b"\r\n"
            frames_yielded += 1
            if max_frames is not None and frames_yielded >= max_frames:
                break

            elapsed = time.perf_counter() - loop_start
            sleep_time = max(0.005, frame_interval - elapsed)
            await asyncio.sleep(sleep_time)
    finally:
        pass


@router.get("/streams/sample-video.mp4")
def get_sample_video():
    """Directly serve the sample MP4 video file for HTML5 video players."""
    if not SAMPLE_VIDEO_PATH.exists():
        raise HTTPException(status_code=404, detail="Sample perimeter video file not found.")
    return FileResponse(SAMPLE_VIDEO_PATH, media_type="video/mp4")


@router.get("/streams/unknown-video.mp4")
def get_unknown_video():
    """Directly serve the unknown test MP4 video file."""
    if not UNKNOWN_VIDEO_PATH.exists():
        raise HTTPException(status_code=404, detail="Unknown perimeter test video file not found.")
    return FileResponse(UNKNOWN_VIDEO_PATH, media_type="video/mp4")


@router.get("/streams/{camera_id}/live.mjpeg")
@router.get("/streams/{camera_id}/live.mjpg")
@router.get("/streams/{camera_id}/live")
@router.get("/streams/{camera_id}/feed")
@router.get("/streams/{camera_id}/video")
async def stream_camera_mjpeg(
    camera_id: str,
    max_frames: Optional[int] = None,
    source_video: Optional[str] = Query(default=None, description="Optional path to local video file to loop"),
):
    """Deliver low-latency multipart MJPEG live video feed to web browsers and SOC consoles."""
    rec = camera_manager.get_camera(camera_id)
    target_fps = rec.fps_target if rec and rec.fps_target else 15.0
    return StreamingResponse(
        _stream_mjpeg_frames(camera_id, fps=target_fps, max_frames=max_frames, source_video=source_video),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@router.get("/streams/{camera_id}/snapshot.jpg")
@router.get("/streams/{camera_id}/snapshot.jpeg")
@router.get("/streams/{camera_id}/snapshot")
def get_camera_snapshot(camera_id: str):
    """Retrieve the single freshest JPEG snapshot from a camera."""
    success, frame = camera_manager.get_camera_frame(camera_id, timeout=0.05)
    rec = camera_manager.get_camera(camera_id)

    if not (success and frame is not None and frame.size > 0):
        if rec and rec.stream_url and Path(rec.stream_url).exists():
            v_loop = _get_loop_capture(Path(rec.stream_url))
            frame = v_loop.read_frame()
            success = frame is not None

    if success and frame is not None and frame.size > 0:
        frame_osd = _apply_tactical_osd(frame, camera_id, rec)
        _, jpeg = cv2.imencode(".jpg", frame_osd, [cv2.IMWRITE_JPEG_QUALITY, 80])
        return Response(content=jpeg.tobytes(), media_type="image/jpeg")

    jpeg_bytes = _generate_placeholder_frame(camera_id, message="STANDBY")
    return Response(content=jpeg_bytes, media_type="image/jpeg")


@router.websocket("/ws/telemetry")
async def websocket_telemetry_endpoint(websocket: WebSocket):
    """WebSocket feed streaming high-frequency SOC telemetry, track coordinates, and threat alerts."""
    await ws_manager.connect(websocket)
    try:
        # 1. Immediately send initial heartbeat with cameras list (expected by API tests and SOC client)
        from src.cameras.pipeline_coordinator import PipelineCoordinator
        coord = PipelineCoordinator.get_instance()
        all_telemetry = coord.get_all_telemetry()
        
        heartbeat = {
            "type": "TELEMETRY_HEARTBEAT",
            "timestamp": time.time(),
            "cameras": list(all_telemetry.keys()),
            "active_cameras": len(all_telemetry),
        }
        await websocket.send_json(heartbeat)

        while True:
            try:
                # Poll for client messages with timeout
                data = await asyncio.wait_for(websocket.receive_text(), timeout=4.0)
                if data == "ping":
                    await websocket.send_text("pong")
            except asyncio.TimeoutError:
                # Send periodic heartbeat
                coord = PipelineCoordinator.get_instance()
                all_telem = coord.get_all_telemetry()
                payload = {
                    "type": "TELEMETRY_HEARTBEAT",
                    "timestamp": time.time(),
                    "cameras": list(all_telem.keys()),
                    "active_cameras": len(all_telem),
                }
                await websocket.send_json(payload)
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket client error: {e}")
        ws_manager.disconnect(websocket)
