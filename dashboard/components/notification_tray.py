"""Notification Tray & Quick Triage Panel Component.

Renders an operator notification tray with unread alert badges, quick acknowledge,
and chronological security notification stream.
"""

from typing import Any, Optional
import streamlit as st

from dashboard.services.dashboard_state import DashboardState
from dashboard.utils.event_display import (
    format_human_event_title,
    get_event_display_info,
    get_severity_color,
)


def render_notification_tray(
    state: DashboardState,
    container: Optional[Any] = None,
) -> None:
    """Render the notification panel.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    unread_count = state.unread_notification_count
    tray_title = f"🔔 Notifications ({unread_count} Unread)" if unread_count > 0 else "🔔 Notifications (All Clear)"

    with ctx.expander(tray_title, expanded=(unread_count > 0)):
        if not state.notifications:
            st.caption("No notifications recorded.")
            return

        c_top1, c_top2 = st.columns([7, 3])
        with c_top1:
            st.caption(f"Showing last {len(state.notifications)} security notifications")
        with c_top2:
            if unread_count > 0:
                if st.button("Mark all as read", key="btn_notif_mark_all", use_container_width=True):
                    state.acknowledge_all()
                    st.rerun()

        for notif in state.notifications[:10]:
            nid = notif.get("id", "")
            sev = notif.get("severity", "LOW")
            etype = notif.get("event_type", "EVENT")
            title = notif.get("title") or format_human_event_title(etype)
            zname = notif.get("zone_name", "Perimeter")
            t_str = notif.get("time_str", "Just now")
            is_acked = notif.get("acknowledged", False)
            sev_col = get_severity_color(sev)

            ack_status = "✓ Read" if is_acked else "⚠️ New"
            ack_col = "#22c55e" if is_acked else "#ef4444"

            st.markdown(
                f"""
                <div style="
                    background: #0f172a;
                    border: 1px solid #334155;
                    border-left: 4px solid {sev_col};
                    border-radius: 6px;
                    padding: 10px 12px;
                    margin-bottom: 8px;
                    display: flex;
                    justify-content: space-between;
                    align-items: center;
                ">
                    <div>
                        <div style="font-weight: 700; font-size: 13px; color: #f8fafc;">
                            {title}
                        </div>
                        <div style="font-size: 11px; color: #94a3b8; margin-top: 2px;">
                            📍 {zname} &nbsp;|&nbsp; 🕒 {t_str}
                        </div>
                    </div>
                    <div>
                        <span style="
                            font-size: 11px;
                            font-weight: 700;
                            color: {ack_col};
                            background: rgba(255,255,255,0.05);
                            padding: 2px 6px;
                            border-radius: 4px;
                            border: 1px solid {ack_col};
                        ">{ack_status}</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
