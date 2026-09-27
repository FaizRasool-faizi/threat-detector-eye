"""High-Level Security Summary Cards Component.

Renders four enterprise-grade operational summary cards for security personnel:
1. People Detected
2. Active Alerts
3. Occupied Zones
4. Security Status
"""

from typing import Any, Optional
import streamlit as st

from dashboard.services.dashboard_state import DashboardState


def render_summary_cards(
    state: DashboardState,
    container: Optional[Any] = None,
) -> None:
    """Render the four primary operational security cards.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    # 1. People Detected
    people_count = state.active_track_count

    # 2. Active Alerts
    unread_alerts = state.unread_notification_count
    total_active_alerts = len([a for a in state.current_alerts if not a.get("acknowledged", False)])
    active_alerts_count = max(unread_alerts, total_active_alerts)

    # 3. Occupied Zones
    occupied_zones_count = sum(
        1 for z in state.zone_status.values() if z.occupancy_count > 0
    )
    total_zones_count = len(state.zone_status) if state.zone_status else 2

    # 4. Security Status
    has_high_alert = any(
        a.get("severity") == "HIGH" and not a.get("acknowledged", False)
        for a in state.current_alerts
    )
    has_med_alert = any(
        a.get("severity") == "MEDIUM" and not a.get("acknowledged", False)
        for a in state.current_alerts
    )

    if has_high_alert:
        sec_status = "CRITICAL ALERT"
        sec_sub = "Immediate action required"
        sec_color = "#ef4444"
        sec_icon = "🔴"
    elif has_med_alert or active_alerts_count > 0:
        sec_status = "WARNING"
        sec_sub = "Attention required"
        sec_color = "#f59e0b"
        sec_icon = "🟠"
    elif not state.running:
        sec_status = "STANDBY"
        sec_sub = "Monitoring paused"
        sec_color = "#94a3b8"
        sec_icon = "⚪"
    else:
        sec_status = "PERIMETER SECURE"
        sec_sub = "All boundaries clear"
        sec_color = "#22c55e"
        sec_icon = "🟢"

    c1, c2, c3, c4 = ctx.columns(4)

    card_base_style = """
        background: #1e293b;
        border: 1px solid #334155;
        border-radius: 8px;
        padding: 16px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.15);
    """

    with c1:
        c1.markdown(
            f"""
            <div style="{card_base_style}; border-top: 4px solid #38bdf8;">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                    <span style="font-size: 13px; font-weight: 600; color: #94a3b8; text-transform: uppercase;">People Detected</span>
                    <span style="font-size: 20px;">👤</span>
                </div>
                <div style="font-size: 32px; font-weight: 800; color: #f8fafc; line-height: 1.1;">{people_count}</div>
                <div style="font-size: 12px; color: #64748b; margin-top: 6px;">
                    {'Active in camera view' if people_count > 0 else 'No persons in view'}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with c2:
        alert_border_col = "#ef4444" if active_alerts_count > 0 else "#64748b"
        alert_text_col = "#ef4444" if active_alerts_count > 0 else "#94a3b8"
        c2.markdown(
            f"""
            <div style="{card_base_style}; border-top: 4px solid {alert_border_col};">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                    <span style="font-size: 13px; font-weight: 600; color: #94a3b8; text-transform: uppercase;">Active Alerts</span>
                    <span style="font-size: 20px;">🚨</span>
                </div>
                <div style="font-size: 32px; font-weight: 800; color: {alert_text_col}; line-height: 1.1;">{active_alerts_count}</div>
                <div style="font-size: 12px; color: #64748b; margin-top: 6px;">
                    {'Unacknowledged alerts' if active_alerts_count > 0 else 'All alerts acknowledged'}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with c3:
        occ_border_col = "#f59e0b" if occupied_zones_count > 0 else "#22c55e"
        c3.markdown(
            f"""
            <div style="{card_base_style}; border-top: 4px solid {occ_border_col};">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                    <span style="font-size: 13px; font-weight: 600; color: #94a3b8; text-transform: uppercase;">Occupied Zones</span>
                    <span style="font-size: 20px;">📍</span>
                </div>
                <div style="font-size: 32px; font-weight: 800; color: #f8fafc; line-height: 1.1;">
                    {occupied_zones_count} <span style="font-size: 16px; color: #64748b; font-weight: 500;">/ {total_zones_count}</span>
                </div>
                <div style="font-size: 12px; color: #64748b; margin-top: 6px;">
                    {'Perimeter activity detected' if occupied_zones_count > 0 else 'All zones clear'}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with c4:
        c4.markdown(
            f"""
            <div style="{card_base_style}; border-top: 4px solid {sec_color};">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                    <span style="font-size: 13px; font-weight: 600; color: #94a3b8; text-transform: uppercase;">Security Status</span>
                    <span style="font-size: 20px;">{sec_icon}</span>
                </div>
                <div style="font-size: 20px; font-weight: 800; color: {sec_color}; line-height: 1.2; margin-top: 4px;">{sec_status}</div>
                <div style="font-size: 12px; color: #64748b; margin-top: 8px;">{sec_sub}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
