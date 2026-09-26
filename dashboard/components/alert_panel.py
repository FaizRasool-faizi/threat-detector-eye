"""Active Alerts Panel Component.

Renders high-visibility alert cards with severity classification and spatial details.
"""

from typing import Any, Optional
import streamlit as st

from dashboard.services.dashboard_state import DashboardState


def render_alert_panel(state: DashboardState, container: Optional[Any] = None) -> None:
    """Render active alert cards list.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    ctx.subheader("Active Alerts")

    if not state.current_alerts:
        ctx.info("No active alerts. Perimeter secure.")
        return

    # Render each alert card
    for alert in state.current_alerts[:5]:
        sev = alert.get("severity", "LOW")
        etype = alert.get("event_type", "EVENT")
        zname = alert.get("zone_name", "Perimeter")
        tid = alert.get("track_id")
        tid_str = f"Track #{tid:02d}" if tid is not None else "Crowd / General"
        ts = alert.get("timestamp", 0.0)
        ts_str = f"{ts:.2f}s" if isinstance(ts, (int, float)) else str(ts)
        msg = alert.get("message", "")

        # Color border mapping
        color_map = {
            "HIGH": "#ef4444",
            "MEDIUM": "#f59e0b",
            "LOW": "#38bdf8",
        }
        border_col = color_map.get(sev, "#94a3b8")

        html_card = f"""
        <div style="
            border-left: 5px solid {border_col};
            background-color: #1e293b;
            padding: 10px 14px;
            margin-bottom: 8px;
            border-radius: 4px;
            color: #f8fafc;
        ">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
                <span style="font-weight: 700; font-size: 13px; color: {border_col};">{sev} ALERT</span>
                <span style="font-size: 12px; color: #94a3b8;">{ts_str}</span>
            </div>
            <div style="font-size: 13px; font-weight: 600; margin-bottom: 2px;">{msg}</div>
            <div style="font-size: 11px; color: #94a3b8;">Zone: {zname} | {tid_str} | <code>{etype}</code></div>
        </div>
        """
        ctx.markdown(html_card, unsafe_allow_html=True)
