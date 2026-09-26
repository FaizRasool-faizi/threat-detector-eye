"""Event History Panel Component.

Displays chronological tabular log of recent perimeter transitions and alerts.
"""

from typing import Any, Optional
import streamlit as st

from dashboard.services.dashboard_state import DashboardState


def render_event_panel(state: DashboardState, container: Optional[Any] = None) -> None:
    """Render tabular history of recent events.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    ctx.subheader("Recent Event History")

    if not state.recent_events:
        ctx.caption("No events recorded in current session.")
        return

    # Prepare display columns
    display_rows = []
    for ev in state.recent_events[: state.max_recent_events]:
        display_rows.append({
            "Time": ev.get("timestamp", "-"),
            "Frame": ev.get("frame", 0),
            "Event Type": ev.get("event_type", "-"),
            "Severity": ev.get("severity", "-"),
            "Track": ev.get("track_id", "-"),
            "Zone": ev.get("zone", "-"),
            "Confidence": ev.get("confidence", "-"),
            "Alert": ev.get("alert", "NO"),
            "Snapshot": ev.get("snapshot", "NO"),
            "Message": ev.get("message", ""),
        })

    ctx.dataframe(
        display_rows,
        use_container_width=True,
        hide_index=True,
        height=260,
    )
