"""Video stream ingestion module for local files, webcams, and RTSP/HTTP streams."""

from dataclasses import dataclass
from pathlib import Path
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
        source: Union[str, int, Path],
        skip_frames: int = 0,
        target_fps: Optional[float] = None,
    ) -> None:
        """Initialize video stream.

        Args:
            source: Path to video file, camera index (e.g. 0), or stream URL.
            skip_frames: Number of frames to skip between yields (0 = every frame).
            target_fps: Optional target FPS to throttle reading speed.

        Raises:
            FileNotFoundError: If a file path is provided but does not exist.
            RuntimeError: If OpenCV fails to open the video stream.
        """
        self.raw_source = source
        self.skip_frames = max(0, skip_frames)
        self.target_fps = target_fps
        self.resolved_source, self.is_live = self._resolve_source(source)

        self._cap = cv2.VideoCapture(self.resolved_source)
        if not self._cap.isOpened():
            self.release()
            raise RuntimeError(f"Failed to open video source: {self.raw_source}")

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
            src_type = str(source.get("type", "file")).lower()
            if src_type in ("webcam", "camera"):
                return int(source.get("device_index", 0)), True
            elif src_type in ("rtsp", "network", "url", "stream"):
                return str(source.get("url", "")).strip(), True
            else:
                source = source.get("path", "")

        if isinstance(source, int):
            return source, True

        source_str = str(source).strip()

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

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        """Read a single frame from the stream.

        Returns:
            Tuple of (success_boolean, frame_ndarray_or_None).
        """
        if not self.is_opened:
            return False, None

        ret, frame = self._cap.read()
        if not ret or frame is None:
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
        """Release the video capture hardware/file handle."""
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

        # Allow kwargs to override
        final_source = kwargs.pop("source", source)
        final_target_fps = kwargs.pop("target_fps", target_fps)

        return cls(source=final_source, target_fps=final_target_fps, **kwargs)

    def __enter__(self) -> "VideoStream":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.release()

