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
    thumbnail_path: Optional[str] = None
    thumbnail_size_bytes: int = 0
    crop_dimensions: Optional[Tuple[int, int]] = None  # (crop_width, crop_height)


class SnapshotManager:
    """Manages evidence snapshot generation, filename formatting, validation, and retention."""

    def __init__(
        self,
        output_dir: Union[str, Path] = "outputs/snapshots",
        crop_output_dir: Optional[Union[str, Path]] = None,
        jpeg_quality: int = 90,
        max_files: int = 500,
        crop_padding_pct: float = 0.20,
        enable_crops: bool = True,
        enabled: bool = True,
    ) -> None:
        """Initialize SnapshotManager.

        Args:
            output_dir: Directory where full-frame snapshots are written.
            crop_output_dir: Directory where cropped intruder portraits are written.
            jpeg_quality: Compression quality (1-100).
            max_files: Maximum retained snapshot files (retention limit).
            crop_padding_pct: Margin percentage applied around intruder bounding boxes (default 20%).
            enable_crops: If True, generates cropped portraits when bounding boxes are available.
            enabled: Master toggle for snapshot recording.
        """
        path = Path(output_dir)
        if not path.is_absolute():
            path = get_project_root() / path
        self.output_dir = path
        self.output_dir.mkdir(parents=True, exist_ok=True)

        if crop_output_dir is not None:
            cpath = Path(crop_output_dir)
            if not cpath.is_absolute():
                cpath = get_project_root() / cpath
            self.crop_output_dir = cpath
        else:
            self.crop_output_dir = self.output_dir / "crops"
        self.crop_output_dir.mkdir(parents=True, exist_ok=True)

        self.jpeg_quality = max(10, min(100, jpeg_quality))
        self.max_files = max(1, max_files)
        self.crop_padding_pct = max(0.0, float(crop_padding_pct))
        self.enable_crops = enable_crops
        self.enabled = enabled
        self._seq_counter = 0

    @classmethod
    def from_config(cls, config_path: Union[str, Path] = "configs/events.yaml") -> "SnapshotManager":
        """Instantiate SnapshotManager using events.yaml configuration."""
        cfg = load_events_config(config_path)
        snap_cfg = cfg.get("alerts", {}).get("snapshots", {})
        return cls(
            output_dir=snap_cfg.get("output_dir", "outputs/snapshots"),
            crop_output_dir=snap_cfg.get("crop_dir", None),
            jpeg_quality=int(snap_cfg.get("jpeg_quality", 90)),
            max_files=int(snap_cfg.get("max_files", 500)),
            crop_padding_pct=float(snap_cfg.get("crop_padding_pct", 0.20)),
            enable_crops=bool(snap_cfg.get("enable_crops", True)),
            enabled=bool(snap_cfg.get("enabled", True)),
        )

    def _generate_filename(self, event: PerimeterEvent) -> str:
        """Generate a deterministic, filesystem-safe, collision-proof filename."""
        self._seq_counter += 1
        now_str = datetime.now().strftime("%Y-%m-%d_%H%M%S")

        # Sanitize components
        safe_event_type = re.sub(r"[^A-Za-z0-9_]", "", event.event_type)
        safe_zone_id = re.sub(
            r"[^A-Za-z0-9_]", "", str(event.zone_id or "zone_unknown")
        )
        track_str = f"track_{event.track_id}" if event.track_id is not None else "track_none"

        filename = (
            f"{now_str}_{safe_event_type}_{track_str}_{safe_zone_id}_"
            f"f{event.frame_idx:04d}_seq{self._seq_counter:03d}.jpg"
        )
        return filename

    def enforce_retention(self) -> int:
        """Enforce max_files retention policy by deleting the oldest snapshots and crops.

        Returns:
            Total number of files pruned across full snapshots and crops.
        """
        pruned_count = 0
        for directory in (self.output_dir, self.crop_output_dir):
            if not directory.exists():
                continue

            eligible_files = [
                f
                for f in directory.iterdir()
                if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png")
            ]

            if len(eligible_files) <= self.max_files:
                continue

            # Sort by creation / modification time ascending, then filename (oldest first)
            def _safe_mtime(f):
                try:
                    return f.stat().st_mtime
                except OSError:
                    return 0.0

            eligible_files.sort(key=lambda f: (_safe_mtime(f), f.name))
            files_to_remove = len(eligible_files) - self.max_files

            for f in eligible_files[:files_to_remove]:
                try:
                    f.unlink(missing_ok=True)
                    pruned_count += 1
                except Exception:
                    pass

        return pruned_count

    def extract_crop(
        self,
        frame: np.ndarray,
        box: Union[List[float], Tuple[float, ...]],
        padding_pct: Optional[float] = None,
    ) -> Optional[np.ndarray]:
        """Extract a bounding box crop with margin padding from a frame.

        Args:
            frame: Video frame image.
            box: Bounding box [x1, y1, x2, y2].
            padding_pct: Margin percentage applied around the box. Default is self.crop_padding_pct.

        Returns:
            Cropped image numpy array or None if invalid.
        """
        if frame is None or frame.size == 0 or len(box) < 4:
            return None

        h, w = frame.shape[:2]
        x1, y1, x2, y2 = [float(v) for v in box[:4]]

        bw = max(1.0, x2 - x1)
        bh = max(1.0, y2 - y1)
        pad = self.crop_padding_pct if padding_pct is None else float(padding_pct)

        pad_x = bw * pad
        pad_y = bh * pad

        cx1 = max(0, int(round(x1 - pad_x)))
        cy1 = max(0, int(round(y1 - pad_y)))
        cx2 = min(w, int(round(x2 + pad_x)))
        cy2 = min(h, int(round(y2 + pad_y)))

        if cx2 <= cx1 or cy2 <= cy1:
            return None

        return frame[cy1:cy2, cx1:cx2].copy()

    def save_snapshot(
        self,
        frame: Optional[np.ndarray],
        event: PerimeterEvent,
        highlight_box: bool = False,
        bbox: Optional[Union[List[float], Tuple[float, ...]]] = None,
    ) -> SnapshotResult:
        """Capture and validate an event evidence snapshot and intruder portrait crop.

        Args:
            frame: Video frame image to save.
            event: The triggering PerimeterEvent instance.
            highlight_box: If True and box details exist, draws a bounding box on the snapshot.
            bbox: Optional explicit bounding box [x1, y1, x2, y2] for thumbnail crop extraction.

        Returns:
            SnapshotResult with success status, path, size, dimensions, and thumbnail path.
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
        target_box = bbox or event.details.get("box") or event.details.get("bbox")
        if highlight_box and target_box is not None:
            x1, y1, x2, y2 = [int(round(v)) for v in target_box[:4]]
            cv2.rectangle(snapshot_frame, (x1, y1), (x2, y2), (0, 0, 255), 2)

        # Write full-frame JPEG with configured quality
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

        # Extract cropped intruder portrait if enabled and bounding box available
        thumbnail_path: Optional[str] = None
        thumbnail_size = 0
        crop_dims: Optional[Tuple[int, int]] = None

        if self.enable_crops and target_box is not None:
            cropped = self.extract_crop(frame, target_box, padding_pct=self.crop_padding_pct)
            if cropped is not None and cropped.size > 0:
                crop_filename = f"{Path(filename).stem}_crop.jpg"
                crop_target = self.crop_output_dir / crop_filename
                crop_success = cv2.imwrite(str(crop_target), cropped, encode_params)
                if crop_success and crop_target.exists() and crop_target.stat().st_size > 0:
                    thumbnail_path = str(crop_target)
                    thumbnail_size = crop_target.stat().st_size
                    crop_dims = (cropped.shape[1], cropped.shape[0])
                    event.details["thumbnail_path"] = thumbnail_path

        # Enforce retention after file is successfully saved
        self.enforce_retention()

        return SnapshotResult(
            success=True,
            filepath=str(target_path),
            file_size_bytes=file_size,
            dimensions=(vw, vh),
            thumbnail_path=thumbnail_path,
            thumbnail_size_bytes=thumbnail_size,
            crop_dimensions=crop_dims,
        )

    def save_dual_snapshot(
        self,
        frame: Optional[np.ndarray],
        event: PerimeterEvent,
        highlight_box: bool = False,
        bbox: Optional[Union[List[float], Tuple[float, ...]]] = None,
    ) -> SnapshotResult:
        """Explicitly capture both full-resolution frame and cropped intruder portrait."""
        return self.save_snapshot(frame, event, highlight_box=highlight_box, bbox=bbox)
