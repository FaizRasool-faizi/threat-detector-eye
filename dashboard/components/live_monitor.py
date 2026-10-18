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

        # Clear beginner-friendly visual legend
        legend_html = (
            '<div style="background: #0f172a; border: 1px solid #334155; border-radius: 6px; '
            'padding: 8px 12px; margin-top: 6px; display: flex; justify-content: space-between; '
            'align-items: center; flex-wrap: wrap; gap: 8px; font-size: 11px;">'
            '<div style="display: flex; align-items: center; gap: 6px;">'
            '<span style="display: inline-block; width: 12px; height: 12px; background: rgba(239, 68, 68, 0.4); border: 2px solid #ef4444; border-radius: 2px;"></span>'
            '<strong style="color: #ef4444;">RED ZONE:</strong> '
            '<span style="color: #cbd5e1;">Restricted Facility Boundary (High Security • 5s Max Dwell)</span>'
            '</div>'
            '<div style="display: flex; align-items: center; gap: 6px;">'
            '<span style="display: inline-block; width: 12px; height: 12px; background: rgba(16, 185, 129, 0.4); border: 2px solid #10b981; border-radius: 2px;"></span>'
            '<strong style="color: #10b981;">GREEN ZONE:</strong> '
            '<span style="color: #cbd5e1;">Courtyard Perimeter Transit (Standard Walkway Corridor)</span>'
            '</div>'
            '</div>'
        )
        ctx.markdown(legend_html, unsafe_allow_html=True)
    else:
        # Sleek CSS Standby Surveillance Console
        standby_html = (
            '<div style="background: #0f172a; border: 2px dashed #334155; border-radius: 8px; '
            'min-height: 380px; display: flex; flex-direction: column; align-items: center; '
            'justify-content: center; color: #94a3b8; text-align: center; padding: 30px;">'
            '<div style="font-size: 48px; margin-bottom: 12px;">📹</div>'
            '<div style="font-size: 18px; font-weight: 700; color: #f8fafc; margin-bottom: 6px;">'
            'CAMERA SURVEILLANCE STANDBY</div>'
            '<div style="font-size: 13px; color: #64748b; max-width: 440px; line-height: 1.5;">'
            'Select a camera source in the sidebar and click <strong style="color: #38bdf8;">▶ START</strong> '
            'to begin real-time surveillance, threat detection, and perimeter zone monitoring.</div>'
            '</div>'
        )
        ctx.markdown(standby_html, unsafe_allow_html=True)
