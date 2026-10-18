"""Forensic Video Evidence Recorder and Rolling Video Ring Buffer.

Provides asynchronous, non-blocking pre/post-breach video clip extraction,
high-framerate circular memory buffering, and forensic retention management.
"""

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple, Union
import cv2
import numpy as np

from src.events.event_engine import PerimeterEvent
from src.utils.config_loader import get_project_root, load_events_config


def _utc_now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class BufferedFrame:
    """Decoded video frame held within the circular in-memory buffer."""

    frame: np.ndarray
    timestamp: float
    frame_idx: int


@dataclass
class EvidenceBundle:
    """Complete forensic evidence artifact package for a security incident."""

    incident_id: str
    event_type: str
    timestamp: float
    snapshot_path: Optional[str] = None
    thumbnail_path: Optional[str] = None
    video_clip_path: Optional[str] = None
    status: str = "COMPLETED"  # "PENDING", "COMPLETED", "FAILED"
    duration_seconds: float = 0.0
    frame_count: int = 0
    file_size_bytes: int = 0
    details: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=_utc_now_iso)

    def to_dict(self) -> Dict[str, Any]:
        """Convert bundle to dictionary representation."""
        return asdict(self)


class RollingVideoBuffer:
    """Thread-safe circular ring buffer for storing recent decoded video frames in RAM.

    Maintains a rolling window of recent frames so that whenever an intrusion occurs,
    pre-breach footage is instantly available without needing continuous disk writes.
    """

    def __init__(
        self,
        max_frames: int = 150,
        max_duration_seconds: float = 6.0,
    ) -> None:
        """Initialize RollingVideoBuffer.

        Args:
            max_frames: Maximum number of frames retained in memory.
            max_duration_seconds: Maximum time span (seconds) between oldest and newest frame.
        """
        self.max_frames = max(1, int(max_frames))
        self.max_duration_seconds = max(1.0, float(max_duration_seconds))
        self._buffer: List[BufferedFrame] = []
        self._lock = threading.Lock()

    def append(self, frame: np.ndarray, timestamp: float, frame_idx: int) -> None:
        """Add a newly decoded frame to the circular buffer.

        Args:
            frame: Video frame image (numpy array).
            timestamp: Monotonic or wall-clock timestamp of the frame in seconds.
            frame_idx: Sequential frame index.
        """
        if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
            return

        with self._lock:
            self._buffer.append(BufferedFrame(frame=frame, timestamp=timestamp, frame_idx=frame_idx))

            # Enforce max frame count
            if len(self._buffer) > self.max_frames:
                excess = len(self._buffer) - self.max_frames
                del self._buffer[:excess]

            # Enforce max duration span
            if len(self._buffer) > 1:
                latest_ts = self._buffer[-1].timestamp
                cutoff_ts = latest_ts - self.max_duration_seconds
                # Prune frames older than cutoff
                idx = 0
                while idx < len(self._buffer) and self._buffer[idx].timestamp < cutoff_ts:
                    idx += 1
                if idx > 0 and len(self._buffer) - idx >= 5:
                    del self._buffer[:idx]

    def get_frames(self, count: Optional[int] = None) -> List[BufferedFrame]:
        """Retrieve recent buffered frames.

        Args:
            count: Number of latest frames to return. If None, returns all buffered frames.

        Returns:
            List of BufferedFrame instances (oldest to newest).
        """
        with self._lock:
            if not self._buffer:
                return []
            if count is None or count >= len(self._buffer):
                return list(self._buffer)
            return list(self._buffer[-count:])

    def get_slice(
        self,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
    ) -> List[BufferedFrame]:
        """Retrieve a temporal slice of buffered frames.

        Args:
            start_time: Minimum frame timestamp (inclusive).
            end_time: Maximum frame timestamp (inclusive).

        Returns:
            Filtered list of BufferedFrame objects.
        """
        with self._lock:
            if not self._buffer:
                return []
            result: List[BufferedFrame] = []
            for bf in self._buffer:
                if start_time is not None and bf.timestamp < start_time:
                    continue
                if end_time is not None and bf.timestamp > end_time:
                    continue
                result.append(bf)
            return result

    def get_latest_frame(self) -> Optional[BufferedFrame]:
        """Return the most recent frame in the buffer."""
        with self._lock:
            if not self._buffer:
                return None
            return self._buffer[-1]

    def clear(self) -> None:
        """Clear all buffered frames."""
        with self._lock:
            self._buffer.clear()

    def __len__(self) -> int:
        """Return count of currently buffered frames."""
        with self._lock:
            return len(self._buffer)


class VideoEvidenceRecorder:
    """Asynchronous background forensic video clip recorder with pre/post-breach buffering."""

    def __init__(
        self,
        output_dir: Union[str, Path] = "outputs/evidence_clips",
        pre_buffer_seconds: float = 2.0,
        post_buffer_seconds: float = 3.0,
        target_fps: float = 25.0,
        max_clips: int = 100,
        enabled: bool = True,
        burn_watermark: bool = True,
        max_workers: int = 2,
    ) -> None:
        """Initialize VideoEvidenceRecorder.

        Args:
            output_dir: Directory where MP4 clips are written.
            pre_buffer_seconds: Seconds of footage before the breach event.
            post_buffer_seconds: Seconds of footage following the breach event.
            target_fps: Frame rate for the recorded video clip.
            max_clips: Maximum number of clips retained on disk.
            enabled: Master toggle for clip recording.
            burn_watermark: If True, prints a forensic header watermark on each frame.
            max_workers: Number of background worker threads for encoding.
        """
        path = Path(output_dir)
        if not path.is_absolute():
            path = get_project_root() / path
        self.output_dir = path
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.pre_buffer_seconds = max(0.5, float(pre_buffer_seconds))
        self.post_buffer_seconds = max(0.5, float(post_buffer_seconds))
        self.target_fps = max(1.0, float(target_fps))
        self.max_clips = max(1, int(max_clips))
        self.enabled = enabled
        self.burn_watermark = burn_watermark

        self._seq_counter = 0
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=max(1, max_workers), thread_name_prefix="EvidenceRecorder")

    @classmethod
    def from_config(cls, config_path: Union[str, Path] = "configs/events.yaml") -> "VideoEvidenceRecorder":
        """Instantiate VideoEvidenceRecorder from events.yaml configuration."""
        cfg = load_events_config(config_path)
        vault_cfg = cfg.get("alerts", {}).get("evidence_vault", {})
        return cls(
            output_dir=vault_cfg.get("video_clips_dir", "outputs/evidence_clips"),
            pre_buffer_seconds=float(vault_cfg.get("pre_buffer_seconds", 2.0)),
            post_buffer_seconds=float(vault_cfg.get("post_buffer_seconds", 3.0)),
            target_fps=float(vault_cfg.get("target_fps", 25.0)),
            max_clips=int(vault_cfg.get("max_clips", 100)),
            enabled=bool(vault_cfg.get("enabled", True)),
            burn_watermark=bool(vault_cfg.get("burn_watermark", True)),
        )

    def _generate_clip_filename(self, event: PerimeterEvent) -> str:
        """Generate a standardized, collision-free filename for the evidence clip."""
        with self._lock:
            self._seq_counter += 1
            seq = self._seq_counter

        now_str = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        safe_event = re.sub(r"[^A-Za-z0-9_]", "", event.event_type)
        safe_zone = re.sub(r"[^A-Za-z0-9_]", "", event.zone_id or "perimeter")
        track_str = f"trk{event.track_id:02d}" if event.track_id is not None else "trk_none"

        return f"{now_str}_{safe_event}_{track_str}_{safe_zone}_seq{seq:03d}.mp4"

    def _burn_watermark_banner(
        self,
        frame: np.ndarray,
        event: PerimeterEvent,
        frame_number: int,
        total_frames: int,
    ) -> np.ndarray:
        """Overlay an unobtrusive forensic metadata bar onto the frame."""
        annotated = frame.copy()
        h, w = annotated.shape[:2]

        # Draw dark translucent banner at top
        banner_h = 24
        overlay = annotated.copy()
        cv2.rectangle(overlay, (0, 0), (w, banner_h), (20, 20, 20), -1)
        cv2.addWeighted(overlay, 0.70, annotated, 0.30, 0, annotated)

        # Text banner content
        t_level = event.details.get("threat_level", event.severity)
        t_score = event.details.get("threat_score")
        score_str = f" ({t_score:.0f})" if t_score is not None else ""
        text = (
            f"PERIMETER SEC VAULT | {event.event_type} | "
            f"ZONE: {event.zone_id or 'N/A'} | "
            f"PRIORITY: {t_level}{score_str} | "
            f"F:{frame_number + 1}/{total_frames}"
        )
        cv2.putText(
            annotated,
            text,
            (10, 16),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.42,
            (240, 240, 240),
            1,
            cv2.LINE_AA,
        )
        return annotated

    def _write_frames_to_disk(
        self,
        target_path: Path,
        raw_frames: List[np.ndarray],
        fps: float,
        event: Optional[PerimeterEvent] = None,
    ) -> bool:
        """Encode raw frames into an MP4 video file using OpenCV VideoWriter."""
        if not raw_frames:
            return False

        first_frame = raw_frames[0]
        if first_frame is None or first_frame.size == 0:
            return False

        h, w = first_frame.shape[:2]
        if h <= 0 or w <= 0:
            return False

        target_path.parent.mkdir(parents=True, exist_ok=True)

        # Codec negotiation: Try mp4v, then avc1, then XVID
        codecs_to_try = ["mp4v", "avc1", "XVID"]
        writer: Optional[cv2.VideoWriter] = None

        for codec_str in codecs_to_try:
            fourcc = cv2.VideoWriter_fourcc(*codec_str)
            try:
                candidate = cv2.VideoWriter(str(target_path), fourcc, fps, (w, h))
                if candidate.isOpened():
                    writer = candidate
                    break
            except Exception:
                continue

        if writer is None or not writer.isOpened():
            return False

        total_frames = len(raw_frames)
        try:
            for idx, frm in enumerate(raw_frames):
                if frm is None or frm.size == 0:
                    continue
                # Ensure frame matches dimensions
                if frm.shape[:2] != (h, w):
                    frm = cv2.resize(frm, (w, h))

                if self.burn_watermark and event is not None:
                    out_frame = self._burn_watermark_banner(frm, event, idx, total_frames)
                else:
                    out_frame = frm

                writer.write(out_frame)
        finally:
            writer.release()

        # Validate written file
        if not target_path.exists() or target_path.stat().st_size == 0:
            target_path.unlink(missing_ok=True)
            return False

        # Validate with VideoCapture
        cap = cv2.VideoCapture(str(target_path))
        is_valid = cap.isOpened()
        cap.release()

        if not is_valid:
            target_path.unlink(missing_ok=True)
            return False

        return True

    def enforce_retention(self) -> int:
        """Prune oldest video clips when count exceeds max_clips limit."""
        if not self.output_dir.exists():
            return 0

        clips = [
            f
            for f in self.output_dir.iterdir()
            if f.is_file() and f.suffix.lower() in (".mp4", ".avi", ".mkv")
        ]

        if len(clips) <= self.max_clips:
            return 0

        # Sort ascending by modification time (oldest first)
        clips.sort(key=lambda f: (f.stat().st_mtime, f.name))
        to_delete = len(clips) - self.max_clips
        pruned = 0

        for f in clips[:to_delete]:
            try:
                f.unlink(missing_ok=True)
                pruned += 1
            except Exception:
                pass

        return pruned

    def record_clip_sync(
        self,
        event: PerimeterEvent,
        frames: List[Union[BufferedFrame, np.ndarray]],
        fps: Optional[float] = None,
    ) -> Optional[str]:
        """Synchronously encode and save an MP4 video clip to disk.

        Args:
            event: Triggering PerimeterEvent.
            frames: Sequence of frames (either BufferedFrame or np.ndarray).
            fps: Playback frame rate. If None, uses target_fps.

        Returns:
            Path string to saved MP4 clip, or None on failure.
        """
        if not self.enabled or not frames:
            return None

        # Enforce retention before creating new clip
        self.enforce_retention()

        filename = self._generate_clip_filename(event)
        target_path = self.output_dir / filename
        clip_fps = fps or self.target_fps

        # Unpack raw numpy frames
        raw_frames: List[np.ndarray] = []
        for f in frames:
            if isinstance(f, BufferedFrame):
                raw_frames.append(f.frame)
            elif isinstance(f, np.ndarray):
                raw_frames.append(f)

        success = self._write_frames_to_disk(target_path, raw_frames, clip_fps, event=event)
        if not success:
            return None

        # Re-enforce retention
        self.enforce_retention()
        return str(target_path)

    def record_clip_async(
        self,
        event: PerimeterEvent,
        frames: List[Union[BufferedFrame, np.ndarray]],
        fps: Optional[float] = None,
        callback: Optional[Callable[[Optional[str]], None]] = None,
    ) -> Future:
        """Asynchronously encode and save an MP4 clip on a background thread.

        Args:
            event: Triggering PerimeterEvent.
            frames: Sequence of frames to encode.
            fps: Frame rate for the clip.
            callback: Optional callback invoked with the output file path upon completion.

        Returns:
            concurrent.futures.Future resolving to the output file path string (or None).
        """
        def _task() -> Optional[str]:
            clip_path = self.record_clip_sync(event, frames, fps=fps)
            if callback is not None:
                try:
                    callback(clip_path)
                except Exception:
                    pass
            return clip_path

        return self._executor.submit(_task)

    def record_from_buffer(
        self,
        event: PerimeterEvent,
        buffer: RollingVideoBuffer,
        total_duration: float = 5.0,
        fps: Optional[float] = None,
        async_mode: bool = True,
    ) -> Optional[str]:
        """Extract recent frames from the circular buffer and record an evidence clip.

        Args:
            event: The triggering PerimeterEvent.
            buffer: Active RollingVideoBuffer.
            total_duration: Target duration in seconds of the evidence clip.
            fps: Frame rate for the clip.
            async_mode: If True, encodes on background thread and immediately returns destination path.

        Returns:
            Destination path string to the clip.
        """
        if not self.enabled or buffer is None or len(buffer) == 0:
            return None

        clip_fps = fps or self.target_fps
        target_frames = max(5, int(round(clip_fps * total_duration)))
        extracted_frames = buffer.get_frames(count=target_frames)

        if not extracted_frames:
            return None

        filename = self._generate_clip_filename(event)
        target_path = self.output_dir / filename

        raw_frames = [bf.frame for bf in extracted_frames]

        if async_mode:
            # Dispatch encoding worker
            self._executor.submit(
                self._write_frames_to_disk,
                target_path,
                raw_frames,
                clip_fps,
                event,
            )
            # Immediately return expected path
            return str(target_path)
        else:
            self.enforce_retention()
            success = self._write_frames_to_disk(target_path, raw_frames, clip_fps, event=event)
            self.enforce_retention()
            return str(target_path) if success else None

    def shutdown(self, wait: bool = True) -> None:
        """Gracefully shut down the background encoding thread pool."""
        self._executor.shutdown(wait=wait)
