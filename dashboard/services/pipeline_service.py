"""Pipeline Service Layer for Perimeter Situational Awareness.

Integrates VideoStream, YOLODetector, ByteTracker, ZoneManager, EventEngine,
AlertEngine, SnapshotManager, and EventLogger into a cohesive, decoupled service.
"""

from dataclasses import dataclass
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple, Union
import cv2
import numpy as np

from src.alerts.alert_engine import AlertDecision, AlertEngine
from src.alerts.snapshot_manager import SnapshotManager
from src.detection.detector import Detection, YOLODetector
from src.events.event_engine import EventEngine, PerimeterEvent
from src.input.video_stream import VideoStream
from src.logging.event_logger import EventLogger
from src.tracking.tracker import ByteTracker, TrackedObject
from src.utils.config_loader import (
    get_project_root,
    load_events_config,
    load_settings,
    load_zones_config,
)
from src.zones.zone import Zone
from src.zones.zone_manager import ZoneEvaluationResult, ZoneManager


@dataclass
class PipelineFrameResult:
    """Consolidated telemetry and artifacts for a single processed frame."""

    frame_idx: int
    timestamp: float
    raw_frame: np.ndarray
    annotated_frame: np.ndarray
    detections: List[Detection]
    tracked_objects: List[TrackedObject]
    zone_evaluation: ZoneEvaluationResult
    events: List[PerimeterEvent]
    alerts: List[AlertDecision]
    fps: float
    inference_latency_ms: float
    active_track_count: int
    tracking_latency_ms: float = 0.0
    zone_latency_ms: float = 0.0
    event_latency_ms: float = 0.0
    alert_latency_ms: float = 0.0
    logging_latency_ms: float = 0.0
    total_frame_latency_ms: float = 0.0



class PipelineService:
    """Coordinates real-time perimeter surveillance pipeline execution."""

    def __init__(
        self,
        source: Union[str, int, Path],
        source_type: str = "recorded",
        confidence_threshold: Optional[float] = None,
        show_zones: bool = True,
        show_tracking: bool = True,
        show_alerts: bool = True,
        save_snapshots: bool = True,
        logging_enabled: bool = True,
        settings: Optional[Dict[str, Any]] = None,
        events_config: Optional[Dict[str, Any]] = None,
        zones_config: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Initialize PipelineService with source and configuration.

        Args:
            source: Path to video file, webcam device index, or RTSP URL.
            source_type: "recorded", "webcam", or "rtsp".
            confidence_threshold: Optional override for detector confidence.
            show_zones: Whether to render zones onto the annotated frame.
            show_tracking: Whether to render tracking boxes and trails.
            show_alerts: Whether to render visual alert banners.
            save_snapshots: Whether snapshots are captured on alert.
            logging_enabled: Whether to persist events via EventLogger.
            settings: Project settings dictionary.
            events_config: Event rules dictionary.
            zones_config: Zone definitions dictionary.
        """
        self.source = source
        self.source_type = source_type
        self.show_zones = show_zones
        self.show_tracking = show_tracking
        self.show_alerts = show_alerts
        self.save_snapshots = save_snapshots
        self.logging_enabled = logging_enabled

        self.settings = settings or load_settings()
        self.events_config = events_config or load_events_config()
        self.zones_config = zones_config or load_zones_config()

        # Detector configuration
        det_cfg = self.settings.get("detection", {})
        self.confidence_threshold = (
            confidence_threshold
            if confidence_threshold is not None
            else float(det_cfg.get("confidence_threshold", 0.35))
        )

        # Components (initialized in initialize())
        self.stream: Optional[VideoStream] = None
        self.detector: Optional[YOLODetector] = None
        self.tracker: Optional[ByteTracker] = None
        self.zone_manager: Optional[ZoneManager] = None
        self.event_engine: Optional[EventEngine] = None
        self.snapshot_manager: Optional[SnapshotManager] = None
        self.alert_engine: Optional[AlertEngine] = None
        self.logger: Optional[EventLogger] = None

        # Runtime state
        self._is_initialized = False
        self._is_completed = False
        self._frame_count = 0
        self._rolling_fps = 0.0
        self._last_frame_time = 0.0
        self._fps_history: List[float] = []

    @classmethod
    def from_source(
        cls,
        source_type: str,
        source_val: Union[str, int],
        **kwargs,
    ) -> "PipelineService":
        """Factory helper creating PipelineService from typed source specification."""
        return cls(source=source_val, source_type=source_type, **kwargs)

    def initialize(self) -> None:
        """Initialize all pipeline components."""
        # 1. Video Ingestion
        self.stream = VideoStream(source=self.source)

        # 2. YOLO Detector
        self.detector = YOLODetector.from_config(self.settings)
        if self.confidence_threshold is not None:
            self.detector.confidence_threshold = self.confidence_threshold

        # 3. ByteTracker
        fps = int(self.stream.fps) if self.stream.fps > 0 else 30
        self.tracker = ByteTracker.from_config(self.settings, frame_rate=fps)

        # 4. Zone Manager
        raw_zones = self.zones_config.get("zones", [])
        zones = [Zone.from_dict(z) for z in raw_zones]
        self.zone_manager = ZoneManager(zones)

        # 5. Event Engine
        self.event_engine = EventEngine(config=self.events_config)

        # 6. Snapshot Manager
        snap_cfg = self.events_config.get("alerts", {}).get("snapshots", {})
        snap_output = (
            self.settings.get("outputs", {}).get("snapshot_output_dir")
            or snap_cfg.get("output_dir", "outputs/snapshots")
        )
        self.snapshot_manager = SnapshotManager(
            output_dir=snap_output,
            jpeg_quality=int(snap_cfg.get("jpeg_quality", 90)),
            max_files=int(snap_cfg.get("max_files", 500)),
            enabled=self.save_snapshots and bool(snap_cfg.get("enabled", True)),
        )

        # 7. Alert Engine
        self.alert_engine = AlertEngine(
            config=self.events_config,
            snapshot_manager=self.snapshot_manager,
        )

        # 8. Event Logger
        log_cfg = self.settings.get("logging", {})
        self.logger = EventLogger(
            csv_path=log_cfg.get("events_csv", "logs/events.csv"),
            json_path=log_cfg.get("events_json", "logs/events.json"),
            enabled=self.logging_enabled and bool(log_cfg.get("enabled", True)),
            flush_interval=int(log_cfg.get("flush_interval", 10)),
        )


        self._is_initialized = True
        self._is_completed = False
        self._frame_count = 0
        self._rolling_fps = 0.0
        self._last_frame_time = time.perf_counter()
        self._fps_history.clear()

    @property
    def is_initialized(self) -> bool:
        """Check if pipeline components are initialized."""
        return self._is_initialized

    @property
    def is_completed(self) -> bool:
        """Check if pipeline has reached EOF or stopped."""
        return self._is_completed

    def process_frame(self) -> Optional[PipelineFrameResult]:
        """Read and process the next frame through the full perimeter pipeline.

        Returns:
            PipelineFrameResult if a frame was read and processed, or None on EOF/error.
        """
        if not self._is_initialized or self.stream is None:
            raise RuntimeError("PipelineService must be initialized before processing.")

        if self._is_completed:
            return None

        # 1. Ingestion
        ret, frame = self.stream.read()
        if not ret or frame is None:
            self._is_completed = True
            return None

        t_start = time.perf_counter()
        frame_idx = self.stream.current_frame_index - 1
        fps = self.stream.fps if self.stream.fps > 0 else 30.0
        timestamp = frame_idx / fps
        h, w = frame.shape[:2]

        # 2. Detection (with latency measurement)
        det_start = time.perf_counter()
        detections = self.detector.detect(frame)
        det_latency_ms = (time.perf_counter() - det_start) * 1000.0

        # 3. Tracking
        trk_start = time.perf_counter()
        tracked_objects = self.tracker.update(detections, frame_idx=frame_idx)
        trk_latency_ms = (time.perf_counter() - trk_start) * 1000.0

        # 4. Zone Evaluation
        zone_start = time.perf_counter()
        zone_eval = self.zone_manager.evaluate(
            tracks=tracked_objects,
            frame_width=w,
            frame_height=h,
            frame_idx=frame_idx,
        )
        zone_latency_ms = (time.perf_counter() - zone_start) * 1000.0

        # 5. Event State Machine
        ev_start = time.perf_counter()
        events = self.event_engine.update(
            zone_evaluation=zone_eval,
            active_tracks=tracked_objects,
            timestamp=timestamp,
            frame_idx=frame_idx,
        )
        ev_latency_ms = (time.perf_counter() - ev_start) * 1000.0

        # 6. Alert & Snapshot Handling
        alert_start = time.perf_counter()
        alerts = self.alert_engine.process_events(events, frame=frame)
        alert_latency_ms = (time.perf_counter() - alert_start) * 1000.0

        # 7. Persistence Logging
        log_start = time.perf_counter()
        if self.logging_enabled and self.logger is not None:
            for ad in alerts:
                self.logger.log_event(ad.event, alert_decision=ad)
        log_latency_ms = (time.perf_counter() - log_start) * 1000.0

        # 8. Visual Annotations (Composition)
        annotated = frame.copy()
        if self.show_zones:
            annotated = self.zone_manager.annotate(annotated, zone_eval)
        if self.show_tracking:
            annotated = self.tracker.annotate(annotated, tracked_objects)
        if self.show_alerts and alerts:
            annotated = self.alert_engine.render_alerts(annotated, alerts)

        # 9. Rolling FPS Calculation
        t_end = time.perf_counter()
        frame_elapsed = t_end - t_start
        total_frame_latency_ms = frame_elapsed * 1000.0
        instant_fps = (1.0 / frame_elapsed) if frame_elapsed > 0 else 30.0
        self._fps_history.append(instant_fps)
        if len(self._fps_history) > 20:
            self._fps_history.pop(0)
        self._rolling_fps = sum(self._fps_history) / len(self._fps_history)
        self._frame_count += 1

        return PipelineFrameResult(
            frame_idx=frame_idx,
            timestamp=round(timestamp, 3),
            raw_frame=frame,
            annotated_frame=annotated,
            detections=detections,
            tracked_objects=tracked_objects,
            zone_evaluation=zone_eval,
            events=events,
            alerts=alerts,
            fps=round(self._rolling_fps, 1),
            inference_latency_ms=round(det_latency_ms, 2),
            active_track_count=len(tracked_objects),
            tracking_latency_ms=round(trk_latency_ms, 2),
            zone_latency_ms=round(zone_latency_ms, 2),
            event_latency_ms=round(ev_latency_ms, 2),
            alert_latency_ms=round(alert_latency_ms, 2),
            logging_latency_ms=round(log_latency_ms, 2),
            total_frame_latency_ms=round(total_frame_latency_ms, 2),
        )


    def reset(self) -> None:
        """Reset internal pipeline state to beginning."""
        if self.tracker is not None:
            self.tracker.reset()
        if self.event_engine is not None:
            self.event_engine.reset()
        if self.stream is not None:
            self.stream.release()
        self.initialize()

    def close(self) -> None:
        """Gracefully release stream resources and flush logger."""
        if self.stream is not None:
            self.stream.release()
        if self.logger is not None:
            self.logger.close()
        self._is_initialized = False
        self._is_completed = True
