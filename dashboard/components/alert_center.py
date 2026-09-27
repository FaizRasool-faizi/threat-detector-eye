"""Professional Security Alert Center Component.

Renders actionable, high-visibility security alert cards with clear human-readable
titles, zone locations, timestamps, snapshot previews, and lifecycle acknowledgement.
"""

from pathlib import Path
from typing import Any, Optional
import streamlit as st

from dashboard.services.dashboard_state import DashboardState
from dashboard.utils.event_display import (
    format_human_event_title,
    format_human_severity,
    get_event_display_info,
    get_severity_color,
)


def render_alert_center(
    state: DashboardState,
    container: Optional[Any] = None,
) -> None:
    """Render the Security Alert Center.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    c_title, c_action = ctx.columns([7, 3])
    with c_title:
        st.subheader("🚨 Security Alert Center")
    with c_action:
        if state.current_alerts and any(not a.get("acknowledged", False) for a in state.current_alerts):
            if st.button("✓ Acknowledge All", key="btn_ack_all_main", use_container_width=True):
                state.acknowledge_all()
                st.rerun()

    if not state.current_alerts:
        ctx.markdown(
            """
            <div style="
                background: #1e293b;
                border: 1px dashed #334155;
                border-radius: 8px;
                padding: 30px;
                text-align: center;
                color: #94a3b8;
            ">
                <div style="font-size: 32px; margin-bottom: 8px;">🛡️</div>
                <div style="font-size: 16px; font-weight: 700; color: #22c55e;">Perimeter Secure</div>
                <div style="font-size: 13px; color: #64748b; margin-top: 4px;">Zero active security alerts detected.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    # Render alerts
    for alert in state.current_alerts[:6]:
        alert_id = alert.get("id", f"alt_{alert.get('frame_idx', 0)}_{alert.get('event_type')}")
        etype = alert.get("event_type", "EVENT")
        sev = alert.get("severity", "LOW")
        zname = alert.get("zone_name", "Perimeter Boundary")
        ts_str = alert.get("time_str") or f"{alert.get('timestamp', 0):.2f}s"
        msg = alert.get("message", "")
        is_acked = alert.get("acknowledged", False)
        ack_time = alert.get("ack_time")
        snap_path = alert.get("snapshot_path")

        disp_info = get_event_display_info(etype)
        human_title = f"{disp_info['icon']} {disp_info['title']}"
        sev_color = get_severity_color(sev)
        human_sev = format_human_severity(sev)

        # Alert Card Container
        with ctx.container():
            card_bg = "#1e293b" if not is_acked else "#0f172a"
            border_opacity = "1" if not is_acked else "0.4"
            status_badge = (
                f'<span style="background: rgba(34, 197, 94, 0.15); color: #22c55e; border: 1px solid #22c55e; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 700;">✓ ACKNOWLEDGED {ack_time or ""}</span>'
                if is_acked
                else f'<span style="background: rgba(239, 68, 68, 0.15); color: #ef4444; border: 1px solid #ef4444; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 700;">⚠️ NEW ALERT</span>'
            )

            card_html = f"""
            <div style="
                background: {card_bg};
                border: 1px solid #334155;
                border-left: 5px solid {sev_color};
                opacity: {border_opacity};
                border-radius: 8px;
                padding: 14px 16px;
                margin-bottom: 12px;
                box-shadow: 0 2px 4px rgba(0,0,0,0.2);
            ">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                    <span style="font-weight: 700; font-size: 14px; color: {sev_color};">{human_sev}</span>
                    <div style="display: flex; gap: 8px; align-items: center;">
                        {status_badge}
                        <span style="font-size: 12px; color: #94a3b8;">🕒 {ts_str}</span>
                    </div>
                </div>
                <div style="font-size: 16px; font-weight: 700; color: #f8fafc; margin-bottom: 4px;">{human_title}</div>
                <div style="font-size: 13px; color: #cbd5e1; margin-bottom: 8px;">{msg or disp_info['description']}</div>
                <div style="font-size: 12px; color: #94a3b8;">
                    📍 <strong>Location:</strong> {zname}
                </div>
            </div>
            """
            st.markdown(card_html, unsafe_allow_html=True)

            # Actions row for this alert
            col_ack, col_snap = st.columns([1, 1])
            with col_ack:
                if not is_acked:
                    if st.button("Acknowledge", key=f"btn_ack_{alert_id}", use_container_width=True):
                        state.acknowledge_alert(alert_id)
                        st.rerun()

            with col_snap:
                if snap_path and Path(snap_path).exists():
                    with st.expander("📷 View Evidence"):
                        st.image(snap_path, caption=f"Evidence: {human_title} at {zname}", use_container_width=True)
