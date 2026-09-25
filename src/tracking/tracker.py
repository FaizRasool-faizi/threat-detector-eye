"""Modular ByteTrack object tracking wrapper consuming structured YOLODetector outputs."""

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
import warnings
import cv2
import numpy as np
import supervision as sv

from src.detection.detector import Detection
from src.utils.config_loader import load_settings


@dataclass
class TrackedObject:
    """Non-identifying spatial-temporal continuity representation of an object."""

    track_id: int
    class_id: int
    class_name: str
    confidence: float
    box: Tuple[float, float, float, float]  # (x1, y1, x2, y2)
    bottom_center: Tuple[float, float]  # (x, y) reference point for zone calculations
    previous_bottom_center: Optional[Tuple[float, float]] = None
    trajectory: List[Tuple[float, float]] = field(default_factory=list)
    first_frame_idx: int = 0
    last_frame_idx: int = 0
    hits: int = 1

    @property
    def x1(self) -> float:
        return self.box[0]

    @property
    def y1(self) -> float:
        return self.box[1]

    @property
    def x2(self) -> float:
        return self.box[2]

    @property
    def y2(self) -> float:
        return self.box[3]

    @property
    def width(self) -> float:
        return self.box[2] - self.box[0]

    @property
    def height(self) -> float:
        return self.box[3] - self.box[1]


def _get_distinct_color(track_id: int) -> Tuple[int, int, int]:
    """Generate a consistent, visually distinct BGR color from a track ID."""
    # Use golden ratio hue distribution for maximum contrast
    golden_ratio = 0.618033988749895
    hue = int(((track_id * golden_ratio) % 1.0) * 180)
    hsv_pixel = np.uint8([[[hue, 220, 240]]])
    bgr_pixel = cv2.cvtColor(hsv_pixel, cv2.COLOR_HSV2BGR)[0][0]
    return int(bgr_pixel[0]), int(bgr_pixel[1]), int(bgr_pixel[2])


class ByteTracker:
    """Production ByteTrack wrapper maintaining track history and bottom-center reference points."""

    def __init__(
        self,
        track_activation_threshold: float = 0.25,
        lost_track_buffer: int = 30,
        minimum_matching_threshold: float = 0.8,
        minimum_consecutive_frames: int = 1,
        frame_rate: int = 30,
        trajectory_length: int = 30,
    ) -> None:
        """Initialize ByteTrack with configurable parameters."""
        self.track_activation_threshold = track_activation_threshold
        self.lost_track_buffer = lost_track_buffer
        self.minimum_matching_threshold = minimum_matching_threshold
        self.minimum_consecutive_frames = minimum_consecutive_frames
        self.frame_rate = frame_rate
        self.trajectory_length = trajectory_length

        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=FutureWarning)
            self._tracker = sv.ByteTrack(
                track_activation_threshold=self.track_activation_threshold,
                lost_track_buffer=self.lost_track_buffer,
                minimum_matching_threshold=self.minimum_matching_threshold,
                frame_rate=self.frame_rate,
                minimum_consecutive_frames=self.minimum_consecutive_frames,
            )

        # Store persistent trajectory histories and metadata keyed by track_id
        self._trajectories: Dict[int, deque] = {}
        self._first_seen: Dict[int, int] = {}
        self._hits: Dict[int, int] = {}
        self._last_bottom_center: Dict[int, Tuple[float, float]] = {}

    @classmethod
    def from_config(
        cls, settings: Optional[Dict[str, Any]] = None, frame_rate: int = 30
    ) -> "ByteTracker":
        """Instantiate tracker from application settings."""
        if settings is None:
            settings = load_settings()

        trk_cfg = settings.get("tracking", {})
        return cls(
            track_activation_threshold=float(trk_cfg.get("track_activation_threshold", 0.25)),
            lost_track_buffer=int(trk_cfg.get("lost_track_buffer", 30)),
            minimum_matching_threshold=float(trk_cfg.get("minimum_matching_threshold", 0.8)),
            minimum_consecutive_frames=int(trk_cfg.get("minimum_consecutive_frames", 1)),
            frame_rate=frame_rate,
            trajectory_length=int(trk_cfg.get("trajectory_length", 30)),
        )

    def reset(self) -> None:
        """Reset internal tracker state and trajectory buffers."""
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=FutureWarning)
            self._tracker.reset()
        self._trajectories.clear()
        self._first_seen.clear()
        self._hits.clear()
        self._last_bottom_center.clear()

    def update(
        self, detections: List[Detection], frame_idx: int = 0
    ) -> List[TrackedObject]:
        """Update tracker with detections and return active TrackedObject instances.

        Args:
            detections: List of Detection objects from YOLODetector.
            frame_idx: Current frame sequence index.

        Returns:
            List of active TrackedObject instances with persistent Track IDs.
        """
        if not detections:
            empty_dets = sv.Detections.empty()
            self._tracker.update_with_detections(empty_dets)
            return []

        # Convert structured Detections into Supervision format
        xyxy = np.array([d.box for d in detections], dtype=float)
        confs = np.array([d.confidence for d in detections], dtype=float)
        cls_ids = np.array([d.class_id for d in detections], dtype=int)
        class_names = [d.class_name for d in detections]

        sv_detections = sv.Detections(
            xyxy=xyxy,
            confidence=confs,
            class_id=cls_ids,
            data={"class_name": class_names},
        )

        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=FutureWarning)
            tracked_sv = self._tracker.update_with_detections(sv_detections)

        active_tracks: List[TrackedObject] = []
        if tracked_sv.tracker_id is None or len(tracked_sv.tracker_id) == 0:
            return active_tracks

        t_xyxy = tracked_sv.xyxy
        t_confs = tracked_sv.confidence if tracked_sv.confidence is not None else confs
        t_cls = tracked_sv.class_id if tracked_sv.class_id is not None else cls_ids
        t_names = (
            tracked_sv.data.get("class_name", class_names)
            if tracked_sv.data
            else class_names
        )

        for i, raw_tid in enumerate(tracked_sv.tracker_id):
            if raw_tid is None:
                continue
            tid = int(raw_tid)
            x1, y1, x2, y2 = [float(v) for v in t_xyxy[i]]
            conf = float(t_confs[i]) if i < len(t_confs) else 1.0
            cid = int(t_cls[i]) if i < len(t_cls) else 0
            cname = str(t_names[i]) if i < len(t_names) else "object"
            bottom_center = ((x1 + x2) / 2.0, y2)

            # Manage trajectory history
            if tid not in self._trajectories:
                self._trajectories[tid] = deque(maxlen=self.trajectory_length)
                self._first_seen[tid] = frame_idx
                self._hits[tid] = 1
                prev_bc = None
            else:
                prev_bc = self._last_bottom_center.get(tid)
                self._hits[tid] += 1

            self._trajectories[tid].append(bottom_center)
            self._last_bottom_center[tid] = bottom_center

            tracked_obj = TrackedObject(
                track_id=tid,
                class_id=cid,
                class_name=cname,
                confidence=conf,
                box=(x1, y1, x2, y2),
                bottom_center=bottom_center,
                previous_bottom_center=prev_bc,
                trajectory=list(self._trajectories[tid]),
                first_frame_idx=self._first_seen[tid],
                last_frame_idx=frame_idx,
                hits=self._hits[tid],
            )
            active_tracks.append(tracked_obj)

        return active_tracks

    def annotate(
        self,
        frame: np.ndarray,
        tracks: List[TrackedObject],
        draw_trail: bool = True,
        draw_reference_point: bool = True,
    ) -> np.ndarray:
        """Annotate frame with bounding box, Track ID label, trail, and reference point."""
        annotated = frame.copy()

        for track in tracks:
            color = _get_distinct_color(track.track_id)
            x1, y1, x2, y2 = [int(round(v)) for v in track.box]

            # 1. Bounding box
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

            # 2. Label: ID and Class
            label = f"ID:{track.track_id} {track.class_name} {track.confidence:.2f}"
            (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(
                annotated,
                (x1, max(0, y1 - th - baseline - 4)),
                (x1 + tw + 4, max(th + baseline + 4, y1)),
                color,
                -1,
            )
            cv2.putText(
                annotated,
                label,
                (x1 + 2, max(th, y1 - 4)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 0, 0),
                1,
                cv2.LINE_AA,
            )

            # 3. Trajectory trail
            if draw_trail and len(track.trajectory) > 1:
                pts = np.array(
                    [[int(round(pt[0])), int(round(pt[1]))] for pt in track.trajectory],
                    dtype=np.int32,
                ).reshape((-1, 1, 2))
                cv2.polylines(annotated, [pts], isClosed=False, color=color, thickness=2)

            # 4. Bottom-center reference point
            if draw_reference_point:
                bx, by = int(round(track.bottom_center[0])), int(round(track.bottom_center[1]))
                cv2.circle(annotated, (bx, by), 4, (0, 0, 255), -1)  # Solid red dot

        return annotated
