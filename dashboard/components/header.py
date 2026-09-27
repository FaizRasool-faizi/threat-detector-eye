"""Professional Security Operations Center (SOC) Header Component.

Renders an enterprise-grade header with system health indicators, camera
connection badges, masked source info, notification count, and sound controls.
"""

from datetime import datetime
from typing import Any, Optional
import streamlit as st

from dashboard.services.dashboard_state import DashboardState
from dashboard.utils.event_display import mask_rtsp_url


def render_header(
    state: DashboardState,
    container: Optional[Any] = None,
) -> None:
    """Render the top SOC monitoring header.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    # System Status determination
    if state.running:
        sys_status = "OPERATIONAL"
        sys_color = "#22c55e"
        sys_icon = "🟢"
    elif state.paused:
        sys_status = "PAUSED"
        sys_color = "#f59e0b"
        sys_icon = "🟡"
    elif state.completed:
        sys_status = "STANDBY"
        sys_color = "#94a3b8"
        sys_icon = "⚪"
    elif state.stopped:
        sys_status = "STOPPED"
        sys_color = "#ef4444"
        sys_icon = "🔴"
    else:
        sys_status = "READY"
        sys_color = "#38bdf8"
        sys_icon = "🔵"

    # Camera Feed Status
    if state.connection_status == "CONNECTED":
        cam_status = "CONNECTED"
        cam_color = "#22c55e"
        cam_icon = "🟢"
    elif state.connection_status == "FAILED":
        cam_status = "OFFLINE"
        cam_color = "#ef4444"
        cam_icon = "🔴"
    else:
        cam_status = "STANDBY"
        cam_color = "#94a3b8"
        cam_icon = "⚪"

    # Source formatting (masked)
    clean_source = mask_rtsp_url(state.source_val)
    source_type_label = {
        "recorded": "Recorded Video File",
        "webcam": "Local Hardware Camera",
        "rtsp": "Mobile RTSP / IP Camera",
    }.get(state.source_type, state.source_type.upper())

    # Notification count
    unread_count = state.unread_notification_count
    notif_badge_col = "#ef4444" if unread_count > 0 else "#64748b"

    now_time = datetime.now().strftime("%I:%M:%S %p")

    header_html = f"""
    <div style="
        background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
        border: 1px solid #334155;
        border-radius: 8px;
        padding: 16px 20px;
        margin-bottom: 16px;
        color: #f8fafc;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.2);
    ">
        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;">
            <div style="display: flex; align-items: center; gap: 14px;">
                <div style="
                    background: #1e3a8a;
                    color: #60a5fa;
                    padding: 10px 14px;
                    border-radius: 8px;
                    font-size: 22px;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                ">🛡️</div>
                <div>
                    <div style="font-size: 20px; font-weight: 800; letter-spacing: 0.5px; color: #f8fafc;">
                        PERIMETER AWARENESS
                        <span style="font-size: 13px; font-weight: 500; color: #94a3b8; margin-left: 6px;">
                            SECURITY OPERATIONS CENTER
                        </span>
                    </div>
                    <div style="font-size: 12px; color: #94a3b8; margin-top: 2px;">
                        Source: <strong style="color: #cbd5e1;">{source_type_label}</strong> &nbsp;|&nbsp;
                        Target: <code style="color: #38bdf8; background: rgba(56,189,248,0.1); padding: 2px 6px; border-radius: 4px;">{clean_source}</code>
                    </div>
                </div>
            </div>

            <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                <div style="
                    background: rgba(15, 23, 42, 0.6);
                    border: 1px solid #334155;
                    padding: 6px 12px;
                    border-radius: 6px;
                    font-size: 12px;
                ">
                    <span style="color: #94a3b8; font-weight: 600;">SYSTEM:</span>
                    <span style="color: {sys_color}; font-weight: 700; margin-left: 4px;">{sys_icon} {sys_status}</span>
                </div>

                <div style="
                    background: rgba(15, 23, 42, 0.6);
                    border: 1px solid #334155;
                    padding: 6px 12px;
                    border-radius: 6px;
                    font-size: 12px;
                ">
                    <span style="color: #94a3b8; font-weight: 600;">CAMERA:</span>
                    <span style="color: {cam_color}; font-weight: 700; margin-left: 4px;">{cam_icon} {cam_status}</span>
                </div>

                <div style="
                    background: rgba(15, 23, 42, 0.6);
                    border: 1px solid #334155;
                    padding: 6px 12px;
                    border-radius: 6px;
                    font-size: 12px;
                    color: #cbd5e1;
                ">
                    🕒 <strong>{now_time}</strong>
                </div>

                <div style="
                    background: {notif_badge_col};
                    color: #ffffff;
                    padding: 6px 12px;
                    border-radius: 6px;
                    font-size: 12px;
                    font-weight: 700;
                    display: flex;
                    align-items: center;
                    gap: 6px;
                ">
                    <span>🔔</span>
                    <span>{unread_count} Unread</span>
                </div>
            </div>
        </div>
    </div>
    """
    ctx.markdown(header_html, unsafe_allow_html=True)
