"""Security Audit Center & Subject Journey Ledger Component.

Provides complete, transparent, non-technical visibility into:
1. Which specific person (Track ID) entered which zone
2. Exact Entry Timestamp (HH:MM:SS & Video Time)
3. Exact Exit Timestamp (or 'Active Inside')
4. Total Dwell Duration spent inside the restricted/transit zone
5. Security compliance status (Loitering Breach vs Authorized Transit)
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
    """Render the Subject Journey Audit Ledger and Security Event Timeline.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    ctx.markdown(
        """
        <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 10px; margin-bottom: 8px;">
            <div>
                <span style="font-size: 18px; font-weight: 800; color: #f8fafc;">📋 Zone Entry / Exit & Dwell Audit Center</span>
                <div style="font-size: 12px; color: #94a3b8;">
                    Detailed chronological audit of every person who entered, exited, or dwelled inside monitored perimeter zones
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab_ledger, tab_events = ctx.tabs([
        "📊 Person Entry / Exit & Dwell Ledger",
        "📜 Raw Security Milestones Feed",
    ])

    # -------------------------------------------------------------------------
    # TAB 1: PERSON ENTRY / EXIT & DWELL AUDIT LEDGER
    # -------------------------------------------------------------------------
    with tab_ledger:
        journeys = state.subject_journeys

        if not journeys:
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
                    No zone entry or exit activity recorded in the current session.
                    Start camera surveillance to begin logging person journeys.
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            # Quick summary badges
            active_count = len(state.active_subject_sessions)
            restr_count = sum(1 for s in state.active_subject_sessions.values() if s.get("is_restricted"))
            breach_count = sum(1 for j in journeys if j.get("dwell_exceeded"))

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("👥 Total Zone Entries", len(journeys))
            c2.metric("🟢 Currently Inside", f"{active_count} persons")
            c3.metric("🚨 Inside Restricted Now", f"{restr_count} persons", delta="Requires Attention" if restr_count > 0 else "All Clear")
            c4.metric("⚠️ Dwell Violations", breach_count, delta="Loitering Logged" if breach_count > 0 else "Normal")

            # Quick Filter Controls
            col_f1, col_f2 = st.columns([1, 1])
            with col_f1:
                zone_filter = st.selectbox(
                    "Filter by Zone",
                    ["All Monitored Zones", "Restricted Zones Only", "Transit Zones Only"],
                    key="filter_zone_type",
                )
            with col_f2:
                status_filter = st.selectbox(
                    "Filter by Status",
                    ["All Records", "Active Inside Only", "Dwell Violations / Loitering Only", "Completed Exits Only"],
                    key="filter_status_type",
                )

            # Apply filters
            filtered_journeys = []
            for j in journeys:
                is_restr = j.get("is_restricted", False)
                is_active = j.get("active", False)
                is_violation = j.get("dwell_exceeded", False)

                if zone_filter == "Restricted Zones Only" and not is_restr:
                    continue
                if zone_filter == "Transit Zones Only" and is_restr:
                    continue

                if status_filter == "Active Inside Only" and not is_active:
                    continue
                if status_filter == "Dwell Violations / Loitering Only" and not is_violation:
                    continue
                if status_filter == "Completed Exits Only" and is_active:
                    continue

                filtered_journeys.append(j)

            st.caption(f"Displaying {len(filtered_journeys)} filtered person journey records (newest on top)")

            # Render Audit Table
            table_header = """
            <div style="overflow-x: auto; margin-top: 8px;">
            <table style="width: 100%; border-collapse: collapse; font-size: 13px; text-align: left; background: #0f172a; border-radius: 8px; overflow: hidden; border: 1px solid #334155;">
                <thead>
                    <tr style="background: #1e293b; color: #94a3b8; font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; border-bottom: 2px solid #334155;">
                        <th style="padding: 10px 14px;">Subject</th>
                        <th style="padding: 10px 14px;">Zone & Type</th>
                        <th style="padding: 10px 14px;">Entry Time</th>
                        <th style="padding: 10px 14px;">Exit Time</th>
                        <th style="padding: 10px 14px;">Dwell Time</th>
                        <th style="padding: 10px 14px;">Dwell Limit</th>
                        <th style="padding: 10px 14px;">Security Status</th>
                    </tr>
                </thead>
                <tbody>
            """

            table_rows = []
            for j in filtered_journeys[:30]:
                tid = j.get("track_id", 0)
                zname = j.get("zone_name", "Perimeter")
                is_restr = j.get("is_restricted", False)
                entry_clock = j.get("entry_clock", "-")
                entry_stream = j.get("entry_stream", "-")
                exit_clock = j.get("exit_clock", "-")
                exit_stream = j.get("exit_stream", "-")
                dwell_sec = j.get("dwell_seconds", 0.0)
                limit_sec = j.get("dwell_limit", 5.0)
                is_active = j.get("active", False)
                is_violation = j.get("dwell_exceeded", False)

                # Zone Badge
                if is_restr:
                    zone_html = (
                        f'<div>'
                        f'<strong style="color: #f8fafc;">{zname}</strong><br>'
                        f'<span style="display: inline-block; font-size: 10px; font-weight: 800; color: #ef4444; background: rgba(239, 68, 68, 0.15); border: 1px solid #ef4444; border-radius: 3px; padding: 1px 6px; margin-top: 2px;">🚨 RESTRICTED</span>'
                        f'</div>'
                    )
                else:
                    zone_html = (
                        f'<div>'
                        f'<strong style="color: #f8fafc;">{zname}</strong><br>'
                        f'<span style="display: inline-block; font-size: 10px; font-weight: 800; color: #10b981; background: rgba(16, 185, 129, 0.15); border: 1px solid #10b981; border-radius: 3px; padding: 1px 6px; margin-top: 2px;">🚶 TRANSIT</span>'
                        f'</div>'
                    )

                # Subject Badge
                subject_html = f'<strong style="color: #38bdf8; font-size: 14px;">👤 Person #{tid:02d}</strong>'

                # Entry Time
                entry_html = f'<div><strong>{entry_clock}</strong><br><span style="font-size: 10px; color: #64748b;">stream: {entry_stream}</span></div>'

                # Exit Time
                if is_active:
                    exit_html = '<span style="color: #22c55e; font-weight: 700; background: rgba(34, 197, 94, 0.1); padding: 2px 8px; border-radius: 4px; border: 1px solid #22c55e;">🟢 Active Inside</span>'
                else:
                    exit_html = f'<div><strong>{exit_clock}</strong><br><span style="font-size: 10px; color: #64748b;">stream: {exit_stream}</span></div>'

                # Dwell Time
                if is_violation:
                    dwell_col = "#ef4444"
                    dwell_tag = "⚠️ EXCEEDED"
                elif is_restr:
                    dwell_col = "#f59e0b"
                    dwell_tag = "Monitoring"
                else:
                    dwell_col = "#38bdf8"
                    dwell_tag = "OK"

                dwell_html = (
                    f'<div>'
                    f'<span style="font-size: 14px; font-weight: 800; color: {dwell_col};">{dwell_sec:.1f}s</span> '
                    f'<span style="font-size: 10px; color: {dwell_col}; font-weight: 700;">{dwell_tag}</span>'
                    f'</div>'
                )

                limit_html = f'<span style="color: #94a3b8; font-weight: 600;">{limit_sec:.0f}s</span>'

                # Status Badge
                if is_violation:
                    status_badge = '<span style="background: rgba(239, 68, 68, 0.2); color: #ef4444; border: 1px solid #ef4444; padding: 3px 8px; border-radius: 4px; font-weight: 800; font-size: 11px;">🔴 LOITERING BREACH</span>'
                elif is_active and is_restr:
                    status_badge = '<span style="background: rgba(245, 158, 11, 0.2); color: #f59e0b; border: 1px solid #f59e0b; padding: 3px 8px; border-radius: 4px; font-weight: 700; font-size: 11px;">⚠️ INSIDE RESTRICTED</span>'
                elif is_active:
                    status_badge = '<span style="background: rgba(56, 189, 248, 0.2); color: #38bdf8; border: 1px solid #38bdf8; padding: 3px 8px; border-radius: 4px; font-weight: 700; font-size: 11px;">🟢 IN TRANSIT</span>'
                else:
                    status_badge = '<span style="background: rgba(148, 163, 184, 0.1); color: #94a3b8; border: 1px solid #475569; padding: 3px 8px; border-radius: 4px; font-weight: 600; font-size: 11px;">✓ EXITED (NORMAL)</span>'

                row_html = (
                    f'<tr style="border-bottom: 1px solid #1e293b;">'
                    f'<td style="padding: 10px 14px;">{subject_html}</td>'
                    f'<td style="padding: 10px 14px;">{zone_html}</td>'
                    f'<td style="padding: 10px 14px;">{entry_html}</td>'
                    f'<td style="padding: 10px 14px;">{exit_html}</td>'
                    f'<td style="padding: 10px 14px;">{dwell_html}</td>'
                    f'<td style="padding: 10px 14px;">{limit_html}</td>'
                    f'<td style="padding: 10px 14px;">{status_badge}</td>'
                    f'</tr>'
                )
                table_rows.append(row_html)

            table_footer = "</tbody></table></div>"
            st.markdown(table_header + "".join(table_rows) + table_footer, unsafe_allow_html=True)

    # -------------------------------------------------------------------------
    # TAB 2: RAW SECURITY MILESTONES FEED
    # -------------------------------------------------------------------------
    with tab_events:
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
                    No security events recorded in the current session.
                </div>
                """,
                unsafe_allow_html=True,
            )
            return

        timeline_html = '<div style="display: flex; flex-direction: column; gap: 8px; margin-top: 8px;">'

        for ev in state.recent_events[:15]:
            etype = ev.get("event_type", "EVENT")
            sev = ev.get("severity", "LOW")
            zname = ev.get("zone", "Perimeter")
            ts = ev.get("timestamp", "-")
            msg = ev.get("message", "")
            tid = ev.get("track_id", "-")

            info = get_event_display_info(etype)
            sev_color = get_severity_color(sev)

            item_track = f' &nbsp;|&nbsp; <strong>Person {tid}</strong>' if tid != '-' else ''
            item_msg = f' &nbsp;|&nbsp; {msg}' if msg else ''

            timeline_html += (
                f'<div style="background: #1e293b; border-left: 4px solid {sev_color}; '
                f'border-top: 1px solid #334155; border-right: 1px solid #334155; border-bottom: 1px solid #334155; '
                f'border-radius: 6px; padding: 10px 14px; display: flex; justify-content: space-between; '
                f'align-items: center; flex-wrap: wrap; gap: 8px;">'
                f'<div style="display: flex; align-items: center; gap: 12px;">'
                f'<span style="font-size: 16px;">{info["icon"]}</span>'
                f'<div>'
                f'<div style="font-weight: 700; font-size: 14px; color: #f8fafc;">{info["title"]}</div>'
                f'<div style="font-size: 12px; color: #94a3b8; margin-top: 2px;">'
                f'📍 Zone: <strong style="color: #cbd5e1;">{zname}</strong>'
                f'{item_track}{item_msg}'
                f'</div>'
                f'</div>'
                f'</div>'
                f'<div style="text-align: right;">'
                f'<span style="background: rgba(255,255,255,0.06); color: {sev_color}; border: 1px solid {sev_color}; '
                f'padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 700;">{sev}</span>'
                f'<div style="font-size: 11px; color: #64748b; margin-top: 4px;">🕒 {ts}</div>'
                f'</div>'
                f'</div>'
            )

        timeline_html += "</div>"
        ctx.markdown(timeline_html, unsafe_allow_html=True)
