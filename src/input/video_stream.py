"""Video stream ingestion module for local files, webcams, and RTSP/HTTP streams."""

from dataclasses import dataclass
from pathlib import Path
import time
from typing import Generator, Optional, Tuple, Union
import cv2
import numpy as np

from src.utils.config_loader import get_project_root


@dataclass
class VideoMetadata:
    """Metadata container for a video source."""

    source: str
    width: int
    height: int
    fps: float
    frame_count: int
    duration_seconds: float
    is_live: bool


class VideoStream:
    """Robust video stream ingestion layer supporting local files, webcams, and network streams."""

    def __init__(
        self,
        source: Union[str, int, Path, dict],
        skip_frames: int = 0,
        target_fps: Optional[float] = None,
        reconnect_attempts: int = 0,
        reconnect_delay_seconds: float = 1.0,
        async_mode: bool = False,
        buffer_size: int = 2,
    ) -> None:
        """Initialize video stream.

        Args:
            source: Path to video file, camera index (e.g. 0), stream URL, or source config dict.
            skip_frames: Number of frames to skip between yields (0 = every frame).
            target_fps: Optional target FPS to throttle reading speed.
            reconnect_attempts: Maximum retry attempts on live stream disconnection (0 = disabled).
            reconnect_delay_seconds: Delay in seconds between reconnection attempts.
            async_mode: If True, uses non-blocking background grabber with ring buffer.
            buffer_size: Ring buffer capacity when async_mode is active (default 2).

        Raises:
            FileNotFoundError: If a file path is provided but does not exist.
            RuntimeError: If OpenCV fails to open the video stream.
        """
        self.raw_source = source
        self.skip_frames = max(0, skip_frames)
        self.target_fps = target_fps
        self.reconnect_attempts = max(0, reconnect_attempts)
        self.reconnect_delay_seconds = max(0.0, reconnect_delay_seconds)
        self.async_mode = async_mode
        self.buffer_size = buffer_size
        self._worker = None
        self.resolved_source, self.is_live = self._resolve_source(source)

        self._cap = cv2.VideoCapture(self.resolved_source)
        if not self._cap.isOpened():
            self.release()
            raise RuntimeError(f"Failed to open video source: {self.raw_source}")

        if self.async_mode:
            self.start_async(buffer_size=self.buffer_size)

        # Extract and sanitize video properties
        raw_fps = self._cap.get(cv2.CAP_PROP_FPS)
        try:
            val_fps = float(raw_fps)
            self._fps = val_fps if val_fps > 0 else 25.0
        except (TypeError, ValueError):
            self._fps = 25.0

        try:
            self._width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            self._height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        except (TypeError, ValueError):
            self._width = 640
            self._height = 480

        try:
            raw_count = int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT))
            self._frame_count = max(-1, raw_count) if not self.is_live else -1
        except (TypeError, ValueError):
            self._frame_count = -1 if self.is_live else 0

        self._duration = (
            (self._frame_count / self._fps) if (self._frame_count > 0 and self._fps > 0) else 0.0
        )
        self._current_frame_index = 0

    def _resolve_source(self, source: Union[str, int, Path, dict]) -> Tuple[Union[str, int], bool]:
        """Resolve the source to a typed OpenCV parameter and detect if it is a live stream."""
        if isinstance(source, dict):
            src_type = str(source.get("type", source.get("source_type", "file"))).lower()
            if src_type in ("webcam", "camera"):
                return int(source.get("device_index", 0)), True
            elif src_type in ("rtsp", "network", "url", "stream", "http", "mjpeg"):
                url = str(source.get("url", "")).strip()
                if not url:
                    raise ValueError("RTSP/network stream source requires a non-empty 'url'")
                return url, True
            else:
                source = source.get("path", "")

        if isinstance(source, int):
            return source, True

        source_str = str(source).strip()
        if not source_str:
            raise ValueError("Video source string cannot be empty")

        # Check for numeric camera index represented as string
        if source_str.isdigit():
            return int(source_str), True

        # Check for network stream protocol
        lower = source_str.lower()
        if lower.startswith(("rtsp://", "rtmp://", "http://", "https://")):
            return source_str, True

        # Handle local file path
        path = Path(source_str)
        if not path.is_absolute():
            path = get_project_root() / path

        if not path.exists():
            raise FileNotFoundError(f"Video file not found at: {path}")

        return str(path), False


    @property
    def fps(self) -> float:
        """Native frames per second."""
        return self._fps

    @property
    def width(self) -> int:
        """Frame width in pixels."""
        return self._width

    @property
    def height(self) -> int:
        """Frame height in pixels."""
        return self._height

    @property
    def frame_count(self) -> int:
        """Total frame count (-1 if live stream or unknown)."""
        return self._frame_count

    @property
    def duration_seconds(self) -> float:
        """Total video duration in seconds (0.0 for live streams)."""
        return self._duration

    @property
    def is_opened(self) -> bool:
        """True if the video capture stream is currently open."""
        return self._cap is not None and self._cap.isOpened()

    @property
    def current_frame_index(self) -> int:
        """Index of the next frame to read (0-indexed)."""
        return self._current_frame_index

    def get_metadata(self) -> VideoMetadata:
        """Return structured metadata describing the stream."""
        return VideoMetadata(
            source=str(self.raw_source),
            width=self.width,
            height=self.height,
            fps=self.fps,
            frame_count=self.frame_count,
            duration_seconds=self.duration_seconds,
            is_live=self.is_live,
        )

    def _attempt_reconnect(self) -> bool:
        """Attempt bounded reconnection to live video source (e.g. RTSP disconnect)."""
        if not self.is_live or self.reconnect_attempts <= 0:
            return False

        for _ in range(self.reconnect_attempts):
            if self.reconnect_delay_seconds > 0:
                time.sleep(self.reconnect_delay_seconds)
            if self._cap is not None:
                try:
                    self._cap.release()
                except Exception:
                    pass
                self._cap = None
            try:
                self._cap = cv2.VideoCapture(self.resolved_source)
                if self._cap.isOpened():
                    ret, test_frame = self._cap.read()
                    if ret and test_frame is not None and getattr(test_frame, "size", 0) > 0:
                        return True
            except Exception:
                pass
        return False

    def start_async(self, buffer_size: Optional[int] = None) -> "VideoStream":
        """Start non-blocking background frame grabber with ring buffering."""
        from src.input.threaded_capture import ThreadedCaptureWorker
        buf_size = buffer_size if buffer_size is not None else self.buffer_size
        if self._worker is None or not self._worker.is_running():
            self._worker = ThreadedCaptureWorker(
                source=self.resolved_source,
                cap=self._cap,
                buffer_size=buf_size,
                reconnect_attempts=self.reconnect_attempts,
                reconnect_delay_seconds=self.reconnect_delay_seconds,
            )
            self._worker.start()
            self.async_mode = True
        return self

    def stop_async(self) -> None:
        """Stop background capture worker without closing underlying stream."""
        if self._worker is not None:
            self._worker.stop()
            self._worker = None
            self.async_mode = False

    @property
    def telemetry(self):
        """Operational health telemetry container."""
        from src.input.threaded_capture import CaptureTelemetry, StreamStatus
        if self._worker is not None:
            return self._worker.get_telemetry()
        return CaptureTelemetry(
            status=StreamStatus.STREAMING if self.is_opened else StreamStatus.DISCONNECTED,
            ingestion_fps=self.fps,
            read_fps=self.fps,
            frames_decoded=self._current_frame_index,
        )

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        """Read a single frame from the stream.

        When async_mode is active, reads atomically from the ring buffer without blocking.
        Otherwise reads synchronously via OpenCV.

        Returns:
            Tuple of (success_boolean, frame_ndarray_or_None).
        """
        if self._worker is not None:
            ret, frame = self._worker.read(timeout=0.1)
            if ret and frame is not None:
                self._current_frame_index += 1
                return True, frame
            # If worker has stopped and ring buffer is drained
            if not self._worker.is_running() and self._worker._ring_buffer.size == 0:
                return False, None
            return False, None

        if not self.is_opened:
            if self.is_live and self.reconnect_attempts > 0:
                if not self._attempt_reconnect():
                    return False, None
            else:
                return False, None

        ret, frame = self._cap.read()
        if not ret or frame is None or getattr(frame, "size", 0) == 0:
            if self.is_live and self.reconnect_attempts > 0:
                if self._attempt_reconnect():
                    ret, frame = self._cap.read()
                    if not ret or frame is None or getattr(frame, "size", 0) == 0:
                        return False, None
                else:
                    return False, None
            else:
                return False, None

        # Validate 3-channel frame format
        if hasattr(frame, "shape"):
            if len(frame.shape) != 3 or frame.shape[2] != 3:
                return False, None

        self._current_frame_index += 1
        return True, frame

    def __iter__(self) -> Generator[Tuple[int, np.ndarray], None, None]:
        """Iterate over frames with support for frame skipping.

        Yields:
            Tuple of (frame_index, frame_ndarray).
        """
        while self.is_opened:
            frame_idx = self._current_frame_index
            ret, frame = self.read()
            if not ret or frame is None:
                break

            # Handle optional frame skipping
            if self.skip_frames > 0 and (frame_idx % (self.skip_frames + 1) != 0):
                continue

            yield frame_idx, frame

    def reset(self) -> bool:
        """Rewind video stream to frame 0 (only supported for file sources)."""
        if not self.is_live and self.is_opened:
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            self._current_frame_index = 0
            return True
        return False

    def release(self) -> None:
        """Release the video capture hardware/file handle and stop async worker."""
        if self._worker is not None:
            try:
                self._worker.stop()
            except Exception:
                pass
            self._worker = None
            self.async_mode = False

        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def close(self) -> None:
        """Alias for release() ensuring standard resource cleanup."""
        self.release()

    @classmethod
    def from_config(
        cls,
        settings: Optional[dict] = None,
        **kwargs,
    ) -> "VideoStream":
        """Instantiate VideoStream using project configuration.

        Args:
            settings: Project settings dictionary (defaults to loaded settings.yaml).
            **kwargs: Overrides for VideoStream parameters.
        """
        if settings is None:
            from src.utils.config_loader import load_settings
            settings = load_settings()

        input_cfg = settings.get("input", {})
        source_cfg = input_cfg.get("source")
        if source_cfg:
            source = source_cfg
        else:
            source = input_cfg.get("default_source", "recordings/input/sample_perimeter.mp4")

        target_fps = input_cfg.get("fps_limit")

        reconnect_attempts = input_cfg.get("reconnect_attempts", 0)
        reconnect_delay = input_cfg.get("reconnect_delay_seconds", 1.0)
        mob_cfg = settings.get("mobile_camera", {})
        if mob_cfg.get("reconnect", {}).get("enabled", False):
            reconnect_attempts = mob_cfg.get("reconnect", {}).get("max_attempts", reconnect_attempts)
            reconnect_delay = mob_cfg.get("reconnect", {}).get("delay_seconds", reconnect_delay)

        async_cfg = input_cfg.get("async_ingestion", {})
        async_mode = kwargs.pop("async_mode", async_cfg.get("enabled", False))
        buffer_size = kwargs.pop("buffer_size", async_cfg.get("buffer_size", 2))

        # Allow kwargs to override
        final_source = kwargs.pop("source", source)
        final_target_fps = kwargs.pop("target_fps", target_fps)
        final_reconnect_attempts = kwargs.pop("reconnect_attempts", reconnect_attempts)
        final_reconnect_delay = kwargs.pop("reconnect_delay_seconds", reconnect_delay)

        return cls(
            source=final_source,
            target_fps=final_target_fps,
            reconnect_attempts=final_reconnect_attempts,
            reconnect_delay_seconds=final_reconnect_delay,
            async_mode=async_mode,
            buffer_size=buffer_size,
            **kwargs,
        )

    def __enter__(self) -> "VideoStream":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.release()

