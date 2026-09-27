"""Live Video Monitor Component.

Renders the primary visual surveillance viewer with clean bounding box overlays,
zone boundaries, human-friendly telemetry, and camera connection indicators.
"""

from typing import Any, Optional
import cv2
import numpy as np
import streamlit as st

from dashboard.services.dashboard_state import DashboardState


def render_live_monitor(
    state: DashboardState,
    container: Optional[Any] = None,
) -> None:
    """Render the primary live security camera video feed.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    # Top Status Bar over Video
    cam_badge = (
        '<span style="background: rgba(34, 197, 94, 0.15); color: #22c55e; border: 1px solid #22c55e; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 700;">LIVE FEED</span>'
        if state.running
        else '<span style="background: rgba(148, 163, 184, 0.15); color: #94a3b8; border: 1px solid #64748b; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 700;">STANDBY</span>'
    )

    ctx.markdown(
        f"""
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
            <div style="font-size: 16px; font-weight: 700; color: #f8fafc;">
                📹 Live Camera Monitoring
            </div>
            <div>
                {cam_badge}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if state.current_frame is not None:
        rgb_frame = cv2.cvtColor(state.current_frame, cv2.COLOR_BGR2RGB)
        h, w = state.current_frame.shape[:2]

        ctx.image(
            rgb_frame,
            channels="RGB",
            use_container_width=True,
            caption=f"Camera Feed ({w}x{h}) | People Visible: {state.active_track_count} | Frame: {state.frame_index}",
        )
    else:
        # High quality standby placeholder
        placeholder = np.full((450, 720, 3), 15, dtype=np.uint8)
        # Subtle grid pattern
        placeholder[::30, :, :] = 25
        placeholder[:, ::30, :] = 25

        cv2.putText(
            placeholder,
            "PERIMETER MONITORING SYSTEM",
            (140, 200),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.85,
            (200, 210, 220),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            placeholder,
            "Select camera source in sidebar and click START to begin live monitoring",
            (110, 240),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.50,
            (120, 140, 160),
            1,
            cv2.LINE_AA,
        )
        ctx.image(placeholder, channels="BGR", use_container_width=True)
