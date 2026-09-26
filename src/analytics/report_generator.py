"""Report Generator for Perimeter Awareness Analytics.

Produces structured JSON summaries, standalone responsive HTML reports,
and CSV exports from AnalyticsResult.
"""

import csv
import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union

from src.analytics.analytics_engine import AnalyticsResult
from src.utils.config_loader import get_project_root, load_settings


class ReportGenerator:
    """Generates JSON, HTML, and CSV reports from AnalyticsResult."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Initialize ReportGenerator with configuration."""
        if config is None:
            config = load_settings()

        analytics_cfg = config.get("analytics", {})
        output_cfg = analytics_cfg.get("output", {})
        root = get_project_root()

        self.json_output_path = root / output_cfg.get(
            "json", "outputs/reports/analytics_summary.json"
        )
        self.html_output_path = root / output_cfg.get(
            "html", "outputs/reports/analytics_report.html"
        )
        self.zone_csv_path = root / output_cfg.get(
            "zone_csv", "outputs/reports/zone_summary.csv"
        )
        self.event_csv_path = root / output_cfg.get(
            "event_csv", "outputs/reports/event_summary.csv"
        )

    def generate_json(
        self,
        analytics: AnalyticsResult,
        output_path: Optional[Union[str, Path]] = None,
    ) -> Path:
        """Serialize AnalyticsResult to JSON report file."""
        target = Path(output_path) if output_path else self.json_output_path
        if not target.is_absolute():
            target = get_project_root() / target

        target.parent.mkdir(parents=True, exist_ok=True)
        data = analytics.to_dict()

        with open(target, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

        return target

    def generate_csv_summaries(
        self,
        analytics: AnalyticsResult,
        zone_csv_path: Optional[Union[str, Path]] = None,
        event_csv_path: Optional[Union[str, Path]] = None,
    ) -> Tuple[Path, Path]:
        """Export zone and event summaries to CSV files."""
        root = get_project_root()
        z_target = Path(zone_csv_path) if zone_csv_path else self.zone_csv_path
        if not z_target.is_absolute():
            z_target = root / z_target

        e_target = Path(event_csv_path) if event_csv_path else self.event_csv_path
        if not e_target.is_absolute():
            e_target = root / e_target

        z_target.parent.mkdir(parents=True, exist_ok=True)
        e_target.parent.mkdir(parents=True, exist_ok=True)

        # 1. Zone Summary CSV
        with open(z_target, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "zone_id",
                "zone_name",
                "total_events",
                "entries",
                "exits",
                "dwell_alerts",
                "count_threshold_events",
                "unique_tracks",
                "average_dwell_duration",
                "maximum_dwell_duration",
                "alert_count",
                "snapshot_count",
            ])
            for zm in analytics.zone_metrics.values():
                writer.writerow([
                    zm.zone_id,
                    zm.zone_name,
                    zm.total_events,
                    zm.entries,
                    zm.exits,
                    zm.dwell_alerts,
                    zm.count_threshold_events,
                    zm.unique_tracks,
                    zm.average_dwell_duration if zm.average_dwell_duration is not None else "",
                    zm.maximum_dwell_duration if zm.maximum_dwell_duration is not None else "",
                    zm.alert_count,
                    zm.snapshot_count,
                ])

        # 2. Event Type Summary CSV
        with open(e_target, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "event_type",
                "count",
                "alert_count",
                "snapshot_count",
                "average_confidence",
            ])
            for em in analytics.event_type_metrics.values():
                writer.writerow([
                    em.event_type,
                    em.count,
                    em.alert_count,
                    em.snapshot_count,
                    em.average_confidence,
                ])

        return z_target, e_target

    def generate_html(
        self,
        analytics: AnalyticsResult,
        output_path: Optional[Union[str, Path]] = None,
    ) -> Path:
        """Generate human-readable standalone HTML report."""
        target = Path(output_path) if output_path else self.html_output_path
        if not target.is_absolute():
            target = get_project_root() / target

        target.parent.mkdir(parents=True, exist_ok=True)

        html_content = self._render_html(analytics)
        with open(target, "w", encoding="utf-8") as f:
            f.write(html_content)

        return target

    def _render_html(self, a: AnalyticsResult) -> str:
        """Build HTML string with embedded modern styles."""
        gm = a.global_metrics
        perf = a.performance
        dwell = a.dwell_analytics
        occ = a.occupancy_analytics
        time_a = a.time_analytics
        cons = a.consistency

        # Status badge for consistency
        consistency_badge = (
            '<span class="badge badge-success">&#10003; Data Consistent</span>'
            if cons.is_consistent
            else f'<span class="badge badge-danger">&#9888; {len(cons.issues)} Issues Detected</span>'
        )

        # Build Event Rows
        event_rows = ""
        for em in a.event_type_metrics.values():
            event_rows += f"""
            <tr>
              <td><code>{em.event_type}</code></td>
              <td><strong>{em.count}</strong></td>
              <td><span class="badge badge-warning">{em.alert_count}</span></td>
              <td>{em.snapshot_count}</td>
              <td>{em.average_confidence:.2%}</td>
            </tr>
            """

        # Build Severity Rows
        severity_rows = ""
        for sm in a.severity_metrics.values():
            badge_class = "badge-low" if sm.severity == "LOW" else ("badge-warning" if sm.severity == "MEDIUM" else "badge-danger")
            severity_rows += f"""
            <tr>
              <td><span class="badge {badge_class}">{sm.severity}</span></td>
              <td><strong>{sm.event_count}</strong></td>
              <td>{sm.alert_count}</td>
              <td>{sm.percentage:.1f}%</td>
            </tr>
            """

        # Build Zone Rows
        zone_rows = ""
        for zm in a.zone_metrics.values():
            avg_dw = f"{zm.average_dwell_duration}s" if zm.average_dwell_duration is not None else "&mdash;"
            max_dw = f"{zm.maximum_dwell_duration}s" if zm.maximum_dwell_duration is not None else "&mdash;"
            zone_rows += f"""
            <tr>
              <td>
                <strong>{zm.zone_name}</strong><br>
                <small class="text-muted">{zm.zone_id}</small>
              </td>
              <td><strong>{zm.total_events}</strong></td>
              <td>{zm.entries}</td>
              <td>{zm.exits}</td>
              <td>{zm.dwell_alerts}</td>
              <td>{zm.count_threshold_events}</td>
              <td>{zm.unique_tracks}</td>
              <td>{avg_dw}</td>
              <td>{max_dw}</td>
            </tr>
            """

        # Build Timeline Bars
        max_timeline_events = max([b.get("event_count", 0) for b in time_a.timeline], default=1)
        if max_timeline_events == 0:
            max_timeline_events = 1

        timeline_rows = ""
        for b in time_a.timeline:
            count = b.get("event_count", 0)
            alerts = b.get("alert_count", 0)
            snapshots = b.get("snapshot_count", 0)
            pct = int((count / max_timeline_events) * 100)
            timeline_rows += f"""
            <tr>
              <td style="width: 140px;"><code>{b.get('label', '')}</code></td>
              <td>
                <div class="bar-container">
                  <div class="bar-fill" style="width: {pct}%;"></div>
                </div>
              </td>
              <td style="width: 70px;"><strong>{count}</strong></td>
              <td style="width: 70px;"><span class="badge badge-warning">{alerts}</span></td>
              <td style="width: 70px;">{snapshots}</td>
            </tr>
            """

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Perimeter Awareness Analytics Report</title>
  <style>
    :root {{
      --bg: #0f172a;
      --card-bg: #1e293b;
      --border: #334155;
      --text: #f8fafc;
      --text-muted: #94a3b8;
      --accent: #38bdf8;
      --success: #22c55e;
      --warning: #f59e0b;
      --danger: #ef4444;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      padding: 30px;
    }}
    .container {{
      max-width: 1200px;
      margin: 0 auto;
    }}
    header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding-bottom: 24px;
      border-bottom: 1px solid var(--border);
      margin-bottom: 30px;
      flex-wrap: wrap;
      gap: 16px;
    }}
    h1 {{
      font-size: 26px;
      font-weight: 700;
      letter-spacing: -0.5px;
      color: #fff;
    }}
    .subtitle {{
      color: var(--text-muted);
      font-size: 14px;
      margin-top: 4px;
    }}
    .header-meta {{
      text-align: right;
      font-size: 13px;
      color: var(--text-muted);
    }}
    .card-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 16px;
      margin-bottom: 30px;
    }}
    .card {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 20px;
      transition: transform 0.15s ease;
    }}
    .card-label {{
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      color: var(--text-muted);
      font-weight: 600;
    }}
    .card-value {{
      font-size: 28px;
      font-weight: 700;
      color: #fff;
      margin-top: 8px;
    }}
    .section-title {{
      font-size: 18px;
      font-weight: 600;
      margin: 32px 0 16px 0;
      color: var(--accent);
      display: flex;
      align-items: center;
      gap: 8px;
    }}
    .panel {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 8px;
      overflow: hidden;
      margin-bottom: 24px;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      text-align: left;
      font-size: 14px;
    }}
    th {{
      background: #192237;
      padding: 12px 16px;
      font-weight: 600;
      color: var(--text-muted);
      border-bottom: 1px solid var(--border);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.5px;
    }}
    td {{
      padding: 12px 16px;
      border-bottom: 1px solid var(--border);
      color: var(--text);
    }}
    tr:last-child td {{
      border-bottom: none;
    }}
    code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 12px;
      background: rgba(255,255,255,0.06);
      padding: 2px 6px;
      border-radius: 4px;
      color: var(--accent);
    }}
    .badge {{
      display: inline-block;
      padding: 3px 8px;
      border-radius: 4px;
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
    }}
    .badge-success {{ background: rgba(34, 197, 94, 0.2); color: var(--success); border: 1px solid var(--success); }}
    .badge-warning {{ background: rgba(245, 158, 11, 0.2); color: var(--warning); border: 1px solid var(--warning); }}
    .badge-danger {{ background: rgba(239, 68, 68, 0.2); color: var(--danger); border: 1px solid var(--danger); }}
    .badge-low {{ background: rgba(56, 189, 248, 0.2); color: var(--accent); border: 1px solid var(--accent); }}
    .bar-container {{
      background: rgba(255, 255, 255, 0.08);
      height: 12px;
      border-radius: 6px;
      overflow: hidden;
      width: 100%;
    }}
    .bar-fill {{
      background: var(--accent);
      height: 100%;
      border-radius: 6px;
    }}
    .stats-two-col {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 20px;
    }}
    @media (max-width: 768px) {{
      .stats-two-col {{ grid-template-columns: 1fr; }}
      body {{ padding: 15px; }}
    }}
    .stat-row {{
      display: flex;
      justify-content: space-between;
      padding: 10px 16px;
      border-bottom: 1px solid var(--border);
    }}
    .stat-row:last-child {{ border-bottom: none; }}
    .privacy-notice {{
      margin-top: 40px;
      padding: 16px;
      background: rgba(56, 189, 248, 0.05);
      border: 1px solid rgba(56, 189, 248, 0.3);
      border-radius: 6px;
      font-size: 12px;
      color: var(--text-muted);
      line-height: 1.6;
    }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>PERIMETER AWARENESS ANALYTICS</h1>
        <div class="subtitle">Operational Perimeter Activity & Dwell Analytics Engine</div>
      </div>
      <div class="header-meta">
        <div>{consistency_badge}</div>
        <div style="margin-top: 6px;">Performance: <strong>{perf.records_processed}</strong> records in <strong>{perf.processing_time_ms} ms</strong> ({perf.records_per_second} rec/sec)</div>
      </div>
    </header>

    <!-- SYSTEM SUMMARY -->
    <div class="section-title">&#9670; SYSTEM SUMMARY</div>
    <div class="card-grid">
      <div class="card">
        <div class="card-label">Total Events</div>
        <div class="card-value">{gm.total_events}</div>
      </div>
      <div class="card">
        <div class="card-label">Alerts Triggered</div>
        <div class="card-value" style="color: var(--warning);">{gm.total_alerts}</div>
      </div>
      <div class="card">
        <div class="card-label">Snapshots Captured</div>
        <div class="card-value" style="color: var(--accent);">{gm.total_snapshots}</div>
      </div>
      <div class="card">
        <div class="card-label">Unique Track IDs</div>
        <div class="card-value">{gm.unique_track_ids}</div>
      </div>
      <div class="card">
        <div class="card-label">Zone Entries</div>
        <div class="card-value">{gm.total_entries}</div>
      </div>
      <div class="card">
        <div class="card-label">Zone Exits</div>
        <div class="card-value">{gm.total_exits}</div>
      </div>
    </div>

    <!-- EVENT & SEVERITY BREAKDOWNS -->
    <div class="stats-two-col">
      <div>
        <div class="section-title">&#9670; EVENT BREAKDOWN</div>
        <div class="panel">
          <table>
            <thead>
              <tr>
                <th>Event Type</th>
                <th>Count</th>
                <th>Alerts</th>
                <th>Snapshots</th>
                <th>Avg Conf</th>
              </tr>
            </thead>
            <tbody>
              {event_rows or '<tr><td colspan="5" style="text-align:center;">No events recorded</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>

      <div>
        <div class="section-title">&#9670; SEVERITY BREAKDOWN</div>
        <div class="panel">
          <table>
            <thead>
              <tr>
                <th>Severity</th>
                <th>Events</th>
                <th>Alerts</th>
                <th>Percentage</th>
              </tr>
            </thead>
            <tbody>
              {severity_rows or '<tr><td colspan="4" style="text-align:center;">No events recorded</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- ZONE ANALYTICS -->
    <div class="section-title">&#9670; ZONE ANALYTICS</div>
    <div class="panel">
      <table>
        <thead>
          <tr>
            <th>Zone</th>
            <th>Events</th>
            <th>Entries</th>
            <th>Exits</th>
            <th>Dwell Alerts</th>
            <th>Count Alerts</th>
            <th>Unique Tracks</th>
            <th>Avg Dwell</th>
            <th>Max Dwell</th>
          </tr>
        </thead>
        <tbody>
          {zone_rows or '<tr><td colspan="9" style="text-align:center;">No zone events recorded</td></tr>'}
        </tbody>
      </table>
    </div>

    <!-- DWELL & OCCUPANCY -->
    <div class="stats-two-col">
      <div>
        <div class="section-title">&#9670; DWELL ANALYTICS</div>
        <div class="panel">
          <div class="stat-row">
            <span>Average Dwell Duration</span>
            <strong>{f"{dwell.average_dwell_duration}s" if dwell.average_dwell_duration is not None else "&mdash;"}</strong>
          </div>
          <div class="stat-row">
            <span>Maximum Dwell Duration</span>
            <strong>{f"{dwell.maximum_dwell_duration}s" if dwell.maximum_dwell_duration is not None else "&mdash;"}</strong>
          </div>
          <div class="stat-row">
            <span>Minimum Dwell Duration</span>
            <strong>{f"{dwell.minimum_dwell_duration}s" if dwell.minimum_dwell_duration is not None else "&mdash;"}</strong>
          </div>
          <div class="stat-row">
            <span>Dwell Threshold Breaches</span>
            <strong style="color: var(--danger);">{dwell.dwell_threshold_events}</strong>
          </div>
        </div>
      </div>

      <div>
        <div class="section-title">&#9670; OCCUPANCY ANALYTICS</div>
        <div class="panel">
          <div class="stat-row">
            <span>Maximum Recorded Occupancy</span>
            <strong>{f"{occ.maximum_occupancy} occupants" if occ.maximum_occupancy is not None else "&mdash;"}</strong>
          </div>
          <div class="stat-row">
            <span>Average Recorded Occupancy</span>
            <strong>{f"{occ.average_occupancy:.1f} occupants" if occ.average_occupancy is not None else "&mdash;"}</strong>
          </div>
          <div class="stat-row">
            <span>Count Threshold Breaches</span>
            <strong style="color: var(--danger);">{occ.count_threshold_events}</strong>
          </div>
        </div>
      </div>
    </div>

    <!-- TIMELINE -->
    <div class="section-title">&#9670; ACTIVITY TIMELINE ({time_a.timestamp_mode.upper()} MODE)</div>
    <div class="panel">
      <table>
        <thead>
          <tr>
            <th>Time Window</th>
            <th>Activity Level</th>
            <th>Events</th>
            <th>Alerts</th>
            <th>Snapshots</th>
          </tr>
        </thead>
        <tbody>
          {timeline_rows or '<tr><td colspan="5" style="text-align:center;">No timeline data available</td></tr>'}
        </tbody>
      </table>
    </div>

    <!-- PRIVACY ASSURANCE -->
    <div class="privacy-notice">
      <strong>PRIVACY & COMPLIANCE ASSURANCE:</strong> This report is derived strictly from non-identifying perimeter telemetry.
      Track identifiers represent temporary frame-to-frame continuity tokens only. No facial recognition, biometric profiling, or identity matching
      is performed by this system.
    </div>
  </div>
</body>
</html>
"""
