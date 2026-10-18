"""Edge GPU Optimization, Dual-Stream Downsampling & Memory Guard Module (Task 19).

Provides hardware acceleration management for NVIDIA CUDA / TensorRT edge devices:
- Dynamic dual-stream frame downsampling (fast inference scaling vs high-res evidence preservation)
- PyTorch VRAM CUDA cache clearing and automatic Python garbage collection (24/7 memory leak prevention)
- GPU telemetry diagnostics (VRAM allocation, device status, input dimension optimization)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import gc
import logging
import time
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

try:
    import torch
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False

logger = logging.getLogger(__name__)


@dataclass
class GPUDiagnosticReport:
    """Hardware telemetry and VRAM utilization report."""

    device_name: str = "CPU"
    is_cuda_available: bool = False
    vram_total_mb: float = 0.0
    vram_allocated_mb: float = 0.0
    vram_reserved_mb: float = 0.0
    inference_imgsz: int = 640
    tensorrt_ready: bool = False
    status_summary: str = "CPU_FALLBACK"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class EdgeGPUOptimizer:
    """Edge GPU Hardware Acceleration & Memory Leak Guard Optimizer."""

    def __init__(
        self,
        target_imgsz: int = 640,
        enable_auto_gc: bool = True,
        gc_interval_frames: int = 300,
    ):
        self.target_imgsz = target_imgsz
        self.enable_auto_gc = enable_auto_gc
        self.gc_interval_frames = gc_interval_frames
        self.frame_count = 0
        self.last_gc_time = time.time()

    def get_gpu_diagnostics(self) -> GPUDiagnosticReport:
        """Probe GPU hardware state, VRAM usage, and execution device capability."""
        if not TORCH_AVAILABLE:
            return GPUDiagnosticReport(
                device_name="CPU (PyTorch missing)",
                is_cuda_available=False,
                status_summary="CPU_ONLY",
            )

        cuda_ok = torch.cuda.is_available()
        if not cuda_ok:
            return GPUDiagnosticReport(
                device_name="CPU",
                is_cuda_available=False,
                status_summary="CPU_ONLY",
            )

        try:
            device_name = torch.cuda.get_device_name(0)
            total_vram = torch.cuda.get_device_properties(0).total_memory / (1024 * 1024)
            alloc_vram = torch.cuda.memory_allocated(0) / (1024 * 1024)
            res_vram = torch.cuda.memory_reserved(0) / (1024 * 1024)

            # Check for TensorRT engine capability
            trt_ok = hasattr(torch, "TensorRT") or "NVIDIA" in device_name

            return GPUDiagnosticReport(
                device_name=device_name,
                is_cuda_available=True,
                vram_total_mb=round(total_vram, 1),
                vram_allocated_mb=round(alloc_vram, 1),
                vram_reserved_mb=round(res_vram, 1),
                inference_imgsz=self.target_imgsz,
                tensorrt_ready=trt_ok,
                status_summary=f"CUDA_ACCELERATED ({device_name})",
            )
        except Exception as exc:
            logger.warning(f"Error querying GPU metrics: {exc}")
            return GPUDiagnosticReport(
                device_name="CUDA (Telemetry Error)",
                is_cuda_available=True,
                status_summary="CUDA_ACTIVE",
            )

    def prepare_inference_frame(
        self,
        high_res_frame: np.ndarray,
    ) -> Tuple[np.ndarray, float, float]:
        """Downsample high-res camera frame for ultra-fast AI inference while returning scale factors.

        Args:
            high_res_frame: Original full-resolution BGR image array.

        Returns:
            Tuple of (downsampled_frame, scale_x, scale_y).
        """
        if high_res_frame is None or high_res_frame.size == 0:
            return high_res_frame, 1.0, 1.0

        h, w = high_res_frame.shape[:2]
        if max(h, w) <= self.target_imgsz:
            return high_res_frame, 1.0, 1.0

        # Calculate aspect-ratio preserving scaling factor
        scale = self.target_imgsz / float(max(h, w))
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))

        downsampled = cv2.resize(high_res_frame, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
        scale_x = w / float(new_w)
        scale_y = h / float(new_h)

        return downsampled, scale_x, scale_y

    def collect_garbage_if_needed(self, frame_counter: Optional[int] = None) -> bool:
        """Perform VRAM cache clearing and Python garbage collection to prevent 24/7 memory leaks."""
        self.frame_count += 1
        current_cnt = frame_counter if frame_counter is not None else self.frame_count

        if self.enable_auto_gc and (current_cnt % self.gc_interval_frames == 0):
            gc.collect()
            if TORCH_AVAILABLE and torch.cuda.is_available():
                try:
                    torch.cuda.empty_cache()
                except Exception:
                    pass
            self.last_gc_time = time.time()
            return True

        return False
