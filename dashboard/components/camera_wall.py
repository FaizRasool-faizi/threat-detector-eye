"""Tactical Multi-Camera Wall and Alarm-to-Focus Component (Task 13).

Provides a high-density tactical video wall supporting 1-Up, 2x2 Wall, and 3x3 Overview
grids with automated Alarm-to-Focus spotlight magnification for perimeter breaches.
"""

from typing import Any, Dict, List, Optional
import cv2
import numpy as np
import streamlit as st

from dashboard.services.dashboard_state import DashboardState


def _get_mock_feed(w: int = 640, h: int = 360, label: str = "CAM", is_alert: bool = False) -> np.ndarray:
    """Generate a clean tactical placeholder frame when a camera stream is offline."""
    img = np.zeros((h, w, 3), dtype=np.uint8)
    img[:] = (15, 12, 6)  # Dark ink background

    # Subtle tactical grid
    for x in range(0, w, 40):
        cv2.line(img, (x, 0), (x, h), (25, 20, 10), 1)
    for y in range(0, h, 40):
        cv2.line(img, (0, y), (w, y), (25, 20, 10), 1)

    # Frame border
    border_color = (0, 0, 230) if is_alert else (70, 50, 20)
    cv2.rectangle(img, (2, 2), (w - 3, h - 3), border_color, 2 if not is_alert else 4)

    # Tactical label
    text_color = (50, 50, 255) if is_alert else (180, 160, 120)
    cv2.putText(img, label, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, text_color, 2)
    status_text = "STANDBY - ONLINE" if not is_alert else "BREACH DETECTED - FOCUS"
    cv2.putText(img, status_text, (20, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (100, 200, 100) if not is_alert else (0, 0, 255), 1)

    return img


def render_camera_wall(
    state: DashboardState,
    container: Optional[Any] = None,
) -> None:
    """Render the multi-camera surveillance wall with automated Alarm-to-Focus.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    # 1. Evaluate Active Threats across all cameras to drive Alarm-to-Focus
    active_breach_cam_id: Optional[str] = None
    active_breach_severity: str = "P4"

    for alert in state.current_alerts:
        sev = alert.get("severity", "P4")
        if sev in ("P0", "P1", "CRITICAL", "HIGH") and not alert.get("acknowledged", False):
            active_breach_cam_id = alert.get("camera_id", "cam-01")
            active_breach_severity = sev
            break

    # Automated Alarm-to-Focus switching
    if active_breach_cam_id and state.alarm_to_focus_enabled:
        state.active_focus_camera_id = active_breach_cam_id
    elif not state.active_focus_camera_id:
        state.active_focus_camera_id = state.selected_camera_id

    # 2. Camera Wall Controls Bar
    ctrl_col1, ctrl_col2, ctrl_col3, ctrl_col4 = ctx.columns([2, 2, 2, 2])

    with ctrl_col1:
        grid_mode = st.selectbox(
            "📺 Wall Layout",
            options=["2x2", "1-up", "3x3"],
            index=["2x2", "1-up", "3x3"].index(state.camera_wall_mode)
            if state.camera_wall_mode in ["2x2", "1-up", "3x3"]
            else 0,
            key="soc_wall_layout_select",
        )
        state.camera_wall_mode = grid_mode

    with ctrl_col2:
        auto_focus = st.toggle(
            "🚨 Alarm-to-Focus",
            value=state.alarm_to_focus_enabled,
            help="Automatically maximize camera feed when high-priority breach occurs",
            key="soc_alarm_focus_toggle",
        )
        state.alarm_to_focus_enabled = auto_focus

    with ctrl_col3:
        cameras_list = ["cam-01", "cam-02", "cam-03", "cam-04"]
        current_focus = state.active_focus_camera_id or "cam-01"
        chosen_focus = st.selectbox(
            "🎯 Spotlight Camera",
            options=cameras_list,
            index=cameras_list.index(current_focus) if current_focus in cameras_list else 0,
            key="soc_camera_focus_select",
        )
        state.active_focus_camera_id = chosen_focus

    with ctrl_col4:
        st.write("")
        st.write("")
        if active_breach_cam_id:
            st.markdown(
                f'<div style="background: rgba(239,68,68,0.2); border: 1px solid #ef4444; color: #ef4444; '
                f'border-radius: 4px; padding: 4px 8px; font-size: 11px; font-weight: bold; text-align: center;">'
                f'🚨 {active_breach_severity} INTRUSION ON {active_breach_cam_id.upper()}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div style="background: rgba(16,185,129,0.15); border: 1px solid #10b981; color: #10b981; '
                'border-radius: 4px; padding: 4px 8px; font-size: 11px; font-weight: bold; text-align: center;">'
                '🛡️ PERIMETER SECURED</div>',
                unsafe_allow_html=True,
            )

    # 3. Camera Metadata registry
    cameras_meta = [
        {"id": "cam-01", "name": "Sector North - Main Gate", "location": "North Entrance"},
        {"id": "cam-02", "name": "Sector East - Fence Line", "location": "East Boundary"},
        {"id": "cam-03", "name": "Sector South - Vehicle Transit", "location": "South Depot"},
        {"id": "cam-04", "name": "Sector West - Depot Courtyard", "location": "West Courtyard"},
    ]

    # 4. Render Grid according to selected layout
    if state.camera_wall_mode == "1-up":
        # Single Focus View
        focus_id = state.active_focus_camera_id or "cam-01"
        cam_meta = next((c for c in cameras_meta if c["id"] == focus_id), cameras_meta[0])
        _render_single_camera_card(ctx, state, cam_meta, is_spotlight=True)

    elif state.camera_wall_mode == "3x3":
        # 3x3 Overview Grid (shows 4 existing cameras + tactical standby channels)
        all_9_cams = list(cameras_meta)
        for i in range(5, 10):
            all_9_cams.append({"id": f"cam-0{i}", "name": f"Auxiliary Sector #{i}", "location": "Perimeter Standby"})

        for row_idx in range(3):
            row_cols = ctx.columns(3)
            for col_idx in range(3):
                cam_idx = row_idx * 3 + col_idx
                if cam_idx < len(all_9_cams):
                    cam = all_9_cams[cam_idx]
                    is_spotlight = cam["id"] == state.active_focus_camera_id
                    with row_cols[col_idx]:
                        _render_single_camera_card(row_cols[col_idx], state, cam, is_spotlight=is_spotlight)

    else:
        # Default: 2x2 Quad Wall
        top_cols = list(ctx.columns(2))
        bot_cols = list(ctx.columns(2))

        grid_slots = [
            (top_cols[0], cameras_meta[0]),
            (top_cols[1] if len(top_cols) > 1 else top_cols[0], cameras_meta[1]),
            (bot_cols[0], cameras_meta[2]),
            (bot_cols[1] if len(bot_cols) > 1 else bot_cols[0], cameras_meta[3]),
        ]

        for col, cam in grid_slots:
            with col:
                is_spotlight = cam["id"] == state.active_focus_camera_id
                _render_single_camera_card(col, state, cam, is_spotlight=is_spotlight)


def _render_single_camera_card(
    col_ctx: Any,
    state: DashboardState,
    cam_meta: Dict[str, str],
    is_spotlight: bool = False,
) -> None:
    """Helper to render an individual tactical camera feed card."""
    cam_id = cam_meta["id"]

    # Determine frame
    if cam_id == "cam-01" and state.current_frame is not None:
        frame_rgb = cv2.cvtColor(state.current_frame, cv2.COLOR_BGR2RGB)
    elif cam_id in state.camera_frames:
        frame_rgb = cv2.cvtColor(state.camera_frames[cam_id], cv2.COLOR_BGR2RGB)
    else:
        mock_bgr = _get_mock_feed(label=f"{cam_meta['name'].upper()}", is_alert=is_spotlight and state.total_alerts > 0)
        frame_rgb = cv2.cvtColor(mock_bgr, cv2.COLOR_BGR2RGB)

    # Tactical Border styling
    border_css = (
        "border: 2px solid #ef4444; box-shadow: 0 0 15px rgba(239,68,68,0.6);"
        if is_spotlight and state.total_alerts > 0
        else "border: 1px solid #06b6d4; box-shadow: 0 0 10px rgba(6,182,212,0.3);"
        if is_spotlight
        else "border: 1px solid #1e293b;"
    )

    badge = (
        '<span style="background: rgba(239,68,68,0.2); color: #ef4444; border: 1px solid #ef4444; '
        'padding: 1px 6px; border-radius: 3px; font-size: 10px; font-weight: bold;">SPOTLIGHT</span>'
        if is_spotlight
        else '<span style="background: rgba(16,185,129,0.15); color: #10b981; border: 1px solid #10b981; '
        'padding: 1px 6px; border-radius: 3px; font-size: 10px; font-weight: bold;">LIVE</span>'
    )

    col_ctx.markdown(
        f"""
        <div style="background: #090d16; border-radius: 6px; padding: 6px; margin-bottom: 4px; {border_css}">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; font-size: 11px; font-family: monospace;">
                <span style="font-weight: bold; color: #f1f5f9;">{cam_meta['name']}</span>
                <div>{badge}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_ctx.image(
        frame_rgb,
        channels="RGB",
        use_container_width=True,
    )

    fps_display = f"{state.fps:.1f} FPS" if cam_id == "cam-01" else "30.0 FPS"
    tracks_display = f"{state.active_track_count} Subjects" if cam_id == "cam-01" else "0 Subjects"

    col_ctx.markdown(
        f"""
        <div style="display: flex; justify-content: space-between; font-size: 10px; font-family: monospace; color: #94a3b8; margin-top: 2px; margin-bottom: 10px;">
            <span>⚡ {fps_display}</span>
            <span>👥 {tracks_display}</span>
            <span style="color: #06b6d4;">{cam_meta['location']}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
