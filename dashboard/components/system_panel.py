"""System & Hardware Diagnostics Panel Component.

Displays runtime environment, GPU acceleration status, and model metadata.
"""

import sys
from typing import Any, Dict, Optional
import streamlit as st
import torch

from dashboard.services.dashboard_state import DashboardState
from src.utils.config_loader import load_settings


def get_system_diagnostics(
    state: Optional[DashboardState] = None,
    settings: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Gather complete hardware and application diagnostic telemetry."""
    if settings is None:
        settings = load_settings()

    cuda_available = torch.cuda.is_available()
    gpu_name = torch.cuda.get_device_name(0) if cuda_available else "N/A (CPU Only)"

    app_status = "READY"
    fps = 0.0
    latency = 0.0
    if state:
        if state.running:
            app_status = "RUNNING"
        elif state.paused:
            app_status = "PAUSED"
        elif state.completed:
            app_status = "COMPLETED"
        elif state.stopped:
            app_status = "STOPPED"
        fps = state.fps
        latency = state.latency_ms

    det_cfg = settings.get("detection", {})
    model_type = det_cfg.get("model_type", "yolo11n")
    model_path = det_cfg.get("model_path", "models/pretrained/yolo11n.pt")

    return {
        "python_version": sys.version.split()[0],
        "pytorch_version": torch.__version__,
        "cuda_available": cuda_available,
        "gpu_name": gpu_name,
        "model_type": model_type,
        "model_path": model_path,
        "app_status": app_status,
        "processing_fps": fps,
        "inference_latency_ms": latency,
    }


def render_system_panel(
    state: DashboardState,
    container: Optional[Any] = None,
    settings: Optional[Dict[str, Any]] = None,
) -> None:
    """Render system diagnostics card and environment metadata.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
        settings: Project settings dictionary.
    """
    ctx = container or st

    ctx.subheader("System & Diagnostics")
    diag = get_system_diagnostics(state, settings)

    c1, c2 = ctx.columns(2)

    with c1:
        st.write(f"**Application Status:** `{diag['app_status']}`")
        st.write(f"**Python Runtime:** `{diag['python_version']}`")
        st.write(f"**PyTorch Version:** `{diag['pytorch_version']}`")
        cuda_badge = "Active (CUDA Available)" if diag["cuda_available"] else "Inactive (CPU Mode)"
        st.write(f"**Acceleration:** `{cuda_badge}`")

    with c2:
        st.write(f"**Compute Device:** `{diag['gpu_name']}`")
        st.write(f"**Detector Architecture:** `{diag['model_type']}`")
        st.write(f"**Model Weights:** `{diag['model_path']}`")
        st.write(f"**Inference Latency:** `{diag['inference_latency_ms']:.1f} ms`")
