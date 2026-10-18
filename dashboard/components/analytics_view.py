"""Tactical Security Operations Analytics & Vulnerability Intelligence Component.

Delivers actionable perimeter defense intelligence, including:
- Composite Facility Defense Health Index (0-100)
- Perimeter sector vulnerability heatmaps & risk scoring
- 24-hour temporal breach distribution and nocturnal vulnerability windows
- Security guard dispatch latency percentiles and SLA compliance
- False-alarm causal taxonomy and sensor noise reduction diagnostics
- Multi-class intruder classification distribution
- One-click executive CSV and JSON report downloads
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional
import streamlit as st

from dashboard.services.dashboard_state import DashboardState
from src.analytics.vulnerability_analytics import VulnerabilityAnalyticsEngine
from src.storage.db_manager import DatabaseManager


def render_analytics_view(
    state: DashboardState,
    container: Optional[Any] = None,
) -> None:
    """Render the executive tactical security analytics and vulnerability intelligence dashboard.

    Args:
        state: Current DashboardState instance.
        container: Optional Streamlit container or placeholder.
    """
    ctx = container or st

    ctx.markdown("### 📊 Tactical Perimeter Defense Analytics & Vulnerability Intelligence")
    ctx.caption("Real-time behavioral threat analytics, sector vulnerability rankings, and guard dispatch performance telemetry.")

    # Initialize Tactical Analytics Engine with current SQLite WAL database
    engine = VulnerabilityAnalyticsEngine()
    report = engine.generate_tactical_summary()

    # 1. Executive Tactical KPI Bar
    k1, k2, k3, k4, k5, k6 = ctx.columns(6)

    with k1:
        score = report.facility_defense_index
        color = "🟢" if score >= 80 else ("🟡" if score >= 50 else "🔴")
        ctx.metric("Defense Index", f"{score:.1f} / 100", delta=f"{color} Status")

    with k2:
        ctx.metric("Total Breaches", report.total_incidents)

    with k3:
        ctx.metric("Active Threats", report.active_threats)

    with k4:
        ctx.metric("Critical (P0)", report.critical_p0_count)

    with k5:
        mean_lat = report.guard_performance.mean_dispatch_latency_seconds
        ctx.metric("Guard Dispatch Latency", f"{mean_lat:.1f}s", delta="Target: <120s")

    with k6:
        fa_rate = report.false_alarm_reduction.false_alarm_rate_pct
        ctx.metric("False Alarm Rate", f"{fa_rate:.1f}%")

    ctx.markdown("---")

    # 2. Tactical Recommendations & Top Vulnerability Alert Box
    if report.top_vulnerable_sectors and report.top_vulnerable_sectors[0].risk_score > 0:
        top_s = report.top_vulnerable_sectors[0]
        ctx.error(
            f"🚨 **PRIORITY DEFENSE ADVISORY — SECTOR VULNERABILITY ALERT**\n\n"
            f"**{top_s.sector_name}** is currently ranked as highest risk with a vulnerability score of **{top_s.risk_score}/100** ({top_s.risk_level}). "
            f"Detected breaches: {top_s.total_breaches} ({top_s.p0_count} P0 Critical). Unresolved intrusions: {top_s.unresolved_count}."
        )

    with ctx.expander("🛡️ Commander's Tactical Directives & Mitigation Recommendations", expanded=True):
        for rec in report.tactical_recommendations:
            ctx.markdown(f"- {rec}")

    ctx.markdown("---")

    # 3. Two-Column Analytics Layout: Sector Heatmap + 24H Temporal Profile
    col_sec, col_temp = ctx.columns([6, 6])

    with col_sec:
        ctx.markdown("#### 🗺️ Perimeter Sector Vulnerability Matrix")
        ctx.caption("Ranked by composite threat severity, frequency, and unresolved intrusions.")

        sector_rows = []
        chart_scores = {}
        for s in report.all_sectors:
            chart_scores[s.sector_name.split("(")[0].strip()] = s.risk_score
            sector_rows.append({
                "Sector": s.sector_name,
                "Camera": s.primary_camera_id,
                "Breaches": s.total_breaches,
                "P0": s.p0_count,
                "P1": s.p1_count,
                "P2": s.p2_count,
                "Unresolved": s.unresolved_count,
                "Risk Score": f"{s.risk_score:.1f}",
                "Status": s.risk_level,
            })

        if chart_scores:
            ctx.bar_chart(chart_scores)

        if sector_rows:
            ctx.dataframe(sector_rows, use_container_width=True, hide_index=True)

    with col_temp:
        ctx.markdown("#### ⏱️ 24-Hour Temporal Threat Profile")
        ctx.caption(f"Peak Activity Window: **{report.temporal_summary.peak_window_label}**")

        hourly_data = {
            f"{h:02d}:00": report.temporal_summary.hourly_counts[h]
            for h in range(24)
        }
        ctx.bar_chart(hourly_data)

        # Nocturnal vs Diurnal metrics
        sub1, sub2, sub3 = ctx.columns(3)
        with sub1:
            ctx.metric("Nocturnal (20h-06h)", report.temporal_summary.nocturnal_breaches)
        with sub2:
            ctx.metric("Diurnal (06h-20h)", report.temporal_summary.diurnal_breaches)
        with sub3:
            ctx.metric("Nighttime Ratio", f"{report.temporal_summary.nocturnal_ratio_pct:.1f}%")

    ctx.markdown("---")

    # 4. Guard Response SLA & False Alarm Reduction Row
    col_guard, col_fa = ctx.columns([6, 6])

    with col_guard:
        ctx.markdown("#### 👮 Guard Patrol Dispatch & SLA Compliance")
        ctx.caption("Operational speed from AI detection to on-site physical security deployment.")

        gp = report.guard_performance
        g1, g2, g3 = ctx.columns(3)
        with g1:
            ctx.metric("Total Dispatches", gp.total_dispatches)
        with g2:
            ctx.metric("Median Dispatch", f"{gp.median_dispatch_latency_seconds:.1f}s")
        with g3:
            ctx.metric("95th Percentile", f"{gp.p95_dispatch_latency_seconds:.1f}s")

        g4, g5 = ctx.columns(2)
        with g4:
            ctx.metric("SLA Compliance (<120s)", f"{gp.sla_compliance_rate_pct:.1f}%")
        with g5:
            ctx.metric("Active Patrols", gp.active_dispatches)

    with col_fa:
        ctx.markdown("#### 🎯 False-Alarm Reduction & Sensor Noise Diagnostics")
        ctx.caption("Taxonomy breakdown of benign alarm triggers and noisy camera identification.")

        taxonomy = report.false_alarm_reduction.taxonomy_breakdown
        cleaned_tax = {k.replace("_", " ").title(): v for k, v in taxonomy.items() if v > 0}
        if cleaned_tax:
            ctx.bar_chart(cleaned_tax)
        else:
            ctx.info("No false alarms recorded. Sensor false-alarm taxonomy is pristine.")

        if report.false_alarm_reduction.noisy_cameras:
            ctx.markdown("##### ⚠️ Cameras Requiring Sensitivity Calibration")
            noisy_rows = []
            for nc in report.false_alarm_reduction.noisy_cameras:
                noisy_rows.append({
                    "Camera ID": nc["camera_id"],
                    "Alarms": nc["total_alarms"],
                    "False Count": nc["false_alarms"],
                    "False Rate": f"{nc['false_alarm_rate_pct']:.1f}%",
                    "Primary Cause": nc["primary_cause"],
                    "Action": nc["recommendation"],
                })
            ctx.dataframe(noisy_rows, use_container_width=True, hide_index=True)

    ctx.markdown("---")

    # 5. Target Classification & Report Downloads
    col_targets, col_export = ctx.columns([6, 6])

    with col_targets:
        ctx.markdown("#### 🎯 Intruder Classification Breakdown")
        ctx.caption("Distribution of detected subjects across physical security classifications.")

        cls_data = {
            k.replace("_", " ").title(): v
            for k, v in report.target_classification.breakdown.items()
        }
        ctx.bar_chart(cls_data)

    with col_export:
        ctx.markdown("#### 📑 Executive Intelligence Report Export")
        ctx.caption("Export high-fidelity reports for physical security audit boards and executive leadership.")

        csv_str = engine.export_csv()
        json_str = json.dumps(engine.export_json(), indent=2)

        ctx.download_button(
            label="📥 Download Tactical Intelligence Report (CSV)",
            data=csv_str,
            file_name="tactical_perimeter_analytics.csv",
            mime="text/csv",
            use_container_width=True,
        )

        ctx.download_button(
            label="📥 Download Tactical Intelligence Report (JSON)",
            data=json_str,
            file_name="tactical_perimeter_analytics.json",
            mime="application/json",
            use_container_width=True,
        )
