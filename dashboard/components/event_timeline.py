"""Recent Security Events Timeline Component.

Renders an intuitive, chronological activity timeline translating machine events
into human-readable security milestones.
"""

from typing import Any, Optional
import streamlit as st

from dashboard.services.dashboard_state import DashboardState
from dashboard.utils.event_display import (
    format_human_event_title,
    get_event_display_info,
    get_severity_color,
)


def render_event_timeline(
    state: DashboardState,
    container: Optional[Any] = None,
) -> None:
    """Render the chronological security event timeline.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    ctx.subheader("📜 Recent Security Activity Timeline")

    if not state.recent_events:
        ctx.markdown(
            """
            <div style="
                background: #1e293b;
                border: 1px dashed #334155;
                border-radius: 8px;
                padding: 24px;
                text-align: center;
                color: #94a3b8;
            ">
                No perimeter events recorded in the current session.
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    # Render up to 15 recent events
    timeline_html = '<div style="display: flex; flex-direction: column; gap: 8px;">'

    for ev in state.recent_events[:15]:
        etype = ev.get("event_type", "EVENT")
        sev = ev.get("severity", "LOW")
        zname = ev.get("zone", "Perimeter")
        ts = ev.get("timestamp", "-")
        msg = ev.get("message", "")
        tid = ev.get("track_id", "-")

        info = get_event_display_info(etype)
        human_title = f"{info['icon']} {info['title']}"
        sev_color = get_severity_color(sev)

        timeline_html += f"""
        <div style="
            background: #1e293b;
            border-left: 4px solid {sev_color};
            border-top: 1px solid #334155;
            border-right: 1px solid #334155;
            border-bottom: 1px solid #334155;
            border-radius: 6px;
            padding: 10px 14px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 8px;
        ">
            <div style="display: flex; align-items: center; gap: 12px;">
                <span style="font-size: 16px;">{info['icon']}</span>
                <div>
                    <div style="font-weight: 700; font-size: 14px; color: #f8fafc;">
                        {info['title']}
                    </div>
                    <div style="font-size: 12px; color: #94a3b8; margin-top: 2px;">
                        📍 Zone: <strong style="color: #cbd5e1;">{zname}</strong>
                        {' &nbsp;|&nbsp; Track ' + tid if tid != '-' else ''}
                        {' &nbsp;|&nbsp; ' + msg if msg else ''}
                    </div>
                </div>
            </div>
            <div style="text-align: right;">
                <span style="
                    background: rgba(255,255,255,0.06);
                    color: {sev_color};
                    border: 1px solid {sev_color};
                    padding: 2px 8px;
                    border-radius: 4px;
                    font-size: 11px;
                    font-weight: 700;
                ">{sev}</span>
                <div style="font-size: 11px; color: #64748b; margin-top: 4px;">
                    🕒 {ts}
                </div>
            </div>
        </div>
        """

    timeline_html += "</div>"
    ctx.markdown(timeline_html, unsafe_allow_html=True)
