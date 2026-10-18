"""Sensor Health, Camera Tamper and Lens Occlusion Diagnostics.

Detects physical tampering on perimeter surveillance cameras:
- Lens Occlusion / Spray-paint / Blackout
- Severe Defocus / Blur
- Scene Shift / Physical Misalignment
- Video Frame Freeze
- Stream Dropouts
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import logging
import time
from typing import Any, Dict, Optional, Tuple
import cv2
import numpy as np

logger = logging.getLogger(__name__)


class TamperType(str, Enum):
    """Types of camera tampering and physical sensor faults."""

    NORMAL = "NORMAL"
    LENS_OCCLUSION = "LENS_OCCLUSION"      # Lens covered by tape, paint, hand, or blackout
    SEVERE_BLUR = "SEVERE_BLUR"            # Defocus, lens grease, severe fogging
    SCENE_SHIFT = "SCENE_SHIFT"            # Camera rotated, knocked sideways, or misaligned
    FRAME_FREEZE = "FRAME_FREEZE"          # Video stream frozen / identical repeat frames
    STREAM_DROP = "STREAM_DROP"            # Frame missing, corrupted, or 0-byte


@dataclass
class TamperDiagnosticResult:
    """Diagnostic outcome of camera sensor tamper evaluation."""

    camera_id: str
    is_tampered: bool
    tamper_type: TamperType
    confidence: float = 0.0
    laplacian_variance: float = 0.0
    brightness_mean: float = 0.0
    brightness_std: float = 0.0
    scene_similarity: float = 1.0
    details: str = "Sensor operating normally"
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary representation."""
        return {
            "camera_id": self.camera_id,
            "is_tampered": self.is_tampered,
            "tamper_type": self.tamper_type.value,
            "confidence": round(self.confidence, 4),
            "laplacian_variance": round(self.laplacian_variance, 2),
            "brightness_mean": round(self.brightness_mean, 2),
            "brightness_std": round(self.brightness_std, 2),
            "scene_similarity": round(self.scene_similarity, 4),
            "details": self.details,
            "timestamp": self.timestamp,
        }


class CameraTamperDetector:
    """Lightweight, sub-millisecond CV diagnostic engine for camera sensor health and tamper detection."""

    def __init__(
        self,
        camera_id: str = "camera_default",
        blackout_threshold: float = 12.0,
        uniformity_std_threshold: float = 7.5,
        blur_ratio_threshold: float = 0.25,
        absolute_blur_min: float = 15.0,
        scene_similarity_threshold: float = 0.45,
        freeze_duration_threshold: float = 2.0,
        processing_width: int = 160,
        processing_height: int = 90,
        debounce_consecutive_frames: int = 2,
    ) -> None:
        """Initialize the camera tamper detector.

        Args:
            camera_id: Identifier of the monitored camera.
            blackout_threshold: Mean brightness below which blackout is suspected.
            uniformity_std_threshold: Pixel std-dev below which spray-paint/solid covering is suspected.
            blur_ratio_threshold: Fraction of baseline sharpness below which defocus is flagged.
            absolute_blur_min: Floor Laplacian variance for sharp scenes.
            scene_similarity_threshold: Correlation below which camera displacement is flagged.
            freeze_duration_threshold: Seconds of identical static frames before freeze is declared.
            processing_width: Width to downsample frames for sub-millisecond execution.
            processing_height: Height to downsample frames for sub-millisecond execution.
            debounce_consecutive_frames: Number of consecutive tampered evaluations before triggering alarm.
        """
        self.camera_id = camera_id
        self.blackout_threshold = blackout_threshold
        self.uniformity_std_threshold = uniformity_std_threshold
        self.blur_ratio_threshold = blur_ratio_threshold
        self.absolute_blur_min = absolute_blur_min
        self.scene_similarity_threshold = scene_similarity_threshold
        self.freeze_duration_threshold = freeze_duration_threshold
        self.processing_width = processing_width
        self.processing_height = processing_height
        self.debounce_consecutive_frames = debounce_consecutive_frames

        # Baseline calibration state
        self.is_calibrated: bool = False
        self.baseline_gray: Optional[np.ndarray] = None
        self.baseline_laplacian_var: float = 0.0
        self.baseline_brightness_mean: float = 0.0
        self.baseline_brightness_std: float = 0.0
        self.baseline_hist: Optional[np.ndarray] = None

        # Tracking state
        self._prev_gray: Optional[np.ndarray] = None
        self._freeze_start_time: Optional[float] = None
        self._consecutive_tamper_count: int = 0
        self._last_suspected_type: TamperType = TamperType.NORMAL

    def calibrate_baseline(self, frame: np.ndarray) -> None:
        """Calibrate clean reference baseline from a verified, uncompromised frame."""
        if frame is None or frame.size == 0:
            logger.warning(f"Cannot calibrate baseline for camera '{self.camera_id}': empty frame.")
            return

        gray = self._preprocess(frame)
        self.baseline_gray = gray
        self.baseline_laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        self.baseline_brightness_mean = float(np.mean(gray))
        self.baseline_brightness_std = float(np.std(gray))

        # 16-bin normalized histogram
        hist = cv2.calcHist([gray], [0], None, [16], [0, 256])
        cv2.normalize(hist, hist, alpha=0, beta=1, norm_type=cv2.NORM_MINMAX)
        self.baseline_hist = hist

        self.is_calibrated = True
        logger.info(
            f"Calibrated baseline for camera '{self.camera_id}': "
            f"sharpness={self.baseline_laplacian_var:.1f}, mean={self.baseline_brightness_mean:.1f}, "
            f"std={self.baseline_brightness_std:.1f}"
        )

    def reset_baseline(self) -> None:
        """Reset calibrated baseline reference."""
        self.is_calibrated = False
        self.baseline_gray = None
        self.baseline_laplacian_var = 0.0
        self.baseline_brightness_mean = 0.0
        self.baseline_brightness_std = 0.0
        self.baseline_hist = None
        self._prev_gray = None
        self._freeze_start_time = None
        self._consecutive_tamper_count = 0
        self._last_suspected_type = TamperType.NORMAL

    def _preprocess(self, frame: np.ndarray) -> np.ndarray:
        """Downsample and convert frame to grayscale for fast vector operations."""
        if len(frame.shape) == 3:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            gray = frame

        if (gray.shape[1], gray.shape[0]) != (self.processing_width, self.processing_height):
            gray = cv2.resize(gray, (self.processing_width, self.processing_height), interpolation=cv2.INTER_NEAREST)

        return gray

    def evaluate(self, frame: Optional[np.ndarray], current_time: Optional[float] = None) -> TamperDiagnosticResult:
        """Evaluate a frame against tamper conditions with sub-millisecond execution.

        Args:
            frame: Video frame from camera or None if stream dropped.
            current_time: Optional timestamp (defaults to time.time()).

        Returns:
            TamperDiagnosticResult with detailed diagnostic measurements.
        """
        now = current_time if current_time is not None else time.time()

        # 1. Stream drop check
        if frame is None or frame.size == 0:
            self._consecutive_tamper_count += 1
            return TamperDiagnosticResult(
                camera_id=self.camera_id,
                is_tampered=True,
                tamper_type=TamperType.STREAM_DROP,
                confidence=1.0,
                details="No video frame received; stream disconnected or capture timed out",
                timestamp=now,
            )

        gray = self._preprocess(frame)

        # Auto-calibrate baseline on very first clean frame if not explicitly calibrated
        if not self.is_calibrated:
            self.calibrate_baseline(frame)

        # Core fast statistical measurements
        mean_val = float(np.mean(gray))
        std_val = float(np.std(gray))
        lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())

        # 2. Frame Freeze Check
        is_frozen = False
        if self._prev_gray is not None:
            diff = float(np.mean(np.abs(gray.astype(np.int16) - self._prev_gray.astype(np.int16))))
            if diff < 0.1:  # Exactly or near identical frames
                if self._freeze_start_time is None:
                    self._freeze_start_time = getattr(self, "_prev_time", now)
                elif (now - self._freeze_start_time) >= self.freeze_duration_threshold:
                    is_frozen = True
            else:
                self._freeze_start_time = None
        else:
            self._freeze_start_time = None

        self._prev_gray = gray.copy()
        self._prev_time = now

        if is_frozen:
            return TamperDiagnosticResult(
                camera_id=self.camera_id,
                is_tampered=True,
                tamper_type=TamperType.FRAME_FREEZE,
                confidence=0.98,
                laplacian_variance=lap_var,
                brightness_mean=mean_val,
                brightness_std=std_val,
                details=f"Video stream frozen for {now - (self._freeze_start_time or now):.1f}s",
                timestamp=now,
            )

        # 3. Lens Occlusion Check (Blackout, Tape, Spray-Paint)
        # 3a. Total blackout
        if mean_val < self.blackout_threshold:
            conf = min(1.0, (self.blackout_threshold - mean_val) / self.blackout_threshold + 0.5)
            return self._finalize_result(
                TamperType.LENS_OCCLUSION,
                conf,
                lap_var,
                mean_val,
                std_val,
                1.0,
                f"Lens blackout or total darkness detected (mean={mean_val:.1f} < {self.blackout_threshold})",
                now,
            )

        # 3b. Solid spray-paint or uniform tape covering (low intensity standard deviation)
        if std_val < self.uniformity_std_threshold:
            conf = min(1.0, (self.uniformity_std_threshold - std_val) / self.uniformity_std_threshold + 0.6)
            return self._finalize_result(
                TamperType.LENS_OCCLUSION,
                conf,
                lap_var,
                mean_val,
                std_val,
                1.0,
                f"Uniform lens occlusion or spray-paint detected (std={std_val:.1f} < {self.uniformity_std_threshold})",
                now,
            )

        # 4. Scene Shift / Physical Misalignment Check
        similarity = 1.0
        if self.is_calibrated and self.baseline_gray is not None:
            # Fast template correlation between current downsampled frame and baseline
            corr = cv2.matchTemplate(gray, self.baseline_gray, cv2.TM_CCOEFF_NORMED)[0][0]
            similarity = float(max(0.0, corr))

            if similarity < self.scene_similarity_threshold:
                conf = min(1.0, 1.0 - similarity)
                return self._finalize_result(
                    TamperType.SCENE_SHIFT,
                    conf,
                    lap_var,
                    mean_val,
                    std_val,
                    similarity,
                    f"Physical camera displacement detected (scene similarity={similarity:.2f} < {self.scene_similarity_threshold})",
                    now,
                )

        # 5. Severe Defocus / Blur Check (Scene is still aligned, but lost sharpness)
        is_blurred = False
        blur_conf = 0.0
        if self.is_calibrated and self.baseline_laplacian_var > self.absolute_blur_min:
            drop_ratio = lap_var / max(self.baseline_laplacian_var, 1e-5)
            if drop_ratio < self.blur_ratio_threshold:
                is_blurred = True
                blur_conf = min(1.0, 1.0 - drop_ratio)

        if is_blurred:
            return self._finalize_result(
                TamperType.SEVERE_BLUR,
                blur_conf,
                lap_var,
                mean_val,
                std_val,
                similarity,
                f"Severe defocus/blur detected (sharpness={lap_var:.1f}, baseline={self.baseline_laplacian_var:.1f})",
                now,
            )

        # Frame is normal
        self._consecutive_tamper_count = 0
        self._last_suspected_type = TamperType.NORMAL
        return TamperDiagnosticResult(
            camera_id=self.camera_id,
            is_tampered=False,
            tamper_type=TamperType.NORMAL,
            confidence=0.0,
            laplacian_variance=lap_var,
            brightness_mean=mean_val,
            brightness_std=std_val,
            scene_similarity=similarity,
            details="Sensor operating normally",
            timestamp=now,
        )

    def _finalize_result(
        self,
        suspected_type: TamperType,
        confidence: float,
        lap_var: float,
        mean_val: float,
        std_val: float,
        similarity: float,
        details: str,
        now: float,
    ) -> TamperDiagnosticResult:
        """Apply consecutive-frame debouncing to eliminate single-frame transient noise."""
        if self._last_suspected_type == suspected_type:
            self._consecutive_tamper_count += 1
        else:
            self._last_suspected_type = suspected_type
            self._consecutive_tamper_count = 1

        is_confirmed = self._consecutive_tamper_count >= self.debounce_consecutive_frames

        return TamperDiagnosticResult(
            camera_id=self.camera_id,
            is_tampered=is_confirmed,
            tamper_type=suspected_type if is_confirmed else TamperType.NORMAL,
            confidence=confidence if is_confirmed else confidence * 0.5,
            laplacian_variance=lap_var,
            brightness_mean=mean_val,
            brightness_std=std_val,
            scene_similarity=similarity,
            details=details if is_confirmed else f"Suspected {suspected_type.value} (evaluating confirmation)",
            timestamp=now,
        )

    def annotate(self, frame: np.ndarray, result: TamperDiagnosticResult) -> np.ndarray:
        """Render tactical warning overlays when tampering is detected."""
        if not result.is_tampered or result.tamper_type == TamperType.NORMAL:
            return frame

        annotated = frame.copy()
        h, w = annotated.shape[:2]

        # Tactical warning banner at top
        banner_h = 42
        overlay = annotated.copy()
        cv2.rectangle(overlay, (0, 0), (w, banner_h), (0, 0, 180), -1)  # Red warning banner
        cv2.addWeighted(overlay, 0.85, annotated, 0.15, 0, annotated)

        # Warning icon & text
        label = f"[ALERT: SENSOR TAMPER] {result.tamper_type.value} | Conf: {result.confidence*100:.0f}%"
        cv2.putText(
            annotated,
            label,
            (16, 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

        # Tactical red border around frame
        cv2.rectangle(annotated, (0, 0), (w - 1, h - 1), (0, 0, 220), 4)

        return annotated
