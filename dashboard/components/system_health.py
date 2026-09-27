"""System Health & Technical Diagnostics Component.

Provides a clean, non-intrusive diagnostics panel for technical administrators and
control room engineers detailing hardware, latency, and pipeline telemetry.
"""

import sys
from typing import Any, Dict, Optional
import streamlit as st
import torch

from dashboard.services.dashboard_state import DashboardState
from src.utils.config_loader import load_settings


def render_system_health(
    state: DashboardState,
    container: Optional[Any] = None,
    settings: Optional[Dict[str, Any]] = None,
) -> None:
    """Render the technical system health telemetry panel.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
        settings: Project settings dictionary.
    """
    ctx = container or st

    if settings is None:
        settings = load_settings()

    cuda_available = torch.cuda.is_available()
    gpu_name = torch.cuda.get_device_name(0) if cuda_available else "N/A (CPU Mode)"
    det_cfg = settings.get("detection", {})
    model_type = det_cfg.get("model_type", "yolo11n")

    with ctx.expander("🛠️ Technical Diagnostics & System Health", expanded=False):
        c1, c2, c3 = st.columns(3)

        with c1:
            st.write("###### Pipeline Performance")
            st.write(f"**Throughput:** `{state.fps:.1f} FPS`")
            st.write(f"**Inference Latency:** `{state.latency_ms:.1f} ms`")
            st.write(f"**Active Tracks:** `{state.active_track_count}`")

        with c2:
            st.write("###### Hardware & Compute")
            st.write(f"**Compute Device:** `{gpu_name}`")
            cuda_status = "🟢 CUDA Accelerated" if cuda_available else "🟡 CPU Mode"
            st.write(f"**Acceleration:** {cuda_status}")
            st.write(f"**PyTorch Version:** `{torch.__version__}`")

        with c3:
            st.write("###### Stream & Model Specs")
            st.write(f"**Vision Model:** `{model_type.upper()}`")
            st.write(f"**Source Mode:** `{state.source_type.upper()}`")
            st.write(f"**Feed Status:** `{state.connection_status}`")
