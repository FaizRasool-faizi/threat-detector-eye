"""Non-blocking asynchronous video ingestion worker and ring buffer engine.

Provides zero-latency, thread-safe frame acquisition from network RTSP/HTTP streams
and webcams. Decouples OpenCV capture grab loops from inference and display threads.
"""

from collections import deque
from dataclasses import dataclass, field
from enum import Enum
import os
from pathlib import Path
import threading
import time
from typing import Any, Dict, Optional, Tuple, Union
import cv2
import numpy as np

from src.utils.config_loader import get_project_root, load_settings


class StreamStatus(str, Enum):
    """Lifecycle and connection states of an asynchronous video capture stream."""

    DISCONNECTED = "DISCONNECTED"
    CONNECTING = "CONNECTING"
    STREAMING = "STREAMING"
    RECONNECTING = "RECONNECTING"
    STOPPED = "STOPPED"


@dataclass
class CaptureTelemetry:
    """Real-time operational telemetry for an asynchronous video capture worker."""

    status: StreamStatus = StreamStatus.DISCONNECTED
    frames_decoded: int = 0
    frames_dropped: int = 0
    ingestion_fps: float = 0.0
    read_fps: float = 0.0
    reconnect_count: int = 0
    loop_count: int = 0
    last_frame_timestamp: float = 0.0
    latency_ms: float = 0.0
    last_error: Optional[str] = None
    buffer_occupancy: int = 0
    buffer_capacity: int = 2

    def to_dict(self) -> Dict[str, Any]:
        """Serialize telemetry for REST / WebSocket clients."""
        return {
            "status": self.status.value if isinstance(self.status, StreamStatus) else str(self.status),
            "frames_decoded": int(self.frames_decoded),
            "frames_dropped": int(self.frames_dropped),
            "ingestion_fps": round(float(self.ingestion_fps), 2),
            "read_fps": round(float(self.read_fps), 2),
            "reconnect_count": int(self.reconnect_count),
            "loop_count": int(self.loop_count),
            "last_frame_timestamp": float(self.last_frame_timestamp),
            "latency_ms": round(float(self.latency_ms), 2),
            "last_error": self.last_error,
            "buffer_occupancy": int(self.buffer_occupancy),
            "buffer_capacity": int(self.buffer_capacity),
        }


class RingBuffer:
    """Thread-safe ring buffer keeping only the freshest frames to eliminate display lag."""

    def __init__(self, capacity: int = 2) -> None:
        """Initialize ring buffer with fixed capacity (default 2 for double-buffering)."""
        self.capacity = max(1, int(capacity))
        self._buffer: deque = deque(maxlen=self.capacity)
        self._lock = threading.Lock()
        self._not_empty = threading.Condition(self._lock)
        self._not_full = threading.Condition(self._lock)
        self._dropped_count = 0

    def push(
        self,
        frame_idx: int,
        frame: np.ndarray,
        timestamp: float,
        drop_on_overflow: bool = True,
        stop_event: Optional[threading.Event] = None,
    ) -> bool:
        """Push a newly decoded frame into the buffer.

        If drop_on_overflow is True (live streams), discards the older frame to ensure near-zero latency.
        If drop_on_overflow is False (recorded files), waits until buffer has room to prevent frame skipping.
        """
        if frame is None or getattr(frame, "size", 0) == 0:
            return False

        with self._not_empty:
            if drop_on_overflow:
                if len(self._buffer) >= self.capacity:
                    self._dropped_count += 1
                self._buffer.append((frame_idx, frame, timestamp))
                self._not_empty.notify()
                return True
            else:
                while len(self._buffer) >= self.capacity:
                    if stop_event is not None and stop_event.is_set():
                        return False
                    self._not_full.wait(timeout=0.05)
                self._buffer.append((frame_idx, frame, timestamp))
                self._not_empty.notify()
                return True

    def pop(
        self,
        timeout: Optional[float] = None,
        freshest: bool = True,
    ) -> Optional[Tuple[int, np.ndarray, float]]:
        """Pop a frame from the buffer.

        If freshest is True (live streams), returns newest and discards older backlog.
        If freshest is False (recorded files), pops FIFO from the left.
        """
        with self._not_empty:
            if not self._buffer:
                if timeout is None or timeout <= 0:
                    return None
                if not self._not_empty.wait(timeout):
                    return None
                if not self._buffer:
                    return None

            if freshest:
                item = self._buffer.pop()
                if self._buffer:
                    self._dropped_count += len(self._buffer)
                    self._buffer.clear()
            else:
                item = self._buffer.popleft()

            self._not_full.notify()
            return item

    def peek(self) -> Optional[Tuple[int, np.ndarray, float]]:
        """Inspect the newest frame without popping it."""
        with self._lock:
            return self._buffer[-1] if self._buffer else None

    def clear(self) -> None:
        """Clear all buffered frames."""
        with self._lock:
            self._buffer.clear()

    @property
    def dropped_count(self) -> int:
        """Total number of frames dropped due to buffer overflow."""
        with self._lock:
            return self._dropped_count

    @property
    def size(self) -> int:
        """Current number of frames sitting in buffer."""
        with self._lock:
            return len(self._buffer)


class ThreadedCaptureWorker:
    """Dedicated background ingestion worker running low-delay FFMPEG RTSP grab loops."""

    def __init__(
        self,
        source: Union[str, int, Path, dict],
        cap: Optional[cv2.VideoCapture] = None,
        buffer_size: int = 2,
        reconnect_attempts: int = 5,
        reconnect_delay_seconds: float = 1.0,
        max_reconnect_backoff: float = 5.0,
        low_latency_flags: bool = True,
        rtsp_transport: str = "tcp",
    ) -> None:
        """Initialize the asynchronous capture worker.

        Args:
            source: Source URL, device index, or file path.
            cap: Optional pre-opened cv2.VideoCapture instance.
            buffer_size: Ring buffer capacity (default 2 for double buffering).
            reconnect_attempts: Max reconnection attempts per disconnect incident.
            reconnect_delay_seconds: Base delay between reconnection attempts.
            max_reconnect_backoff: Maximum backoff delay in seconds.
            low_latency_flags: Enable FFMPEG nobuffer and low_delay flags for RTSP.
            rtsp_transport: Transport protocol for RTSP ("tcp" or "udp").
        """
        self.raw_source = source
        self.resolved_source, self.is_live = self._resolve_source(source)
        self.buffer_size = buffer_size
        self.reconnect_attempts = reconnect_attempts
        self.reconnect_delay_seconds = reconnect_delay_seconds
        self.max_reconnect_backoff = max_reconnect_backoff
        self.low_latency_flags = low_latency_flags
        self.rtsp_transport = rtsp_transport

        self._ring_buffer = RingBuffer(capacity=buffer_size)
        self._cap = cap
        self._owns_cap = cap is None

        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._state_lock = threading.RLock()

        self._frame_index = 0
        self._read_count = 0
        self._last_read_time = time.perf_counter()

        self.telemetry = CaptureTelemetry(
            status=StreamStatus.CONNECTING if self.is_live else StreamStatus.STREAMING,
            buffer_capacity=buffer_size,
        )

        # Apply low-latency environment flags for FFMPEG RTSP pipelines
        if self.low_latency_flags and isinstance(self.resolved_source, str) and self.resolved_source.lower().startswith("rtsp://"):
            self._apply_ffmpeg_options()

    def _apply_ffmpeg_options(self) -> None:
        """Set low-delay FFMPEG backend capture options for RTSP streams."""
        options = (
            f"rtsp_transport;{self.rtsp_transport}|fflags;nobuffer|flags;low_delay|"
            "max_delay;500000|timeout;2000000|stimeout;2000000"
        )
        os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = options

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

        if source_str.isdigit():
            return int(source_str), True

        lower = source_str.lower()
        if lower.startswith(("rtsp://", "rtmp://", "http://", "https://")):
            return source_str, True

        path = Path(source_str)
        if not path.is_absolute():
            path = get_project_root() / path

        if not path.exists():
            raise FileNotFoundError(f"Video file not found at: {path}")

        return str(path), False

    def start(self) -> "ThreadedCaptureWorker":
        """Start the background frame ingestion worker thread asynchronously without blocking caller."""
        with self._state_lock:
            if self._thread is not None and self._thread.is_alive():
                return self

            self._stop_event.clear()

            self._thread = threading.Thread(
                target=self._capture_loop,
                name=f"CaptureWorker-{self.resolved_source}",
                daemon=True,
            )
            self._thread.start()
            return self

    def _open_capture(self) -> bool:
        """Open or reopen OpenCV VideoCapture with low-latency parameters."""
        try:
            if self._cap is not None:
                try:
                    self._cap.release()
                except Exception:
                    pass
                self._cap = None

            if isinstance(self.resolved_source, str) and self.resolved_source.lower().startswith("rtsp://"):
                self._apply_ffmpeg_options()

            if isinstance(self.resolved_source, int):
                self._cap = cv2.VideoCapture(self.resolved_source, cv2.CAP_DSHOW if hasattr(cv2, "CAP_DSHOW") else cv2.CAP_ANY)
                if self._cap is None or not self._cap.isOpened():
                    self._cap = cv2.VideoCapture(self.resolved_source)
            else:
                self._cap = cv2.VideoCapture(self.resolved_source)
            if self._cap.isOpened():
                self.telemetry.status = StreamStatus.STREAMING
                self.telemetry.last_error = None
                return True
            else:
                self.telemetry.status = StreamStatus.DISCONNECTED
                self.telemetry.last_error = f"Failed to open source: {self.resolved_source}"
                return False
        except Exception as e:
            self.telemetry.status = StreamStatus.DISCONNECTED
            self.telemetry.last_error = str(e)
            return False

    def _capture_loop(self) -> None:
        """Main worker grab loop running continuously on dedicated background thread."""
        fps_window_start = time.perf_counter()
        frames_in_window = 0

        while not self._stop_event.is_set():
            # 1. Ensure stream is opened
            if self._cap is None or not self._cap.isOpened():
                if not self._open_capture():
                    if not self.is_live:
                        break
                    self.telemetry.status = StreamStatus.RECONNECTING
                    reconnected = self._reconnect_watchdog()
                    if not reconnected or self._stop_event.is_set():
                        break
                    continue

            # 2. Grab frame
            grab_start = time.perf_counter()
            try:
                grabbed = self._cap.grab()
            except Exception as e:
                grabbed = False
                self.telemetry.last_error = str(e)

            if not grabbed:
                if not self.is_live:
                    # End of file reached -> Rewind and loop video continuously
                    if self._cap is not None:
                        self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        self.telemetry.loop_count += 1
                        grabbed = self._cap.grab()
                    if not grabbed:
                        time.sleep(0.05)
                        continue
                else:
                    self.telemetry.status = StreamStatus.RECONNECTING
                    reconnected = self._reconnect_watchdog()
                    if not reconnected or self._stop_event.is_set():
                        break
                    continue

            # 3. Retrieve decoded frame
            try:
                ret, frame = self._cap.retrieve()
            except Exception as e:
                ret, frame = False, None
                self.telemetry.last_error = str(e)

            if not ret or frame is None or getattr(frame, "size", 0) == 0:
                continue

            now = time.perf_counter()
            self._frame_index += 1

            # 4. Push to ring buffer (atomically drops stale frame on live, waits on file)
            pushed = self._ring_buffer.push(
                self._frame_index,
                frame,
                now,
                drop_on_overflow=self.is_live,
                stop_event=self._stop_event,
            )
            if not pushed:
                break

            # 5. Telemetry updates
            self.telemetry.status = StreamStatus.STREAMING
            self.telemetry.frames_decoded += 1
            self.telemetry.frames_dropped = self._ring_buffer.dropped_count
            self.telemetry.buffer_occupancy = self._ring_buffer.size
            self.telemetry.last_frame_timestamp = now

            frames_in_window += 1
            elapsed_fps = now - fps_window_start
            if elapsed_fps >= 1.0:
                self.telemetry.ingestion_fps = round(frames_in_window / elapsed_fps, 1)
                frames_in_window = 0
                fps_window_start = now

        # Worker shutting down
        with self._state_lock:
            self.telemetry.status = StreamStatus.STOPPED

    def _reconnect_watchdog(self) -> bool:
        """Asynchronous reconnection loop with exponential backoff.

        Never blocks caller thread or UI.
        """
        backoff = self.reconnect_delay_seconds

        for attempt in range(1, self.reconnect_attempts + 1):
            if self._stop_event.is_set():
                return False

            self.telemetry.reconnect_count += 1
            self.telemetry.status = StreamStatus.RECONNECTING
            self.telemetry.last_error = f"Reconnection attempt {attempt}/{self.reconnect_attempts}..."

            # Wait backoff in small slices so stop_event is promptly detected
            slice_end = time.perf_counter() + backoff
            while time.perf_counter() < slice_end:
                if self._stop_event.is_set():
                    return False
                time.sleep(0.02)

            if self._open_capture():
                # Test read
                try:
                    ret = self._cap.grab()
                    if ret:
                        self.telemetry.status = StreamStatus.STREAMING
                        self.telemetry.last_error = None
                        return True
                except Exception:
                    pass

            # Exponential backoff up to limit
            backoff = min(backoff * 1.5, self.max_reconnect_backoff)

        self.telemetry.status = StreamStatus.DISCONNECTED
        self.telemetry.last_error = "Exceeded maximum reconnection attempts."
        return False

    def read(self, timeout: Optional[float] = 0.1) -> Tuple[bool, Optional[np.ndarray]]:
        """Read the freshest frame atomically from the ring buffer.

        Guarantees non-blocking execution ($< timeout$ ms) and drops any stale backlog.

        Returns:
            Tuple of (success_boolean, frame_ndarray_or_None).
        """
        item = self._ring_buffer.pop(timeout=timeout, freshest=self.is_live)
        if item is None:
            return False, None

        frame_idx, frame, timestamp = item
        now = time.perf_counter()

        # Update telemetry
        self._read_count += 1
        self.telemetry.latency_ms = max(0.0, round((now - timestamp) * 1000.0, 2))
        self.telemetry.buffer_occupancy = self._ring_buffer.size
        self.telemetry.frames_dropped = self._ring_buffer.dropped_count

        read_elapsed = now - self._last_read_time
        if read_elapsed >= 1.0:
            self.telemetry.read_fps = round(self._read_count / read_elapsed, 1)
            self._read_count = 0
            self._last_read_time = now

        return True, frame

    def is_running(self) -> bool:
        """True if the background worker thread is active."""
        return self._thread is not None and self._thread.is_alive()

    def get_telemetry(self) -> CaptureTelemetry:
        """Retrieve current telemetry snapshot."""
        with self._state_lock:
            self.telemetry.buffer_occupancy = self._ring_buffer.size
            self.telemetry.frames_dropped = self._ring_buffer.dropped_count
            return self.telemetry

    def stop(self) -> None:
        """Stop the background capture worker and release handles."""
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
            self._thread = None

        with self._state_lock:
            if self._owns_cap and self._cap is not None:
                try:
                    self._cap.release()
                except Exception:
                    pass
                self._cap = None

            self._ring_buffer.clear()
            self.telemetry.status = StreamStatus.STOPPED

    def __enter__(self) -> "ThreadedCaptureWorker":
        return self.start()

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.stop()
