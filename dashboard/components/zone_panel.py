"""Zone Security Monitoring Panel Component.

Displays real-time occupancy, human-friendly status badges, perimeter security
classification (Restricted vs Transit), dwell policies, and active occupants with dwell timers.
"""

from typing import Any, Optional
import streamlit as st

from dashboard.services.dashboard_state import DashboardState


def render_zone_panel(
    state: DashboardState,
    container: Optional[Any] = None,
) -> None:
    """Render monitored security zone status cards with explicit security classification.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    ctx.markdown(
        """
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
            <div>
                <span style="font-size: 18px; font-weight: 800; color: #f8fafc;">📍 Monitored Zones & Security Classification</span>
                <div style="font-size: 12px; color: #94a3b8;">
                    Clear distinction between High Security Restricted zones and General Pedestrian Transit zones
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not state.zone_status:
        ctx.caption("No zone status available.")
        return

    cols = ctx.columns(len(state.zone_status))

    for i, (zid, zitem) in enumerate(state.zone_status.items()):
        occ = zitem.occupancy_count
        is_restricted = zitem.zone_type == "restricted" or "restricted" in zid.lower() or "restricted" in zitem.zone_name.lower()
        max_dwell = zitem.max_dwell_seconds
        max_occ = zitem.max_occupancy

        # Security classification styling
        if is_restricted:
            type_badge = "🚨 RESTRICTED ZONE — HIGH SECURITY"
            type_bg = "rgba(239, 68, 68, 0.15)"
            type_col = "#ef4444"
            type_border = "#ef4444"
            card_top_border = "#ef4444"
            rule_desc = f"⛔ Strict Access Control • Max Dwell: {max_dwell:.0f}s • Limit: {max_occ} Persons"
        else:
            type_badge = "🚶 TRANSIT PERIMETER — NORMAL"
            type_bg = "rgba(16, 185, 129, 0.15)"
            type_col = "#10b981"
            type_border = "#10b981"
            card_top_border = "#10b981"
            rule_desc = f"✅ Pedestrian Flow Corridor • Max Dwell: {max_dwell:.0f}s • Limit: {max_occ} Persons"

        # Occupancy status text
        if occ >= max_occ:
            status_text = "⚠️ CROWD CAPACITY BREACHED"
            status_col = "#ef4444"
            status_icon = "🔴"
        elif occ > 0:
            if is_restricted:
                status_text = f"⚠️ {occ} SUBJECT{'S' if occ != 1 else ''} IN RESTRICTED ZONE"
                status_col = "#f59e0b"
                status_icon = "🟠"
            else:
                status_text = f"ACTIVE ({occ} PERSON{'S' if occ != 1 else ''})"
                status_col = "#38bdf8"
                status_icon = "🔵"
        else:
            status_text = "ALL CLEAR — NO SUBJECTS"
            status_col = "#22c55e"
            status_icon = "🟢"

        # Active occupants dwell details
        occupants_html = ""
        if zitem.active_track_ids:
            occupants_chips = []
            for tid in zitem.active_track_ids:
                # Find live dwell from active sessions
                sess = state.active_subject_sessions.get((tid, zid))
                if sess:
                    dwell = sess.get("dwell_seconds", 0.0)
                    exceeded = sess.get("dwell_exceeded", False)
                    entry_t = sess.get("entry_clock", "-")
                else:
                    dwell = 0.0
                    exceeded = False
                    entry_t = "-"

                chip_col = "#ef4444" if exceeded else ("#f59e0b" if is_restricted else "#38bdf8")
                chip_status = "⚠️ LOITERING!" if exceeded else "OK"
                occupants_chips.append(
                    f'<div style="background: rgba(15, 23, 42, 0.8); border: 1px solid {chip_col}; '
                    f'border-radius: 6px; padding: 6px 10px; margin-bottom: 6px; font-size: 11px;">'
                    f'<div style="display: flex; justify-content: space-between; font-weight: 700; color: #f8fafc;">'
                    f'<span>👤 Person #{tid:02d}</span>'
                    f'<span style="color: {chip_col};">{chip_status}</span>'
                    f'</div>'
                    f'<div style="color: #94a3b8; margin-top: 3px; display: flex; justify-content: space-between;">'
                    f'<span>🕒 In at: <strong style="color: #e2e8f0;">{entry_t}</strong></span>'
                    f'<span>⏱️ Time: <strong style="color: {chip_col};">{dwell:.1f}s</strong> / {max_dwell:.0f}s</span>'
                    f'</div>'
                    f'</div>'
                )
            occupants_html = "".join(occupants_chips)
        else:
            occupants_html = (
                '<div style="font-size: 12px; color: #64748b; font-style: italic; padding: 6px 0;">'
                'Zero active occupants currently inside this perimeter zone.'
                '</div>'
            )

        with cols[i]:
            card_html = (
                f'<div style="background: #1e293b; border: 1px solid #334155; border-top: 4px solid {card_top_border}; '
                f'border-radius: 8px; padding: 14px 16px; margin-bottom: 12px; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.2);">'
                # Header & Type Badge
                f'<div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px;">'
                f'<div>'
                f'<div style="font-weight: 800; font-size: 16px; color: #f8fafc;">{zitem.zone_name}</div>'
                f'<div style="margin-top: 4px;">'
                f'<span style="display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 10px; '
                f'font-weight: 800; letter-spacing: 0.5px; background: {type_bg}; color: {type_col}; '
                f'border: 1px solid {type_border};">{type_badge}</span>'
                f'</div>'
                f'</div>'
                f'<span style="font-size: 20px;">{status_icon}</span>'
                f'</div>'
                # Policy Line
                f'<div style="font-size: 11px; color: #94a3b8; background: #0f172a; padding: 6px 8px; border-radius: 4px; margin: 8px 0;">'
                f'{rule_desc}'
                f'</div>'
                # Occupancy Counter
                f'<div style="display: flex; justify-content: space-between; align-items: baseline; margin: 10px 0;">'
                f'<span style="font-size: 12px; color: #94a3b8; font-weight: 700; text-transform: uppercase;">Current Occupancy:</span>'
                f'<span style="font-size: 24px; font-weight: 800; color: #f8fafc;">'
                f'{occ} <span style="font-size: 13px; font-weight: 500; color: #64748b;">/ {max_occ} max</span>'
                f'</span>'
                f'</div>'
                # Status pill
                f'<div style="margin-bottom: 12px;">'
                f'<span style="display: inline-block; padding: 3px 8px; border-radius: 4px; font-size: 11px; '
                f'font-weight: 700; background: rgba(255,255,255,0.06); color: {status_col}; '
                f'border: 1px solid {status_col};">{status_text}</span>'
                f'</div>'
                # Active Occupants Section
                f'<div style="border-top: 1px solid #334155; padding-top: 10px;">'
                f'<div style="font-size: 11px; font-weight: 700; color: #cbd5e1; text-transform: uppercase; margin-bottom: 6px;">'
                f'👥 Live Subjects Inside ({len(zitem.active_track_ids)}):'
                f'</div>'
                f'{occupants_html}'
                f'</div>'
                f'</div>'
            )
            st.markdown(card_html, unsafe_allow_html=True)
