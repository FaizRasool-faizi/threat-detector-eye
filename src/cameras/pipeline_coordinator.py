"""Real-Time Multi-Camera Computer Vision Pipeline Coordinator.

Orchestrates multi-camera YOLO11n detection, ByteTrack tracking, spatial zone intrusions,
virtual tripwire crossings, tactical threat scoring, incident recording, and WebSocket telemetry broadcasting.
Acts as the single authoritative source of truth bridging Computer Vision inference to FastAPI and React.
"""

from __future__ import annotations

import asyncio
from collections import deque
import logging
from pathlib import Path
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from src.alerts.alert_engine import AlertDecision, AlertEngine
from src.alerts.snapshot_manager import SnapshotManager
from src.analytics.motion_analytics import MotionAnalyticsEngine, TrackMotionProfile
from src.analytics.threat_engine import ThreatEngine, ThreatLevel
from src.api.websocket_manager import ws_manager
from src.cameras.camera_manager import CameraManager
from src.agents.tactical_soc_agent import tactical_agent
from src.hardware.arduino_controller import ArduinoController, HardwareAlertState
from src.detection.detector import Detection, YOLODetector
from src.events.event_engine import EventEngine, PerimeterEvent
from src.incidents.incident_service import IncidentService
from src.storage.db_manager import DatabaseManager
from src.storage.models import IncidentRecord, TripwireRecord, ZoneRecord, utc_now_iso
from src.tracking.tracker import ByteTracker, TrackedObject
from src.utils.config_loader import (
    get_project_root,
    load_events_config,
    load_settings,
    load_zones_config,
)
from src.utils.geometry_projection import PerimeterGISProjector
from src.zones.tripwire import Tripwire, TripwireCrossingResult
from src.zones.zone import Zone
from src.zones.zone_manager import ZoneEvaluationResult, ZoneManager

logger = logging.getLogger(__name__)


class _CameraPipelineSlot:
    """Holds per-camera CV state: tracker, zone manager, tripwires, event engine, and motion analytics."""

    def __init__(
        self,
        camera_id: str,
        settings: Dict[str, Any],
        events_config: Dict[str, Any],
        zones: List[Zone],
        tripwires: List[Tripwire],
        fps_target: float = 20.0,
    ) -> None:
        self.camera_id = camera_id
        self.fps_target = fps_target
        self.tracker = ByteTracker.from_config(settings, frame_rate=int(fps_target))
        self.zone_manager = ZoneManager(zones=zones, tripwires=tripwires)
        self.tripwires = tripwires
        self.event_engine = EventEngine(config=events_config)
        self.motion_analytics = MotionAnalyticsEngine(fps=fps_target)
        self.motion_profiles: Dict[int, TrackMotionProfile] = {}
        self.frame_idx = 0
        self.last_process_time = 0.0
        self.rolling_fps = 0.0
        self.active_tracks: List[TrackedObject] = []
        self.latest_frame_telemetry: Dict[str, Any] = {}
        self.recent_incidents: List[str] = []
        self.red_zone_alarm_latched: set[str] = set()
        self.tripwire_alarm_latched: set[str] = set()
        self.red_zone_empty_since: Dict[str, float] = {}
        self.has_looped: bool = False
        self.recorded_video_incidents: set[Tuple[str, str, str]] = set()
        self.recorded_source_events: set[Tuple[str, str]] = set()
        self.recorded_sources: set[str] = set()
        self.video_total_frames: Optional[int] = None
        self.background_incident_signatures: deque[Tuple[int, str, str, str, float, float, float]] = deque(maxlen=512)

    def is_replayed_background_incident(
        self,
        event: PerimeterEvent,
        frame_width: int,
        frame_height: int,
        loop_count: int,
        is_looping_video: bool = True,
        now: Optional[float] = None,
        cooldown_seconds: float = 60.0,
    ) -> bool:
        """Suppress the same non-identifying event scene when a video loops or replays."""
        curr_time = time.time() if now is None else now
        source_id = event.zone_id or str(event.details.get("tripwire_id") or event.zone_name or "zone")
        event_signature = (event.event_type, source_id, event.object_class)
        source_signature = (event.event_type, source_id)

        point = (
            event.details.get("bottom_center")
            or event.details.get("intersection_point")
            or event.details.get("current_point")
        )
        has_point = isinstance(point, (list, tuple)) and len(point) >= 2
        x = float(point[0]) / max(frame_width, 1) if has_point else 0.5
        y = float(point[1]) / max(frame_height, 1) if has_point else 0.5

        # Suppress repeated video scenes for a bounded window. Active incident
        # correlation in SQLite continues after this replay window expires.
        for item in self.background_incident_signatures:
            if len(item) == 7:
                _, event_type, previous_source, object_class, previous_x, previous_y, prev_time = item
                if (event_type, previous_source, object_class) == event_signature:
                    if prev_time > 0 and (curr_time - prev_time) < cooldown_seconds:
                        if not has_point or (abs(previous_x - x) <= 0.25 and abs(previous_y - y) <= 0.25):
                            return True

        self.background_incident_signatures.append(
            (loop_count, *event_signature, x, y, curr_time)
        )
        self.recorded_video_incidents.add(event_signature)
        self.recorded_source_events.add(source_signature)
        self.recorded_sources.add(source_id)
        return False


class PipelineCoordinator:
    """Enterprise multi-camera Computer Vision coordinator and real-time telemetry gateway."""

    _instance: Optional["PipelineCoordinator"] = None
    _lock = threading.RLock()

    def __init__(
        self,
        db: Optional[DatabaseManager] = None,
        camera_manager: Optional[CameraManager] = None,
        incident_service: Optional[IncidentService] = None,
    ) -> None:
        self.db = db or DatabaseManager.get_instance()
        self.camera_manager = camera_manager or CameraManager.get_instance(self.db)
        self.incident_service = incident_service or IncidentService(self.db)

        # Global configs
        self.settings = load_settings()
        self.events_config = load_events_config()
        self.zones_config = load_zones_config()

        # Shared detector (with CUDA lock for thread safety)
        self._detector: Optional[YOLODetector] = None
        self._det_lock = threading.Lock()
        self._plate_reader = None
        self._plate_reader_error: Optional[str] = None
        self._plate_reader_lock = threading.Lock()

        # Shared analytics & evidence
        snap_cfg = self.events_config.get("alerts", {}).get("snapshots", {})
        snap_output = (
            self.settings.get("outputs", {}).get("snapshot_output_dir")
            or snap_cfg.get("output_dir", "outputs/snapshots")
        )
        self.snapshot_manager = SnapshotManager(
            output_dir=snap_output,
            jpeg_quality=int(snap_cfg.get("jpeg_quality", 90)),
            max_files=int(snap_cfg.get("max_files", 500)),
            enabled=bool(snap_cfg.get("enabled", True)),
        )
        self.threat_engine = ThreatEngine()
        self.alert_engine = AlertEngine(
            config=self.events_config,
            snapshot_manager=self.snapshot_manager,
            threat_engine=self.threat_engine,
        )

        # Hardware Arduino Nano Actuator Bridge
        arduino_cfg = self.settings.get("hardware", {}).get("arduino", {})
        self.arduino_controller = ArduinoController(
            port=arduino_cfg.get("port"),
            baud_rate=int(arduino_cfg.get("baud_rate", 115200)),
            timeout=float(arduino_cfg.get("timeout_seconds", 1.0)),
            auto_reconnect=bool(arduino_cfg.get("auto_reconnect", True)),
            enabled=bool(arduino_cfg.get("enabled", True)),
        )
        self._hardware_alert_hold_until: float = 0.0
        self._last_hardware_threat: str = "P1"

        # Camera pipeline slots
        self._slots: Dict[str, _CameraPipelineSlot] = {}
        self._slots_lock = threading.RLock()

        # Background processing worker
        self._stop_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None
        self._event_loop: Optional[asyncio.AbstractEventLoop] = None

        # Fallback file captures for file-based camera sources
        self._file_caps: Dict[str, cv2.VideoCapture] = {}
        self._fallback_loop_counts: Dict[str, int] = {}
        self._looping_video_event_signatures: Dict[str, Dict[Tuple[str, str, int, int], float]] = {}
        self._looping_video_event_lock = threading.Lock()
        self.incident_clear_seconds = float(
            self.events_config.get("incidents", {}).get("clear_cooldown_seconds", 60.0)
        )

        # Optional ANPR License Plate Reader
        self._plate_reader = None
        self._plate_reader_lock = threading.Lock()
        self._plate_reader_error: Optional[str] = None

    @classmethod
    def get_instance(cls) -> "PipelineCoordinator":
        """Singleton accessor for application-wide pipeline coordinator."""
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Reset singleton instance."""
        with cls._lock:
            if cls._instance is not None:
                cls._instance.stop()
                cls._instance = None

    def set_event_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Register FastAPI running event loop for WebSocket broadcasting."""
        self._event_loop = loop

    def get_active_tracks(self, camera_id: str) -> List[Any]:
        """Return thread-safe snapshot of active tracks for camera."""
        slot = self._slots.get(camera_id)
        if slot and slot.active_tracks:
            return list(slot.active_tracks)
        return []

    def initialize_detector(self) -> None:
        """Instantiate YOLO detector if not already initialized."""
        with self._det_lock:
            if self._detector is None:
                try:
                    logger.info("Initializing YOLO detector for PipelineCoordinator...")
                    self._detector = YOLODetector.from_config(self.settings)
                    logger.info("YOLO detector loaded successfully on device: %s", self._detector.device)
                except Exception as e:
                    logger.error("Failed to initialize YOLO detector: %s", e, exc_info=True)
                    raise

    def _build_camera_slot(self, camera_id: str, fps_target: float = 20.0) -> _CameraPipelineSlot:
        """Build a pipeline slot for a specific camera with its associated zones and tripwires."""
        # 1. Fetch zones from SQLite for this camera
        zone_records = self.db.list_zones(camera_id=camera_id, active_only=True)

        zones: List[Zone] = []
        for zrec in zone_records:
            zone_color = tuple(int(c) for c in (zrec.color or [0, 220, 0]))
            # Colors are stored in OpenCV BGR order. The red secure-core box is
            # intentionally distinct from amber warning/sterile buffers.
            if len(zone_color) >= 3 and zone_color[2] >= 150 and zone_color[1] < 80 and zone_color[0] < 80:
                zone_tier = "RESTRICTED_CORE"
            elif len(zone_color) >= 3 and zone_color[2] >= 150 and zone_color[1] >= 80:
                zone_tier = "STERILE_BUFFER"
            elif len(zone_color) >= 3 and zone_color[1] >= 120 and zone_color[2] < 100:
                zone_tier = "TRANSIT_CORRIDOR"
            else:
                zone_tier = "EARLY_WARNING"
            z_dict = {
                "id": zrec.id,
                "name": zrec.name,
                "camera_id": zrec.camera_id,
                "description": zrec.description,
                "coordinate_mode": zrec.coordinate_mode,
                "zone_type": zrec.zone_type,
                "tier": zone_tier,
                "security_level": zrec.security_level,
                "max_dwell_seconds": zrec.max_dwell_seconds,
                "max_occupancy": zrec.max_occupancy,
                "polygon": zrec.polygon,
                "color": zrec.color,
                "active": zrec.active,
            }
            zones.append(Zone.from_dict(z_dict))

        # 2. Fetch tripwires from SQLite for this camera
        tw_records = self.db.list_tripwires(camera_id=camera_id, active_only=True)

        tripwires: List[Tripwire] = []
        for twrec in tw_records:
            if len(twrec.line_coordinates) >= 2:
                tw = Tripwire(
                    tripwire_id=twrec.id,
                    name=twrec.name,
                    line_coordinates=twrec.line_coordinates,
                    camera_id=twrec.camera_id,
                    description=twrec.description,
                    coordinate_mode=twrec.coordinate_mode,
                    directional_vector=twrec.directional_vector,
                    severity=twrec.severity,
                    active=twrec.active,
                )
                tripwires.append(tw)

        slot = _CameraPipelineSlot(
            camera_id=camera_id,
            settings=self.settings,
            events_config=self.events_config,
            zones=zones,
            tripwires=tripwires,
            fps_target=fps_target,
        )

        # Pre-seed previously recorded incident signatures from database to avoid re-alerting on existing incidents
        try:
            recent_db_incidents = self.db.list_incidents(camera_id=camera_id, limit=50)
            for r_inc in recent_db_incidents:
                s_id = r_inc.zone_id or r_inc.tripwire_id or "zone"
                slot.recorded_sources.add(s_id)
                slot.recorded_source_events.add((r_inc.event_type, s_id))
                if r_inc.object_class:
                    slot.recorded_video_incidents.add((r_inc.event_type, s_id, r_inc.object_class))
        except Exception as e:
            logger.debug("Could not pre-seed slot recorded incidents: %s", e)

        return slot

    def _get_or_create_slot(self, camera_id: str, fps_target: float = 20.0) -> _CameraPipelineSlot:
        """Get or initialize pipeline slot for camera."""
        with self._slots_lock:
            if camera_id not in self._slots:
                self._slots[camera_id] = self._build_camera_slot(camera_id, fps_target)
            return self._slots[camera_id]

    def reload_camera_slot(self, camera_id: str) -> None:
        """Reload zones/tripwires for a camera when modified in database."""
        with self._slots_lock:
            rec = self.camera_manager.get_camera(camera_id)
            fps = rec.fps_target if rec and rec.fps_target else 20.0
            self._slots[camera_id] = self._build_camera_slot(camera_id, fps)
            logger.info("Reloaded pipeline slot for camera '%s'", camera_id)

    def start(self, loop: Optional[asyncio.AbstractEventLoop] = None) -> None:
        """Start the background Computer Vision processing loop."""
        if loop is not None:
            self.set_event_loop(loop)

        with self._lock:
            if self._worker_thread is not None and self._worker_thread.is_alive():
                logger.info("PipelineCoordinator is already running.")
                return

            self.initialize_detector()
            self._stop_event.clear()
            self._worker_thread = threading.Thread(
                target=self._processing_loop,
                name="PerimeterCVCoordinator",
                daemon=True,
            )
            self._worker_thread.start()
            logger.info("PipelineCoordinator worker thread started successfully.")

    def stop(self) -> None:
        """Stop background worker thread and release resources."""
        with self._lock:
            self._stop_event.set()
            if self._worker_thread is not None and self._worker_thread.is_alive():
                self._worker_thread.join(timeout=2.0)
                self._worker_thread = None

            # Release file captures
            for cap in self._file_caps.values():
                try:
                    cap.release()
                except Exception:
                    pass
            self._file_caps.clear()

            # Close Arduino hardware connection
            if hasattr(self, "arduino_controller") and self.arduino_controller:
                try:
                    self.arduino_controller.close()
                except Exception:
                    pass

            logger.info("PipelineCoordinator stopped.")

    def _read_frame_for_camera(self, camera_id: str) -> Tuple[bool, Optional[np.ndarray]]:
        """Retrieve freshest frame from live camera worker or fallback video file."""
        # 1. First try running worker
        if self.camera_manager.is_camera_running(camera_id):
            success, frame = self.camera_manager.get_camera_frame(camera_id, timeout=0.08)
            if success and frame is not None and getattr(frame, "size", 0) > 0:
                return True, frame

        # 2. Check camera record for local video file
        rec = self.camera_manager.get_camera(camera_id)
        if rec and rec.stream_url and Path(rec.stream_url).exists():
            path_str = str(Path(rec.stream_url).resolve())
            if path_str not in self._file_caps:
                cap = cv2.VideoCapture(path_str)
                self._file_caps[path_str] = cap
            else:
                cap = self._file_caps[path_str]

            if cap and cap.isOpened():
                ret, frame = cap.read()
                if not ret or frame is None:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    self._fallback_loop_counts[camera_id] = (
                        self._fallback_loop_counts.get(camera_id, 0) + 1
                    )
                    slot = self._slots.get(camera_id)
                    if slot:
                        slot.has_looped = True
                    ret, frame = cap.read()
                if ret and frame is not None and getattr(frame, "size", 0) > 0:
                    return True, frame

        # 3. If worker not yet running and not remote RTSP, start it on demand
        if rec and not (rec.stream_url and rec.stream_url.lower().startswith("rtsp://")):
            if self.camera_manager.start_camera(camera_id):
                success, frame = self.camera_manager.get_camera_frame(camera_id, timeout=0.08)
                if success and frame is not None and getattr(frame, "size", 0) > 0:
                    return True, frame

        # A camera may only be inferred from its own registered source. Never substitute
        # another camera's cached frame or the sample clip: that creates false live detections.
        return False, None

    def _broadcast_ws(self, payload: Dict[str, Any]) -> None:
        """Schedule WebSocket broadcast on FastAPI event loop safely across threads."""
        if self._event_loop is None or not self._event_loop.is_running():
            return
        if ws_manager.active_connections_count == 0:
            return

        try:
            asyncio.run_coroutine_threadsafe(ws_manager.broadcast_json(payload), self._event_loop)
        except Exception as e:
            logger.debug("Could not schedule WS broadcast: %s", e)

    def _is_duplicate_shared_video_event(
        self,
        source_key: Optional[str],
        event: PerimeterEvent,
        frame_width: int,
        frame_height: int,
        now: float,
        cooldown_seconds: float,
    ) -> bool:
        """Suppress the same scene event when one looping clip feeds multiple camera tiles."""
        if not source_key:
            return False

        point = (
            event.details.get("bottom_center")
            or event.details.get("intersection_point")
            or event.details.get("current_point")
        )
        has_point = isinstance(point, (list, tuple)) and len(point) >= 2
        x = float(point[0]) / max(frame_width, 1) if has_point else 0.5
        y = float(point[1]) / max(frame_height, 1) if has_point else 0.5
        signature = (
            event.event_type,
            event.object_class,
            round(x * 5),
            round(y * 5),
        )

        with self._looping_video_event_lock:
            seen = self._looping_video_event_signatures.setdefault(source_key, {})
            previous_time = seen.get(signature)
            if previous_time is not None and now - previous_time < cooldown_seconds:
                return True
            seen[signature] = now
        return False

    def _processing_loop(self) -> None:
        """Continuous background execution loop running CV inference across active cameras."""
        logger.info("PipelineCoordinator processing loop entered.")

        while not self._stop_event.is_set():
            loop_start = time.perf_counter()
            cameras = self.camera_manager.list_cameras(enabled_only=True)
            # Process only explicitly registered and enabled cameras.
            cam_ids = [c.id for c in cameras]

            for cid in cam_ids:
                if self._stop_event.is_set():
                    break

                try:
                    self._process_camera_step(cid)
                except Exception as e:
                    logger.error("Error processing camera step for '%s': %s", cid, e, exc_info=True)

            elapsed = time.perf_counter() - loop_start
            # Target ~15 FPS across cameras
            target_interval = 0.065
            sleep_time = max(0.005, target_interval - elapsed)
            time.sleep(sleep_time)

        logger.info("PipelineCoordinator processing loop exited.")

    def _process_camera_step(self, camera_id: str) -> None:
        """Execute one complete CV cycle for a single camera: YOLO -> ByteTrack -> Zones -> Tripwires -> Events -> Threat -> SQLite -> WS."""
        slot = self._get_or_create_slot(camera_id)

        # 1. Grab Frame
        success, frame = self._read_frame_for_camera(camera_id)
        if not success or frame is None or frame.size == 0:
            return
        telemetry = self.camera_manager.get_camera_telemetry(camera_id)
        loop_count = (
            telemetry.loop_count
            if telemetry is not None
            else self._fallback_loop_counts.get(camera_id, 0)
        )
        if loop_count > 0:
            slot.has_looped = True

        rec = self.camera_manager.get_camera(camera_id)
        is_looping_video = bool(
            rec
            and (
                str(rec.source_type).lower() in ("file", "recorded", "video", "sample")
                or (
                    rec.stream_url
                    and any(
                        rec.stream_url.lower().endswith(ext)
                        for ext in (".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v")
                    )
                )
                or (
                    rec.stream_url
                    and any(
                        token in rec.stream_url.lower()
                        for token in ("sample", "demo", "recording", "recordings/", "recordings\\", "input/")
                    )
                )
                or (rec.stream_url and Path(rec.stream_url).exists())
                or getattr(rec, "demo_mode", False)
            )
        ) or bool(
            (telemetry is not None and telemetry.loop_count > 0)
            or self._fallback_loop_counts.get(camera_id, 0) > 0
            or slot.has_looped
        )
        is_background_demo = is_looping_video
        video_source_key: Optional[str] = None
        if is_looping_video and rec and rec.stream_url:
            source_path = Path(rec.stream_url)
            if not source_path.is_absolute():
                source_path = get_project_root() / source_path
            try:
                video_source_key = str(source_path.resolve())
            except OSError:
                video_source_key = str(source_path)

        # Resilient loop check: detect when video has reached its end frame count
        if is_looping_video and slot.video_total_frames is None and rec and rec.stream_url:
            try:
                p = Path(rec.stream_url)
                if not p.is_absolute():
                    p = get_project_root() / p
                if p.exists():
                    probe_cap = cv2.VideoCapture(str(p))
                    fc = int(probe_cap.get(cv2.CAP_PROP_FRAME_COUNT))
                    probe_cap.release()
                    if fc > 0:
                        slot.video_total_frames = fc
            except Exception:
                pass

        if slot.video_total_frames and slot.frame_idx > slot.video_total_frames:
            slot.has_looped = True
            loop_count = max(loop_count, 1)

        t0 = time.perf_counter()
        now = time.time()
        slot.frame_idx += 1
        h, w = frame.shape[:2]

        # 2. YOLO Detection
        with self._det_lock:
            if self._detector is None:
                return
            detections = self._detector.detect(frame)
        det_ms = (time.perf_counter() - t0) * 1000.0

        # 3. ByteTracker Update
        t_track = time.perf_counter()
        tracked_objects = slot.tracker.update(detections, frame_idx=slot.frame_idx)
        slot.active_tracks = tracked_objects
        track_ms = (time.perf_counter() - t_track) * 1000.0

        # 4. Motion Profiles
        motion_profiles = slot.motion_analytics.update(
            tracks=tracked_objects,
            zones=slot.zone_manager.zones,
            tripwires=slot.tripwires,
            frame_width=w,
            frame_height=h,
            timestamp=now,
        )
        slot.motion_profiles = motion_profiles

        # 5. Zone Evaluation
        zone_eval = slot.zone_manager.evaluate(
            tracks=tracked_objects,
            frame_width=w,
            frame_height=h,
            frame_idx=slot.frame_idx,
            timestamp=now,
            fps=slot.fps_target,
        )

        # One alarm per category per red-zone occupancy episode. This allows a
        # person and a vehicle to each raise their own alert if both enter.
        active_red_zone_ids = {
            zone.zone_id
            for zone in slot.zone_manager.zones
            if str(zone.tier) == "RESTRICTED_CORE"
            and len(zone.color) >= 3
            and zone.color[2] >= 150
            and zone.color[1] < 80
            and zone.color[0] < 80
        }
        for red_zone_id in active_red_zone_ids:
            occupancy = zone_eval.zone_occupancies.get(red_zone_id)
            if occupancy is not None and occupancy.occupancy_count > 0:
                slot.red_zone_empty_since.pop(red_zone_id, None)
            elif any(key.startswith(f"{red_zone_id}|") for key in slot.red_zone_alarm_latched):
                empty_since = slot.red_zone_empty_since.setdefault(red_zone_id, now)
                # Require a sustained clear period so momentary detector gaps
                # do not resolve an incident or re-arm the same alarm.
                if now - empty_since >= self.incident_clear_seconds:
                    self.db.resolve_active_incidents_for_zone(
                        camera_id=camera_id,
                        zone_id=red_zone_id,
                        notes="Restricted zone remained clear past the resolution cooldown",
                    )
                    slot.red_zone_alarm_latched = {
                        key for key in slot.red_zone_alarm_latched
                        if not key.startswith(f"{red_zone_id}|")
                    }
                    slot.red_zone_empty_since.pop(red_zone_id, None)

        # 6.5 ANPR License Plate Recognition & Vehicle Attribute Extraction
        vehicle_detections = [d for d in detections if d.category == "VEHICLE"]
        plate_results: List[Dict[str, Any]] = []
        plate_status = "disabled"
        plate_cfg = self.settings.get("detection", {}).get("license_plate", {})
        if plate_cfg.get("enabled", True) and vehicle_detections:
            plate_reader = self._get_plate_reader(str(plate_cfg.get("ocr_model", "cct-xs-v2-global-model")))
            if plate_reader:
                try:
                    plate_results = plate_reader.predict(frame)
                    plate_status = "active"
                except Exception as exc:
                    plate_status = f"error: {type(exc).__name__}"
                    logger.warning("Live plate recognition failed for %s: %s", camera_id, exc)
            else:
                plate_status = self._plate_reader_error or "unavailable"

        # Pre-calculate track colors, license plates, person apparel colors, and IFF status
        track_color_map: Dict[int, str] = {}
        track_plate_map: Dict[int, Dict[str, Any]] = {}
        track_apparel_map: Dict[int, str] = {}
        track_iff_map: Dict[int, str] = {}
        for trk in tracked_objects:
            if trk.class_name in ("car", "truck", "bus", "motorcycle", "vehicle"):
                v_col = self._estimate_vehicle_color(frame, trk.box)
                track_color_map[trk.track_id] = v_col
                v_plate = self._find_plate_for_vehicle(plate_results, trk.box)
                if v_plate:
                    track_plate_map[trk.track_id] = v_plate
            elif trk.class_name == "person":
                p_col = self._estimate_apparel_color(frame, trk.box)
                track_apparel_map[trk.track_id] = p_col
                iff_res = self._estimate_soldier_iff(frame, trk.box)
                track_iff_map[trk.track_id] = iff_res

        red_zone_occupied = any(
            (zone_eval.zone_occupancies.get(zone_id) is not None)
            and zone_eval.zone_occupancies[zone_id].occupancy_count > 0
            for zone_id in active_red_zone_ids
        )
        red_zone_person_occupied = any(
            any(
                track.class_name == "person"
                and track_iff_map.get(track.track_id, "HOSTILE") == "HOSTILE"
                for track in zone_eval.zone_occupancies[zone_id].occupants
            )
            for zone_id in active_red_zone_ids
            if zone_id in zone_eval.zone_occupancies
        )
        red_zone_vehicle_occupied = any(
            any(track.category == "VEHICLE" for track in zone_eval.zone_occupancies[zone_id].occupants)
            for zone_id in active_red_zone_ids
            if zone_id in zone_eval.zone_occupancies
        )
        red_zone_weapon_occupied = any(
            any(track.category == "WEAPON" for track in zone_eval.zone_occupancies[zone_id].occupants)
            for zone_id in active_red_zone_ids
            if zone_id in zone_eval.zone_occupancies
        )

        # 6. Tripwire Crossings (evaluated by ZoneManager)
        tripwire_crossings = zone_eval.tripwire_crossings

        # 7. Event Engine Processing
        events = slot.event_engine.update(
            zone_evaluation=zone_eval,
            active_tracks=tracked_objects,
            timestamp=now,
            frame_idx=slot.frame_idx,
            motion_profiles=motion_profiles,
        )

        # Attach vehicle metadata, apparel color & weapon category to events
        for ev in events:
            if ev.track_id is not None:
                if ev.track_id in track_color_map:
                    ev.details["vehicle_color"] = track_color_map[ev.track_id]
                if ev.track_id in track_plate_map:
                    ev.details["license_plate"] = track_plate_map[ev.track_id].get("plate_number")
                    ev.details["license_plate_confidence"] = track_plate_map[ev.track_id].get("confidence")
                if ev.track_id in track_apparel_map:
                    ev.details["apparel_color"] = track_apparel_map[ev.track_id]
            if ev.object_class in ("gun", "firearm", "knife", "blade", "weapon"):
                ev.details["category"] = "WEAPON"

        # Add perimeter breach events from tripwires if crossed
        for cr in tripwire_crossings:
            if cr.is_breach:
                cr_dict = cr.to_dict()
                tr_box = None
                if cr.track_id is not None:
                    matched_trk = next((t for t in tracked_objects if t.track_id == cr.track_id), None)
                    if matched_trk:
                        tr_box = list(matched_trk.box)
                events.append(
                    PerimeterEvent(
                        event_type="VIRTUAL_TRIPWIRE_BREACH",
                        timestamp=cr.timestamp,
                        frame_idx=cr.frame_idx,
                        zone_id=None,
                        zone_name=cr.tripwire_name,
                        track_id=cr.track_id,
                        object_class=cr.object_class,
                        severity=cr.severity,
                        details={**cr_dict, "tripwire_id": cr.tripwire_id, "box": tr_box},
                    )
                )

        # 8. Alert Engine & Threat Evaluation
        alerts: List[AlertDecision] = []
        highest_threat_str: Optional[str] = "P1" if red_zone_occupied else None
        # Keep the live alarm state active for as long as an object remains inside
        # the red zone. Incident creation and radio dispatch remain edge-triggered.
        has_active_breach = red_zone_occupied

        for ev in events:
            ev.details["camera_id"] = camera_id
            event_zone = next((zone for zone in slot.zone_manager.zones if zone.zone_id == ev.zone_id), None)
            if event_zone is not None:
                ev.details["tier"] = str(event_zone.tier)
                ev.details["zone_color"] = list(event_zone.color)

            is_friendly_guard = (ev.track_id in track_iff_map and track_iff_map[ev.track_id] == "FRIENDLY")
            is_red_zone_person_entry = bool(
                ev.event_type == "OBJECT_ENTERED_ZONE"
                and ev.object_class == "person"
                and not is_friendly_guard
                and event_zone is not None
                and str(event_zone.tier) == "RESTRICTED_CORE"
                and len(event_zone.color) >= 3
                and event_zone.color[2] >= 150
                and event_zone.color[1] < 80
                and event_zone.color[0] < 80
                and f"{event_zone.zone_id}|PERSON" not in slot.red_zone_alarm_latched
            )
            is_hostile_intruder_alert = bool(
                ev.object_class == "person"
                and track_iff_map.get(ev.track_id) == "HOSTILE"
                and f"HOSTILE|{ev.track_id or 'anon'}" not in slot.red_zone_alarm_latched
            )
            is_red_zone_vehicle_entry = bool(
                ev.event_type == "OBJECT_ENTERED_ZONE"
                and ev.object_class in ("car", "truck", "bus", "motorcycle", "vehicle")
                and event_zone is not None
                and str(event_zone.tier) == "RESTRICTED_CORE"
                and len(event_zone.color) >= 3
                and event_zone.color[2] >= 150
                and event_zone.color[1] < 80
                and event_zone.color[0] < 80
                and f"{event_zone.zone_id}|VEHICLE" not in slot.red_zone_alarm_latched
            )
            weapon_key = f"{event_zone.zone_id if event_zone else 'ALL'}|WEAPON"
            is_weapon_threat = bool(
                (
                    ev.object_class in ("gun", "firearm", "rifle", "pistol", "knife", "blade", "weapon")
                    or ev.details.get("category") == "WEAPON"
                )
                and weapon_key not in slot.red_zone_alarm_latched
            )
            tw_id = str(ev.details.get("tripwire_id") or ev.zone_id or "default")
            is_tripwire_breach = bool(
                ev.event_type == "VIRTUAL_TRIPWIRE_BREACH"
                and f"TRIPWIRE|{tw_id}" not in slot.tripwire_alarm_latched
            )
            drone_key = f"{event_zone.zone_id if event_zone else 'AIRSPACE'}|DRONE"
            is_drone_threat = bool(
                (
                    ev.object_class in ("drone", "uav", "airplane", "quadcopter")
                    or ev.details.get("category") == "DRONE"
                )
                and drone_key not in slot.red_zone_alarm_latched
            )

            # Operator requested audible alarms & incidents on person entry into core,
            # vehicle intrusion, weapon threats, drone threats, tripwire breaches,
            # or any hostile intruder detection (even in transit corridors).
            if not (is_red_zone_person_entry or is_red_zone_vehicle_entry or is_weapon_threat or is_drone_threat or is_tripwire_breach or is_hostile_intruder_alert):
                continue

            if slot.is_replayed_background_incident(
                ev,
                w,
                h,
                loop_count=loop_count,
                is_looping_video=is_looping_video,
                now=now,
                cooldown_seconds=self.incident_service.dedup_window_seconds,
            ):
                logger.debug(
                    "Suppressing replayed/duplicate incident for camera %s (%s, %s)",
                    camera_id,
                    ev.event_type,
                    ev.zone_id or ev.zone_name,
                )
                continue

            if is_looping_video and self._is_duplicate_shared_video_event(
                video_source_key,
                ev,
                w,
                h,
                now=now,
                cooldown_seconds=self.incident_service.dedup_window_seconds,
            ):
                logger.debug(
                    "Suppressing duplicate shared-video incident for source %s (%s, %s)",
                    video_source_key,
                    ev.event_type,
                    ev.zone_id or ev.zone_name,
                )
                continue

            if event_zone and (is_red_zone_person_entry or is_red_zone_vehicle_entry):
                entry_category = "PERSON" if is_red_zone_person_entry else "VEHICLE"
                slot.red_zone_alarm_latched.add(f"{event_zone.zone_id}|{entry_category}")
            if is_hostile_intruder_alert:
                slot.red_zone_alarm_latched.add(f"HOSTILE|{ev.track_id or 'anon'}")
            if is_weapon_threat:
                slot.red_zone_alarm_latched.add(weapon_key)
            if is_drone_threat:
                slot.red_zone_alarm_latched.add(drone_key)
            if is_tripwire_breach:
                slot.tripwire_alarm_latched.add(f"TRIPWIRE|{tw_id}")

            m_prof = motion_profiles.get(ev.track_id) if ev.track_id else None
            dec = self.alert_engine.process_event(
                event=ev,
                frame=frame,
                motion_profile=m_prof,
                zone_tier=ev.details.get("tier"),
            )
            alerts.append(dec)

            # Determine highest threat level
            th_lvl = dec.threat_level
            if th_lvl in ("P0", "P1", "P2", "P3", "P4"):
                if highest_threat_str is None or th_lvl < highest_threat_str:
                    highest_threat_str = th_lvl

            if dec.alert_triggered or th_lvl in ("P0", "P1"):
                has_active_breach = True

                # Persist Incident to SQLite
                inc_record = IncidentRecord.from_alert_decision(dec, camera_id=camera_id)
                # Ensure foreign key consistency with database
                valid_zone_ids = set(z.zone_id for z in slot.zone_manager.zones)
                if inc_record.zone_id and inc_record.zone_id not in valid_zone_ids:
                    inc_record.zone_id = None
                valid_tw_ids = set(tw.tripwire_id for tw in slot.tripwires)
                if inc_record.tripwire_id and inc_record.tripwire_id not in valid_tw_ids:
                    inc_record.tripwire_id = None

                try:
                    inc_record, incident_created = self.incident_service.create_or_update_incident(
                        inc_record, camera_id=camera_id
                    )
                    if incident_created:
                        slot.recent_incidents.append(inc_record.id)
                    else:
                        # Keep the existing case and event history fresh without
                        # repeating sirens, dispatches, or a new-alert broadcast.
                        self._broadcast_ws({
                            "type": "INCIDENT_EVENT_UPDATED",
                            "incident_id": inc_record.id,
                            "camera_id": camera_id,
                            "event_type": ev.event_type,
                            "last_detected_at": inc_record.last_detected_at,
                            "status": inc_record.status,
                        })
                        continue
                except Exception as e:
                    logger.debug("Incident creation note: %s", e)
                    continue

                # Autonomous Tactical AI Agent Evaluation & Wireless Radio Dispatch
                dispatch_dto = None
                try:
                    v_col = track_color_map.get(ev.track_id)
                    v_pl = track_plate_map.get(ev.track_id, {}).get("plate_number") if track_plate_map.get(ev.track_id) else None
                    p_col = track_apparel_map.get(ev.track_id)

                    dispatch_rec = tactical_agent.evaluate_and_dispatch(
                        camera_id=camera_id,
                        event_type=ev.event_type,
                        severity=th_lvl,
                        object_class=ev.object_class,
                        track_id=ev.track_id,
                        zone_name=ev.zone_name,
                        zone_tier=ev.details.get("tier"),
                        is_armed=bool(getattr(dec.threat_assessment, "weapon_detected", False)) or (ev.object_class and ev.object_class.lower() in ("gun", "knife", "weapon")),
                        weapon_type=getattr(dec.threat_assessment, "weapon_type", None),
                        is_tripwire="TRIPWIRE" in ev.event_type.upper(),
                        tripwire_name=ev.zone_name if "TRIPWIRE" in ev.event_type.upper() else None,
                        speed_kmh=(getattr(m_prof, "speed_kmh", getattr(m_prof, "speed_px_per_sec", 0.0) / 10.0) if m_prof else 0.0),
                        dwell_seconds=float(ev.details.get("dwell_duration_seconds", 0.0)),
                        vehicle_color=v_col,
                        license_plate=v_pl,
                        apparel_color=p_col,
                    )
                    if dispatch_rec:
                        dispatch_dto = dispatch_rec.to_dict()
                        inc_record.details["dispatch_id"] = dispatch_rec.dispatch_id
                        if v_col:
                            inc_record.details["vehicle_color"] = v_col
                        if v_pl:
                            inc_record.details["license_plate"] = v_pl
                        if p_col:
                            inc_record.details["apparel_color"] = p_col
                        inc_record.status = "GUARD_DISPATCHED"
                        try:
                            from src.incidents.schemas import GuardDispatchInfo
                            self.incident_service.dispatch_guard(
                                incident_id=inc_record.id,
                                dispatch_info=GuardDispatchInfo(
                                    guard_callsign=dispatch_rec.recipient_callsign,
                                    target_zone=dispatch_rec.sector,
                                    dispatched_by="TACTICAL_AI_AGENT",
                                    guard_name=dispatch_rec.recipient_officer,
                                    contact_channel=dispatch_rec.radio_channel,
                                    priority=dispatch_rec.threat_level,
                                    instructions=dispatch_rec.radio_transmission_text,
                                ),
                                operator_id="TACTICAL_AI_AGENT",
                                notes=f"Autonomously dispatched to {dispatch_rec.recipient_callsign} over {dispatch_rec.radio_channel}",
                            )
                        except Exception as dex:
                            logger.debug("Auto-dispatch transition note: %s", dex)

                        # Broadcast distinct AGENT_WIRELESS_DISPATCH event
                        self._broadcast_ws({
                            "type": "AGENT_WIRELESS_DISPATCH",
                            **dispatch_dto,
                            "incident_id": inc_record.id,
                            "status": "GUARD_DISPATCHED",
                            "vehicle_color": v_col,
                            "license_plate": v_pl,
                            "apparel_color": p_col,
                        })
                except Exception as e:
                    logger.error("Tactical agent autonomous dispatch error: %s", e, exc_info=True)

                # Broadcast immediate alert notification
                alert_payload = {
                    "type": "PERIMETER_ALERT",
                    "camera_id": camera_id,
                    "incident_id": inc_record.id,
                    "status": inc_record.status,
                    "threat_level": th_lvl,
                    "threat_score": dec.threat_score,
                    "event_type": ev.event_type,
                    "object_class": ev.object_class,
                    "track_id": ev.track_id,
                    "timestamp": now,
                    "message": dec.message,
                    "snapshot_path": dec.snapshot_path or "",
                    "thumbnail_path": dec.thumbnail_path or "",
                    "dispatch": dispatch_dto,
                    "vehicle_color": v_col,
                    "license_plate": v_pl,
                    "apparel_color": p_col,
                }
                self._broadcast_ws(alert_payload)

        # Calculate Rolling FPS
        total_latency_ms = (time.perf_counter() - t0) * 1000.0
        if slot.last_process_time > 0:
            inst_fps = 1.0 / max(0.001, time.perf_counter() - slot.last_process_time)
            slot.rolling_fps = 0.8 * slot.rolling_fps + 0.2 * inst_fps if slot.rolling_fps > 0 else inst_fps
        else:
            slot.rolling_fps = 15.0
        slot.last_process_time = time.perf_counter()

        # 9. Format Real Tracks DTO for Frontend
        tracks_dto: List[Dict[str, Any]] = []
        for trk in tracked_objects:
            x1, y1, x2, y2 = trk.box
            prof = motion_profiles.get(trk.track_id)
            vx, vy = prof.velocity_vector if prof else (0.0, 0.0)
            spd = prof.speed_px_per_sec if prof else 0.0

            # Find zones object is in
            in_zones = zone_eval.object_to_zones.get(trk.track_id, [])

            v_col = track_color_map.get(trk.track_id)
            v_pl = track_plate_map.get(trk.track_id)

            tracks_dto.append({
                "track_id": trk.track_id,
                "class_name": trk.class_name,
                "confidence": round(float(trk.confidence), 2),
                "box": [round(float(x1), 1), round(float(y1), 1), round(float(x2), 1), round(float(y2), 1)],
                "normalized_box": [
                    round(float(x1 / w), 4),
                    round(float(y1 / h), 4),
                    round(float(x2 / w), 4),
                    round(float(y2 / h), 4),
                ],
                "velocity": [round(float(vx), 1), round(float(vy), 1)],
                "speed_px_per_sec": round(float(spd), 1),
                "trail": [[round(float(pt[0]), 1), round(float(pt[1]), 1)] for pt in trk.trajectory[-12:]],
                "zones": in_zones,
                "threat_level": highest_threat_str,
                "is_breach": has_active_breach,
                "vehicle_color": v_col,
                "apparel_color": track_apparel_map.get(trk.track_id),
                "iff_status": track_iff_map.get(trk.track_id),
                "license_plate": v_pl.get("plate_number") if v_pl else None,
                "license_plate_confidence": v_pl.get("confidence") if v_pl else None,
            })

        # 10. Format Zones DTO
        zones_dto: List[Dict[str, Any]] = []
        for z in slot.zone_manager.zones:
            zd = z.to_dict()
            zones_dto.append({
                "id": zd["id"],
                "name": zd["name"],
                "tier": zd.get("tier", "TRANSIT_CORRIDOR"),
                "polygon": zd["polygon"],
                "coordinate_mode": zd["coordinate_mode"],
                "color": zd.get("color", [0, 255, 0]),
                "active": zd.get("active", True),
            })

        # 11. Format Tripwires DTO
        tripwires_dto: List[Dict[str, Any]] = []
        for tw in slot.tripwires:
            twd = tw.to_dict()
            pts = twd.get("line_coordinates", [])
            p_start = pts[0] if len(pts) > 0 else [0.0, 0.5]
            p_end = pts[1] if len(pts) > 1 else [1.0, 0.5]
            tripwires_dto.append({
                "id": twd["id"],
                "name": twd["name"],
                "start": p_start,
                "end": p_end,
                "coordinate_mode": twd.get("coordinate_mode", "normalized"),
                "direction": str(twd.get("directional_vector", "INBOUND")),
                "severity": twd.get("severity", "HIGH"),
                "active": twd.get("active", True),
            })

        # Entity Counts
        detected_persons = sum(1 for d in detections if d.class_name == "person")
        detected_vehicles = sum(1 for d in detections if d.class_name in ("car", "truck", "bus", "motorcycle", "vehicle"))
        detected_weapons = sum(1 for d in detections if d.category == "WEAPON")
        persons_count = max(sum(1 for t in tracked_objects if t.class_name == "person"), detected_persons)
        vehicles_count = max(sum(1 for t in tracked_objects if t.class_name in ("car", "truck", "bus", "motorcycle", "vehicle")), detected_vehicles)
        breaches_count = 1 if has_active_breach else 0

        # Detected vehicle banner for HUD
        detected_veh_dto = None
        for d in detections:
            if d.category == "VEHICLE":
                matched_p = self._find_plate_for_vehicle(plate_results, d.box)
                detected_veh_dto = {
                    "type": d.class_name.upper(),
                    "speed_kmh": 0.0,
                    "color": self._estimate_vehicle_color(frame, d.box),
                    "plate": matched_p["plate_number"] if matched_p else None,
                    "target_id": "VEH-LIVE",
                }
                break

        # Detected weapon banner for HUD
        detected_wep_dto = None
        for d in detections:
            if d.category == "WEAPON":
                detected_wep_dto = {
                    "type": "FIREARM" if "gun" in d.class_name.lower() else "KNIFE",
                    "confidence": round(float(d.confidence), 2),
                    "target_id": "WEAPON-LIVE",
                }
                break

        # Assemble full real-time telemetry payload
        telemetry_payload = {
            "type": "telemetry",
            "camera_id": camera_id,
            "timestamp": now,
            "frame_width": w,
            "frame_height": h,
            "fps": round(slot.rolling_fps, 1),
            "latency_ms": round(total_latency_ms, 1),
            "inference_ms": round(det_ms, 1),
            "active_tracks": len(tracked_objects),
            "highest_threat": highest_threat_str,
            "breach_active": has_active_breach,
            "red_zone_occupied": red_zone_occupied,
            "red_zone_person_occupied": red_zone_person_occupied,
            "red_zone_vehicle_occupied": red_zone_vehicle_occupied,
            "red_zone_weapon_occupied": red_zone_weapon_occupied,
            "counts": {
                "persons": persons_count,
                "vehicles": vehicles_count,
                "weapons": detected_weapons,
                "breaches": breaches_count,
            },
            "detections": [
                {
                    "class_name": d.class_name,
                    "category": d.category,
                    "confidence": round(float(d.confidence), 2),
                    "box": [round(float(c), 1) for c in d.box],
                    **({"vehicle_color": self._estimate_vehicle_color(frame, d.box)} if d.category == "VEHICLE" else {}),
                }
                for d in detections
            ],
            "license_plates": plate_results,
            "detected_vehicle": detected_veh_dto,
            "detected_weapon": detected_wep_dto,
            "model_capabilities": {
                "license_plate": plate_status,
                "firearm": "available: Custom YOLOv8 Weapon Model" if self._detector and getattr(self._detector, "weapon_model", None) else "available",
                "knife": "available: COCO class 43",
                "vehicle_color": "active: HSV Chromatic Analyzer",
            },
            "tracks": tracks_dto,
            "zones": zones_dto,
            "tripwires": tripwires_dto,
            "events_count": len(events),
        }

        slot.latest_frame_telemetry = telemetry_payload

        # Broadcast telemetry to WebSocket
        self._broadcast_ws(telemetry_payload)

        # Dispatch real-time physical alert to Arduino Nano with latching hold
        if hasattr(self, "arduino_controller") and self.arduino_controller:
            now_ts = time.time()
            if highest_threat_str in ("P0", "P1") or has_active_breach or red_zone_occupied:
                self._hardware_alert_hold_until = now_ts + 8.0
                self._last_hardware_threat = highest_threat_str or "P1"

            if now_ts < getattr(self, "_hardware_alert_hold_until", 0.0):
                self.arduino_controller.trigger_threat_level(getattr(self, "_last_hardware_threat", "P1"))
            elif highest_threat_str in ("P2", "P3"):
                self.arduino_controller.trigger_threat_level(highest_threat_str)
            else:
                self.arduino_controller.trigger_threat_level("OK")

    def _get_plate_reader(self, ocr_model: str):
        """Lazily initialize optional ANPR models once for all camera workers."""
        with self._plate_reader_lock:
            if self._plate_reader is not None:
                return self._plate_reader
            if self._plate_reader_error is not None:
                return None
            try:
                from src.detection.plate_reader import LivePlateReader
                self._plate_reader = LivePlateReader(ocr_model=ocr_model)
            except Exception as exc:
                self._plate_reader_error = f"unavailable: {type(exc).__name__} (install fast-alpr[onnx])"
                logger.warning("License-plate models unavailable: %s", exc)
            return self._plate_reader

    @staticmethod
    def _estimate_vehicle_color(frame: np.ndarray, box: Tuple[float, float, float, float]) -> str:
        """Estimate a coarse vehicle paint color from its live image crop."""
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = (int(round(v)) for v in box)
        x1, x2 = max(0, x1), min(w, x2)
        y1, y2 = max(0, y1), min(h, y2)
        if x2 <= x1 or y2 <= y1:
            return "unknown"
        crop = frame[y1:y2, x1:x2]
        # Ignore glass/road near the edges and sample the center of the detected vehicle.
        crop = crop[int(crop.shape[0] * .2):int(crop.shape[0] * .8), int(crop.shape[1] * .15):int(crop.shape[1] * .85)]
        if crop.size == 0:
            return "unknown"
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        hue = float(np.median(hsv[:, :, 0]))
        saturation = float(np.median(hsv[:, :, 1]))
        value = float(np.median(hsv[:, :, 2]))
        if value < 55:
            return "black"
        if saturation < 30:
            return "white" if value > 190 else "silver/gray"
        if hue < 8 or hue >= 170:
            return "red"
        if hue < 22:
            return "orange/brown"
        if hue < 38:
            return "yellow"
        if hue < 85:
            return "green"
        if hue < 130:
            return "blue"
        return "purple"

    @staticmethod
    def _estimate_soldier_iff(frame: np.ndarray, box: Tuple[float, float, float, float]) -> str:
        """Classify a detected person as FRIENDLY (authorized green uniform) or HOSTILE (khaki/tan or unauthorized)."""
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = (int(round(v)) for v in box)
        x1, x2 = max(0, x1), min(w, x2)
        y1, y2 = max(0, y1), min(h, y2)
        if x2 <= x1 or y2 <= y1:
            return "HOSTILE"
        crop = frame[y1:y2, x1:x2]
        ch = crop.shape[0]
        lower_body = crop[int(ch * 0.45):, :]
        if lower_body.size == 0:
            return "HOSTILE"
        hsv_l = cv2.cvtColor(lower_body, cv2.COLOR_BGR2HSV)
        green_mask = cv2.inRange(hsv_l, np.array([35, 25, 25]), np.array([85, 255, 255]))
        tan_mask = cv2.inRange(hsv_l, np.array([10, 25, 50]), np.array([32, 180, 220]))
        total = max(lower_body.shape[0] * lower_body.shape[1], 1)
        green_ratio = float(np.sum(green_mask > 0)) / total
        tan_ratio = float(np.sum(tan_mask > 0)) / total
        if green_ratio > tan_ratio and green_ratio >= 0.10:
            return "FRIENDLY"
        return "HOSTILE"

    @staticmethod
    def _estimate_apparel_color(frame: np.ndarray, box: Tuple[float, float, float, float]) -> str:
        """Estimate a person's upper clothing / suit color from their torso image crop."""
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = (int(round(v)) for v in box)
        x1, x2 = max(0, x1), min(w, x2)
        y1, y2 = max(0, y1), min(h, y2)
        if x2 <= x1 or y2 <= y1:
            return "dark"
        crop = frame[y1:y2, x1:x2]
        ch, cw = crop.shape[:2]
        torso = crop[int(ch * 0.15):int(ch * 0.55), int(cw * 0.2):int(cw * 0.8)]
        if torso.size == 0:
            return "dark"
        hsv = cv2.cvtColor(torso, cv2.COLOR_BGR2HSV)
        hue = float(np.median(hsv[:, :, 0]))
        saturation = float(np.median(hsv[:, :, 1]))
        value = float(np.median(hsv[:, :, 2]))
        if value < 50:
            return "black"
        if saturation < 35:
            if value > 185:
                return "white"
            elif value > 120:
                return "light gray"
            else:
                return "dark gray"
        if hue < 10 or hue >= 165:
            return "red"
        if hue < 25:
            return "orange/brown"
        if hue < 38:
            return "yellow/khaki"
        if hue < 85:
            return "green"
        if hue < 130:
            return "blue"
        return "dark"

    @staticmethod
    def _find_plate_for_vehicle(
        plate_results: List[Dict[str, Any]],
        vehicle_box: Tuple[float, float, float, float],
    ) -> Optional[Dict[str, Any]]:
        """Match detected license plate bounding box to a vehicle box."""
        if not plate_results:
            return None
        vx1, vy1, vx2, vy2 = vehicle_box
        for p in plate_results:
            pbox = p.get("box", [0, 0, 0, 0])
            pcx = (pbox[0] + pbox[2]) / 2.0
            pcy = (pbox[1] + pbox[3]) / 2.0
            if (vx1 - 20) <= pcx <= (vx2 + 20) and (vy1 - 20) <= pcy <= (vy2 + 20):
                return p
        return None

    def get_camera_telemetry(self, camera_id: str) -> Optional[Dict[str, Any]]:
        """Return the freshest real telemetry payload for a camera."""
        with self._slots_lock:
            slot = self._slots.get(camera_id)
            if slot:
                return slot.latest_frame_telemetry
            return None

    def get_all_telemetry(self) -> Dict[str, Dict[str, Any]]:
        """Return all active camera telemetry snapshots."""
        with self._slots_lock:
            return {
                cid: slot.latest_frame_telemetry
                for cid, slot in self._slots.items()
                if slot.latest_frame_telemetry
            }

    def get_active_gis_tracks(self) -> List[Dict[str, Any]]:
        """Return physical 2D GIS ground tracks mapped from genuine computer vision detections."""
        projector = PerimeterGISProjector.get_instance()
        gis_tracks: List[Dict[str, Any]] = []

        with self._slots_lock:
            for cid, slot in self._slots.items():
                w = slot.latest_frame_telemetry.get("frame_width", 640)
                h = slot.latest_frame_telemetry.get("frame_height", 480)

                for trk in slot.active_tracks:
                    x1, y1, x2, y2 = trk.box
                    # Ground contact point: bottom center of bounding box
                    u_norm = ((x1 + x2) / 2.0) / w
                    v_norm = y2 / h

                    ground_pt = projector.project_detection_to_gis(cid, u_norm, v_norm)
                    if not ground_pt:
                        continue

                    gx, gy = ground_pt
                    fence_prox = projector.calculate_fence_proximity(gx, gy)

                    # Estimate velocity in km/h from profile
                    prof = slot.motion_analytics.get_profile(trk.track_id)
                    spd_px = prof.speed_px_per_sec if prof else 0.0
                    # Approximate px/s to km/h scaling based on ground resolution
                    est_kmh = round(spd_px * 0.08, 1)

                    gis_tracks.append({
                        "track_id": trk.track_id,
                        "camera_id": cid,
                        "object_class": trk.class_name,
                        "threat_level": "P0" if fence_prox < 1.0 else ("P1" if fence_prox < 3.0 else "P3"),
                        "ground_x_meters": round(gx, 1),
                        "ground_y_meters": round(gy, 1),
                        "velocity_kmh": est_kmh,
                        "fence_proximity_meters": round(fence_prox, 1),
                        "timestamp": "Just now",
                    })

        return gis_tracks
