"""Enterprise Multi-Camera Registry and Lifecycle Management Service."""

import logging
import os
from pathlib import Path
import threading
import time
from typing import Any, Dict, List, Optional, Tuple, Union
import cv2
import numpy as np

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
from src.input.threaded_capture import (
    CaptureTelemetry,
    StreamStatus,
    ThreadedCaptureWorker,
)
from src.storage.db_manager import DatabaseManager
from src.storage.models import CameraHealthLog, CameraRecord, utc_now_iso

logger = logging.getLogger(__name__)


class CameraManager:
    """Manages persistent multi-camera registrations, connectivity probes, and background capture workers."""

    _instance: Optional["CameraManager"] = None
    _inst_lock = threading.RLock()

    @classmethod
    def get_instance(cls, db: Optional[DatabaseManager] = None) -> "CameraManager":
        """Singleton accessor for shared camera manager across streaming and CV coordinator."""
        with cls._inst_lock:
            if cls._instance is None:
                cls._instance = cls(db=db)
            return cls._instance

    def __init__(self, db: Optional[DatabaseManager] = None) -> None:
        """Initialize camera manager with SQLite storage backend.

        Args:
            db: DatabaseManager instance. If None, uses the singleton instance.
        """
        self.db = db if db is not None else DatabaseManager.get_instance()
        self._workers: Dict[str, ThreadedCaptureWorker] = {}
        self._tamper_detectors: Dict[str, CameraTamperDetector] = {}
        self._lock = threading.RLock()

    # =========================================================================
    # 1. CAMERA CRUD & REGISTRATION
    # =========================================================================

    def register_camera(
        self,
        camera: Union[CameraRecord, CameraCreateRequest, Dict[str, Any]],
        autostart: bool = False,
    ) -> CameraRecord:
        """Register or update a camera device in the persistent registry.

        Args:
            camera: CameraRecord, CameraCreateRequest, or attribute dictionary.
            autostart: If True and camera is enabled, automatically spins up worker.

        Returns:
            The persisted CameraRecord.
        """
        if isinstance(camera, CameraRecord):
            record = camera
        elif isinstance(camera, CameraCreateRequest):
            record = CameraRecord(
                id=camera.id.strip(),
                name=camera.name.strip(),
                location=camera.location.strip(),
                stream_url=camera.stream_url.strip(),
                sub_stream_url=camera.sub_stream_url.strip(),
                source_type=camera.source_type.lower(),
                status="STANDBY",
                fps_target=camera.fps_target,
                is_enabled=camera.is_enabled,
                configuration=camera.configuration,
            )
        elif isinstance(camera, dict):
            record = CameraRecord.from_row(camera)
        else:
            raise TypeError(f"Unsupported camera type: {type(camera)}")

        if not record.id:
            raise ValueError("Camera id cannot be empty.")
        if not record.name:
            raise ValueError("Camera name cannot be empty.")
        if not record.stream_url:
            raise ValueError("Camera stream_url cannot be empty.")

        # Persist to database
        self.db.register_camera(record)
        logger.info("Registered camera '%s' (%s) at '%s'", record.id, record.name, record.location)

        if autostart and record.is_enabled:
            self.start_camera(record.id)

        return record

    def get_camera(self, camera_id: str) -> Optional[CameraRecord]:
        """Fetch camera record by ID."""
        return self.db.get_camera(camera_id)

    def list_cameras(self, enabled_only: bool = False) -> List[CameraRecord]:
        """List all registered cameras."""
        return self.db.list_cameras(enabled_only=enabled_only)

    def update_camera(
        self, camera_id: str, update: Union[CameraUpdateRequest, Dict[str, Any]]
    ) -> Optional[CameraRecord]:
        """Update an existing camera's configuration and manage its worker lifecycle."""
        existing = self.get_camera(camera_id)
        if existing is None:
            return None

        up_dict = update.__dict__ if isinstance(update, CameraUpdateRequest) else dict(update)

        url_changed = False
        if up_dict.get("name") is not None:
            existing.name = str(up_dict["name"]).strip()
        if up_dict.get("location") is not None:
            existing.location = str(up_dict["location"]).strip()
        if up_dict.get("stream_url") is not None:
            new_url = str(up_dict["stream_url"]).strip()
            if new_url != existing.stream_url:
                url_changed = True
            existing.stream_url = new_url
        if up_dict.get("sub_stream_url") is not None:
            existing.sub_stream_url = str(up_dict["sub_stream_url"]).strip()
        if up_dict.get("source_type") is not None:
            existing.source_type = str(up_dict["source_type"]).lower()
        if up_dict.get("status") is not None:
            existing.status = str(up_dict["status"]).upper()
        if up_dict.get("fps_target") is not None:
            existing.fps_target = float(up_dict["fps_target"])
        if up_dict.get("is_enabled") is not None:
            new_enabled = bool(up_dict["is_enabled"])
            # If disabling a camera that is currently streaming, stop worker
            if existing.is_enabled and not new_enabled:
                self.stop_camera(camera_id)
            existing.is_enabled = new_enabled
        if up_dict.get("configuration") is not None:
            existing.configuration = dict(up_dict["configuration"])

        existing.updated_at = utc_now_iso()
        self.db.register_camera(existing)

        # Restart capture worker when stream URL changes so wall reflects new source
        if url_changed and existing.is_enabled:
            self.stop_camera(camera_id)
            self.start_camera(camera_id)

        return existing

    def delete_camera(self, camera_id: str) -> bool:
        """Stop any active ingestion worker and remove camera from registry."""
        with self._lock:
            self.stop_camera(camera_id)
            return self.db.delete_camera(camera_id)

    # =========================================================================
    # 2. CONNECTIVITY PROBE TOOL
    # =========================================================================

    def test_camera_connection(
        self,
        source: Union[str, CameraRecord, CameraCreateRequest],
        timeout_seconds: float = 3.0,
    ) -> CameraConnectionProbeResult:
        """Probe camera reachability, resolution, FPS, and connection latency.

        Opens a brief probe stream, reads 1 frame to verify decode health, and closes immediately.
        """
        if isinstance(source, (CameraRecord, CameraCreateRequest)):
            cam_id = source.id
            url = source.stream_url
            source_type = str(source.source_type).lower()
        else:
            cam_id = "PROBE"
            url = str(source).strip()
            source_type = ""

        t0 = time.perf_counter()
        try:
            timeout_ms = max(1, int(timeout_seconds * 1000))
            is_webcam = source_type == "webcam" or url.isdecimal()
            is_network_stream = url.lower().startswith(("rtsp://", "http://", "https://"))
            if is_webcam:
                device_index: Union[int, str] = int(url) if url.isdecimal() else url
                backend = cv2.CAP_DSHOW if os.name == "nt" and hasattr(cv2, "CAP_DSHOW") else cv2.CAP_ANY
                cap = cv2.VideoCapture(device_index, backend)
            elif is_network_stream:
                # OpenCV's FFmpeg timeout must be supplied at open time; the
                # environment option alone can be ignored by some builds.
                cap = cv2.VideoCapture(
                    url,
                    cv2.CAP_FFMPEG,
                    [
                        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                        timeout_ms,
                        cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                        timeout_ms,
                    ],
                )
            else:
                cap = cv2.VideoCapture(url)
            if not cap.isOpened():
                return CameraConnectionProbeResult(
                    camera_id=cam_id,
                    source_url=url,
                    is_online=False,
                    latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                    error_message="Failed to open video stream.",
                )

            # Test grab & retrieve 1 frame
            ret, frame = cap.read()
            latency = round((time.perf_counter() - t0) * 1000.0, 2)

            if not ret or frame is None or getattr(frame, "size", 0) == 0:
                cap.release()
                return CameraConnectionProbeResult(
                    camera_id=cam_id,
                    source_url=url,
                    is_online=False,
                    latency_ms=latency,
                    error_message="Stream opened but failed to retrieve valid frame.",
                )

            h, w = frame.shape[:2]
            fps_val = cap.get(cv2.CAP_PROP_FPS)
            native_fps = float(fps_val) if fps_val and fps_val > 0 else 25.0
            codec_int = int(cap.get(cv2.CAP_PROP_FOURCC))
            codec = "".join([chr((codec_int >> 8 * i) & 0xFF) for i in range(4)]).strip()

            cap.release()

            return CameraConnectionProbeResult(
                camera_id=cam_id,
                source_url=url,
                is_online=True,
                width=w,
                height=h,
                native_fps=native_fps,
                latency_ms=latency,
                codec=codec,
            )

        except Exception as e:
            return CameraConnectionProbeResult(
                camera_id=cam_id,
                source_url=url,
                is_online=False,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                error_message=str(e),
            )

    # =========================================================================
    # 3. BACKGROUND INGESTION WORKER LIFECYCLE
    # =========================================================================

    def start_camera(self, camera_id: str, buffer_size: int = 2) -> bool:
        """Start asynchronous background frame ingestion worker for a camera."""
        with self._lock:
            # If already running, return True
            if camera_id in self._workers and self._workers[camera_id].is_running():
                return True

            cam = self.get_camera(camera_id)
            if cam is None or not cam.is_enabled:
                logger.warning("Cannot start camera '%s': not found or disabled.", camera_id)
                return False

            # Check if another camera already has a running worker for the exact same source (e.g. webcam 0)
            url_norm = str(cam.stream_url).strip()
            for other_id, other_worker in self._workers.items():
                if other_worker.is_running():
                    other_cam = self.get_camera(other_id)
                    if other_cam and str(other_cam.stream_url).strip() == url_norm:
                        self._workers[camera_id] = other_worker
                        self.db.update_camera_status(camera_id, "ONLINE")
                        logger.info("Camera '%s' reusing active capture worker of '%s' for source '%s'", camera_id, other_id, url_norm)
                        return True

            try:
                worker = ThreadedCaptureWorker(
                    source=cam.stream_url,
                    buffer_size=buffer_size,
                    reconnect_attempts=5,
                    reconnect_delay_seconds=1.0,
                )
                worker.start()
                self._workers[camera_id] = worker
                self.db.update_camera_status(camera_id, "ONLINE")
                logger.info("Started background capture worker for camera '%s'", camera_id)
                return True
            except Exception as e:
                logger.error("Failed to start worker for camera '%s': %s", camera_id, e)
                self.db.update_camera_status(camera_id, "OFFLINE")
                return False

    def stop_camera(self, camera_id: str) -> bool:
        """Stop background frame ingestion worker for a camera."""
        with self._lock:
            if camera_id in self._workers:
                worker = self._workers.pop(camera_id)
                if worker not in self._workers.values():
                    worker.stop()
                self.db.update_camera_status(camera_id, "STANDBY")
                logger.info("Stopped background capture worker for camera '%s'", camera_id)
                return True
            return False

    def start_all_enabled(self, buffer_size: int = 2) -> Dict[str, bool]:
        """Start background ingestion workers for all enabled cameras."""
        results = {}
        for cam in self.list_cameras(enabled_only=True):
            results[cam.id] = self.start_camera(cam.id, buffer_size=buffer_size)
        return results

    def stop_all(self) -> None:
        """Stop all running camera ingestion workers."""
        with self._lock:
            unique_workers = set(self._workers.values())
            for worker in unique_workers:
                worker.stop()
            for cam_id in list(self._workers.keys()):
                self.db.update_camera_status(cam_id, "STANDBY")
            self._workers.clear()

    # =========================================================================
    # 4. FRAME RETRIEVAL & TELEMETRY ACCESS
    # =========================================================================

    def get_camera_frame(
        self, camera_id: str, timeout: float = 0.1
    ) -> Tuple[bool, Optional[np.ndarray]]:
        """Fetch the freshest frame atomically from a running camera worker.

        Guarantees non-blocking sub-100ms retrieval.

        Returns:
            Tuple of (success_boolean, frame_ndarray_or_None).
        """
        with self._lock:
            worker = self._workers.get(camera_id)
            if worker is None:
                return False, None
            return worker.read(timeout=timeout)

    def get_camera_telemetry(self, camera_id: str) -> Optional[CaptureTelemetry]:
        """Fetch real-time ingestion health metrics for a camera."""
        with self._lock:
            worker = self._workers.get(camera_id)
            if worker is not None:
                return worker.get_telemetry()
            return None

    def get_all_telemetry(self) -> Dict[str, CaptureTelemetry]:
        """Fetch telemetry for all currently active camera workers."""
        with self._lock:
            return {
                cid: worker.get_telemetry()
                for cid, worker in self._workers.items()
            }

    def record_health_snapshot(self, camera_id: str) -> Optional[int]:
        """Record a camera health telemetry snapshot to the persistent SQLite database."""
        with self._lock:
            worker = self._workers.get(camera_id)
            if worker is None:
                return None

            t = worker.get_telemetry()
            log = CameraHealthLog(
                camera_id=camera_id,
                status=t.status.value,
                fps=t.ingestion_fps,
                latency_ms=t.latency_ms,
                dropped_frames=t.frames_dropped,
                error_message=t.last_error or "",
            )
            return self.db.log_camera_health(log)

    @property
    def active_worker_count(self) -> int:
        """Number of currently running camera capture workers."""
        with self._lock:
            return len(self._workers)

    def is_camera_running(self, camera_id: str) -> bool:
        """True if the specified camera currently has an active worker."""
        with self._lock:
            worker = self._workers.get(camera_id)
            return worker is not None and worker.is_running()

    # =========================================================================
    # 5. SENSOR HEALTH & TAMPER DIAGNOSTICS
    # =========================================================================

    def get_tamper_detector(self, camera_id: str) -> CameraTamperDetector:
        """Fetch or instantiate a CameraTamperDetector for the specified camera."""
        with self._lock:
            if camera_id not in self._tamper_detectors:
                self._tamper_detectors[camera_id] = CameraTamperDetector(camera_id=camera_id)
            return self._tamper_detectors[camera_id]

    def check_camera_tamper(
        self,
        camera_id: str,
        frame: Optional[np.ndarray] = None,
        auto_record_health: bool = True,
    ) -> TamperDiagnosticResult:
        """Evaluate a camera feed for physical tampering, occlusion, blur, or frozen frames."""
        with self._lock:
            detector = self.get_tamper_detector(camera_id)

            if frame is None:
                success, live_frame = self.get_camera_frame(camera_id)
                eval_frame = live_frame if success else None
            else:
                eval_frame = frame

            result = detector.evaluate(eval_frame)

            if result.is_tampered and auto_record_health:
                log = CameraHealthLog(
                    camera_id=camera_id,
                    status="TAMPERED" if result.is_tampered else "ONLINE",
                    fps=0.0,
                    latency_ms=0.0,
                    dropped_frames=0,
                    error_message=f"TAMPER: {result.tamper_type.value} - {result.details}",
                )
                self.db.log_camera_health(log)

            return result

    def recalibrate_camera_baseline(
        self, camera_id: str, frame: Optional[np.ndarray] = None
    ) -> bool:
        """Recalibrate baseline reference frame for camera tamper and misalignment detection."""
        with self._lock:
            detector = self.get_tamper_detector(camera_id)
            if frame is None:
                success, live_frame = self.get_camera_frame(camera_id)
                if not success or live_frame is None:
                    return False
                detector.calibrate_baseline(live_frame)
                return True
            else:
                detector.calibrate_baseline(frame)
                return True

    def __enter__(self) -> "CameraManager":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.stop_all()
