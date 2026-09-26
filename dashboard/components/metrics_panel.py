"""Metrics Panel Component.

Renders real-time telemetry counters and performance KPIs.
"""

from typing import Any, Optional
import streamlit as st

from dashboard.services.dashboard_state import DashboardState


def render_metrics_panel(state: DashboardState, container: Optional[Any] = None) -> None:
    """Render top operational KPI metrics row.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    col1, col2, col3, col4, col5, col6 = ctx.columns(6)

    with col1:
        st.metric(
            label="Pipeline FPS",
            value=f"{state.fps:.1f}",
            delta=None,
        )

    with col2:
        st.metric(
            label="Inference Latency",
            value=f"{state.latency_ms:.1f} ms",
            delta=None,
        )

    with col3:
        st.metric(
            label="Active Tracks",
            value=str(state.active_track_count),
        )

    with col4:
        st.metric(
            label="Total Events",
            value=str(state.total_events),
        )

    with col5:
        st.metric(
            label="Total Alerts",
            value=str(state.total_alerts),
        )

    with col6:
        st.metric(
            label="Snapshots",
            value=str(state.total_snapshots),
        )
