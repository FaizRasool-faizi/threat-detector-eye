"""Security Operations Analytics & Trend Visualizer Component.

Consumes real structured event logs to compute operational perimeter metrics,
activity distributions, zone occupancy trends, and security summaries.
"""

from pathlib import Path
from typing import Any, Optional
import streamlit as st

from dashboard.services.dashboard_state import DashboardState
from dashboard.utils.event_display import get_event_display_info
from src.analytics.analytics_engine import AnalyticsEngine
from src.analytics.event_reader import EventLogReader
from src.utils.config_loader import get_project_root


def render_analytics_view(
    state: DashboardState,
    container: Optional[Any] = None,
) -> None:
    """Render the executive security analytics overview.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    ctx.subheader("📊 Operational Security Intelligence & Analytics")

    # Load real event records from logs/events.csv
    csv_path = get_project_root() / "logs" / "events.csv"
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        ctx.info("No historical security data recorded yet.")
        return

    try:
        reader = EventLogReader()
        records = reader.read_csv(csv_path)
    except Exception as exc:
        ctx.warning(f"Could not load historical log: {exc}")
        return

    if not records:
        ctx.info("No historical security data recorded yet.")
        return

    engine = AnalyticsEngine()
    res = engine.process(records)
    gm = res.global_metrics

    # KPI Summary Row
    k1, k2, k3, k4, k5, k6 = ctx.columns(6)

    with k1:
        st.metric("Total Events", gm.total_events)
    with k2:
        st.metric("Total Entries", gm.total_entries)
    with k3:
        st.metric("Total Exits", gm.total_exits)
    with k4:
        st.metric("Loitering Alerts", gm.total_dwell_alerts)
    with k5:
        st.metric("Crowd Alerts", gm.total_count_threshold_events)
    with k6:
        st.metric("Evidence Captures", gm.total_snapshots)

    st.markdown("---")

    col_charts1, col_charts2 = ctx.columns(2)

    # 1. Events by Severity Chart
    with col_charts1:
        st.write("##### Events by Severity")
        sev_items = res.severity_metrics.values() if isinstance(res.severity_metrics, dict) else res.severity_metrics
        sev_data = {s.severity: s.event_count for s in sev_items}
        if sev_data:
            st.bar_chart(sev_data)
        else:
            st.caption("No severity breakdown available.")

    # 2. Events by Translated Type
    with col_charts2:
        st.write("##### Activity Distribution by Event Type")
        type_items = res.event_type_metrics.values() if isinstance(res.event_type_metrics, dict) else res.event_type_metrics
        type_data = {}
        for etm in type_items:
            info = get_event_display_info(etm.event_type)
            clean_label = info["title"]
            type_data[clean_label] = etm.count

        if type_data:
            st.bar_chart(type_data)
        else:
            st.caption("No event type breakdown available.")

    # 3. Zone Breakdown Table
    st.markdown("---")
    st.write("##### Monitored Zone Activity Breakdown")
    zone_items = res.zone_metrics.values() if isinstance(res.zone_metrics, dict) else res.zone_metrics
    zone_rows = []
    for zm in zone_items:
        zone_rows.append({
            "Zone": zm.zone_name or zm.zone_id,
            "Total Events": zm.total_events,
            "Entries": zm.entries,
            "Exits": zm.exits,
            "Loitering Alerts": zm.dwell_alerts,
            "Crowd Alerts": zm.count_threshold_events,
        })

    if zone_rows:
        st.dataframe(zone_rows, use_container_width=True, hide_index=True)
