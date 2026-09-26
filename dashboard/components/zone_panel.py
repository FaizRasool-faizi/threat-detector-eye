"""Zone Monitoring Panel Component.

Displays real-time occupancy counts, occupant track IDs, and operational status per zone.
"""

from typing import Any, Optional
import streamlit as st

from dashboard.services.dashboard_state import DashboardState


def render_zone_panel(state: DashboardState, container: Optional[Any] = None) -> None:
    """Render zone operational cards with occupancy and status.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    ctx.subheader("Monitored Zones")

    if not state.zone_status:
        ctx.caption("No zone status available.")
        return

    cols = ctx.columns(len(state.zone_status))

    status_badge_colors = {
        "NORMAL": "#22c55e",
        "OCCUPIED": "#f59e0b",
        "THRESHOLD EXCEEDED": "#ef4444",
    }

    for i, (zid, zitem) in enumerate(state.zone_status.items()):
        badge_col = status_badge_colors.get(zitem.status, "#94a3b8")
        track_str = (
            ", ".join(f"#{tid:02d}" for tid in zitem.active_track_ids)
            if zitem.active_track_ids
            else "None"
        )

        with cols[i]:
            card_html = f"""
            <div style="
                background-color: #1e293b;
                border: 1px solid #334155;
                border-top: 4px solid {badge_col};
                border-radius: 6px;
                padding: 14px;
                margin-bottom: 12px;
            ">
                <div style="font-weight: 700; font-size: 15px; margin-bottom: 2px;">{zitem.zone_name}</div>
                <div style="font-size: 11px; color: #94a3b8; margin-bottom: 8px;"><code>{zid}</code></div>
                <div style="display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 8px;">
                    <span style="font-size: 13px; color: #cbd5e1;">Occupancy:</span>
                    <span style="font-size: 22px; font-weight: 800; color: #f8fafc;">{zitem.occupancy_count}</span>
                </div>
                <div style="margin-bottom: 8px;">
                    <span style="
                        display: inline-block;
                        padding: 2px 8px;
                        border-radius: 4px;
                        font-size: 11px;
                        font-weight: 700;
                        background: rgba(255,255,255,0.08);
                        color: {badge_col};
                        border: 1px solid {badge_col};
                    ">{zitem.status}</span>
                </div>
                <div style="font-size: 12px; color: #94a3b8;">
                    <strong>Active Tracks:</strong> {track_str}
                </div>
            </div>
            """
            st.markdown(card_html, unsafe_allow_html=True)
