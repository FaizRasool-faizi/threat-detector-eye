"""Zone Security Monitoring Panel Component.

Displays real-time occupancy, human-friendly status badges, and perimeter boundary
telemetry for all monitored zones.
"""

from typing import Any, Optional
import streamlit as st

from dashboard.services.dashboard_state import DashboardState


def render_zone_panel(
    state: DashboardState,
    container: Optional[Any] = None,
) -> None:
    """Render monitored security zone status cards.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    ctx.subheader("📍 Monitored Perimeter Zones")

    if not state.zone_status:
        ctx.caption("No zone status available.")
        return

    cols = ctx.columns(len(state.zone_status))

    for i, (zid, zitem) in enumerate(state.zone_status.items()):
        occ = zitem.occupancy_count
        if occ >= 3:
            status_text = "CROWD LIMIT EXCEEDED"
            status_badge_col = "#ef4444"
            status_icon = "🔴"
        elif occ > 0:
            status_text = f"OCCUPIED ({occ} PERSON{'S' if occ != 1 else ''})"
            status_badge_col = "#f59e0b"
            status_icon = "🟠"
        else:
            status_text = "CLEAR"
            status_badge_col = "#22c55e"
            status_icon = "🟢"

        with cols[i]:
            card_html = f"""
            <div style="
                background: #1e293b;
                border: 1px solid #334155;
                border-top: 4px solid {status_badge_col};
                border-radius: 8px;
                padding: 14px 16px;
                margin-bottom: 12px;
                box-shadow: 0 2px 4px rgba(0,0,0,0.15);
            ">
                <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px;">
                    <div>
                        <div style="font-weight: 700; font-size: 15px; color: #f8fafc;">{zitem.zone_name}</div>
                        <div style="font-size: 11px; color: #64748b; margin-top: 2px;">Zone ID: {zid}</div>
                    </div>
                    <span style="font-size: 18px;">{status_icon}</span>
                </div>

                <div style="display: flex; justify-content: space-between; align-items: baseline; margin: 12px 0;">
                    <span style="font-size: 13px; color: #94a3b8; font-weight: 600;">OCCUPANCY:</span>
                    <span style="font-size: 26px; font-weight: 800; color: #f8fafc;">
                        {occ} <span style="font-size: 14px; font-weight: 500; color: #64748b;">people</span>
                    </span>
                </div>

                <div>
                    <span style="
                        display: inline-block;
                        padding: 3px 8px;
                        border-radius: 4px;
                        font-size: 11px;
                        font-weight: 700;
                        background: rgba(255,255,255,0.06);
                        color: {status_badge_col};
                        border: 1px solid {status_badge_col};
                    ">{status_text}</span>
                </div>
            </div>
            """
            st.markdown(card_html, unsafe_allow_html=True)
