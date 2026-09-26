"""Video Monitoring Panel Component.

Renders annotated video frames with bounding boxes, zones, tracking IDs,
and alert overlays, along with frame metrics.
"""

from typing import Any, Optional
import cv2
import numpy as np
import streamlit as st

from dashboard.services.dashboard_state import DashboardState


def render_video_panel(state: DashboardState, container: Optional[Any] = None) -> None:
    """Render the primary live video display area.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    if state.current_frame is not None:
        rgb_frame = cv2.cvtColor(state.current_frame, cv2.COLOR_BGR2RGB)
        h, w = state.current_frame.shape[:2]

        ctx.image(
            rgb_frame,
            channels="RGB",
            use_container_width=True,
            caption=f"Frame: {state.frame_index} | Res: {w}x{h} | FPS: {state.fps:.1f} | Active Tracks: {state.active_track_count}",
        )
    else:
        # Placeholder when stopped or awaiting initialization
        placeholder = np.full((400, 640, 3), 20, dtype=np.uint8)
        cv2.putText(
            placeholder,
            "PERIMETER MONITOR STANDBY",
            (80, 190),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (90, 105, 120),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            placeholder,
            "Select source in sidebar and click START",
            (110, 230),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (70, 85, 100),
            1,
            cv2.LINE_AA,
        )
        ctx.image(placeholder, channels="BGR", use_container_width=True)
