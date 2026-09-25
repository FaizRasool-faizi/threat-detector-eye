"""Snapshot Manager for saving and validating evidence frames triggered by perimeter events."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import re
import time
from typing import Any, Dict, List, Optional, Tuple, Union
import cv2
import numpy as np

from src.events.event_engine import PerimeterEvent
from src.utils.config_loader import get_project_root, load_events_config


@dataclass
class SnapshotResult:
    """Result of an evidence snapshot capture operation."""

    success: bool
    filepath: Optional[str]
    error_message: Optional[str] = None
    file_size_bytes: int = 0
    dimensions: Optional[Tuple[int, int]] = None  # (width, height)


class SnapshotManager:
    """Manages evidence snapshot generation, filename formatting, validation, and retention."""

    def __init__(
        self,
        output_dir: Union[str, Path] = "outputs/snapshots",
        jpeg_quality: int = 90,
        max_files: int = 500,
        enabled: bool = True,
    ) -> None:
        """Initialize SnapshotManager.

        Args:
            output_dir: Directory where snapshots are written.
            jpeg_quality: Compression quality (1-100).
            max_files: Maximum retained snapshot files (retention limit).
            enabled: Master toggle for snapshot recording.
        """
        path = Path(output_dir)
        if not path.is_absolute():
            path = get_project_root() / path
        self.output_dir = path
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.jpeg_quality = max(10, min(100, jpeg_quality))
        self.max_files = max(1, max_files)
        self.enabled = enabled
        self._seq_counter = 0

    @classmethod
    def from_config(cls, config_path: Union[str, Path] = "configs/events.yaml") -> "SnapshotManager":
        """Instantiate SnapshotManager using events.yaml configuration."""
        cfg = load_events_config(config_path)
        snap_cfg = cfg.get("alerts", {}).get("snapshots", {})
        return cls(
            output_dir=snap_cfg.get("output_dir", "outputs/snapshots"),
            jpeg_quality=int(snap_cfg.get("jpeg_quality", 90)),
            max_files=int(snap_cfg.get("max_files", 500)),
            enabled=bool(snap_cfg.get("enabled", True)),
        )

    def _generate_filename(self, event: PerimeterEvent) -> str:
        """Generate a deterministic, filesystem-safe, collision-proof filename."""
        self._seq_counter += 1
        now_str = datetime.now().strftime("%Y-%m-%d_%H%M%S")

        # Sanitize components
        safe_event_type = re.sub(r"[^A-Za-z0-9_]", "", event.event_type)
        safe_zone_id = re.sub(r"[^A-Za-z0-9_]", "", event.zone_id)
        track_str = f"track_{event.track_id}" if event.track_id is not None else "track_none"

        filename = (
            f"{now_str}_{safe_event_type}_{track_str}_{safe_zone_id}_"
            f"f{event.frame_idx:04d}_seq{self._seq_counter:03d}.jpg"
        )
        return filename

    def enforce_retention(self) -> int:
        """Enforce max_files retention policy by deleting the oldest snapshots.

        Returns:
            Number of files pruned.
        """
        if not self.output_dir.exists():
            return 0

        # Gather eligible snapshot files
        eligible_files = [
            f
            for f in self.output_dir.iterdir()
            if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg")
        ]

        if len(eligible_files) <= self.max_files:
            return 0

        # Sort by creation / modification time ascending, then filename (oldest first)
        eligible_files.sort(key=lambda f: (f.stat().st_mtime, f.name))
        files_to_remove = len(eligible_files) - self.max_files
        pruned_count = 0

        for f in eligible_files[:files_to_remove]:
            try:
                f.unlink()
                pruned_count += 1
            except Exception:
                pass

        return pruned_count

    def save_snapshot(
        self,
        frame: Optional[np.ndarray],
        event: PerimeterEvent,
        highlight_box: bool = False,
    ) -> SnapshotResult:
        """Capture and validate an event evidence snapshot.

        Args:
            frame: Video frame image to save.
            event: The triggering PerimeterEvent instance.
            highlight_box: If True and box details exist, draws a bounding box on the snapshot.

        Returns:
            SnapshotResult with success status, path, size, and dimensions.
        """
        if not self.enabled:
            return SnapshotResult(
                success=False,
                filepath=None,
                error_message="SnapshotManager is disabled by configuration",
            )

        if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
            return SnapshotResult(
                success=False,
                filepath=None,
                error_message="Invalid or empty frame provided for snapshot",
            )

        h, w = frame.shape[:2]
        if h <= 0 or w <= 0:
            return SnapshotResult(
                success=False,
                filepath=None,
                error_message=f"Invalid frame dimensions: {w}x{h}",
            )

        # Enforce retention before creating new files
        self.enforce_retention()

        filename = self._generate_filename(event)
        target_path = self.output_dir / filename

        # Optionally draw event badge / box onto snapshot copy
        snapshot_frame = frame.copy()
        if highlight_box and "box" in event.details:
            box = event.details["box"]
            x1, y1, x2, y2 = [int(round(v)) for v in box]
            cv2.rectangle(snapshot_frame, (x1, y1), (x2, y2), (0, 0, 255), 2)

        # Write JPEG with configured quality
        encode_params = [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality]
        write_success = cv2.imwrite(str(target_path), snapshot_frame, encode_params)

        if not write_success or not target_path.exists():
            return SnapshotResult(
                success=False,
                filepath=None,
                error_message=f"Failed to write snapshot to disk: {target_path}",
            )

        file_size = target_path.stat().st_size
        if file_size == 0:
            target_path.unlink(missing_ok=True)
            return SnapshotResult(
                success=False,
                filepath=None,
                error_message="Written snapshot file has 0 bytes",
            )

        # Validate OpenCV decode
        verify_img = cv2.imread(str(target_path))
        if verify_img is None or verify_img.size == 0:
            target_path.unlink(missing_ok=True)
            return SnapshotResult(
                success=False,
                filepath=None,
                error_message="Written snapshot could not be decoded by OpenCV",
            )

        vh, vw = verify_img.shape[:2]

        # Enforce retention after file is successfully saved to ensure directory <= max_files
        self.enforce_retention()

        return SnapshotResult(
            success=True,
            filepath=str(target_path),
            file_size_bytes=file_size,
            dimensions=(vw, vh),
        )
