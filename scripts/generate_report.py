"""CLI Report Generation Script for Perimeter Situational Awareness Analytics.

Reads structured event logs, computes operational metrics via AnalyticsEngine,
and outputs JSON, HTML, and CSV reports.

Usage:
    python scripts/generate_report.py
    python scripts/generate_report.py --input logs/events.csv --format csv
"""

import argparse
import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.analytics.analytics_engine import AnalyticsEngine
from src.analytics.event_reader import EventLogReader
from src.analytics.report_generator import ReportGenerator
from src.utils.config_loader import load_settings, load_zones_config


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Perimeter Awareness Analytics Reports.")
    parser.add_argument(
        "--input",
        "-i",
        type=str,
        default=None,
        help="Path to input event log file (CSV or JSONL). If omitted, loaded from settings.",
    )
    parser.add_argument(
        "--format",
        "-f",
        type=str,
        choices=["auto", "csv", "jsonl"],
        default="auto",
        help="Input format (default: auto)",
    )
    parser.add_argument(
        "--output-json",
        type=str,
        default=None,
        help="Path to output JSON summary report.",
    )
    parser.add_argument(
        "--output-html",
        type=str,
        default=None,
        help="Path to output HTML visual report.",
    )
    parser.add_argument(
        "--export-csv",
        action="store_true",
        default=True,
        help="Also export zone and event summary CSVs.",
    )

    args = parser.parse_args()

    # 1. Load configurations
    settings = load_settings()
    zones_cfg = load_zones_config()
    analytics_cfg = settings.get("analytics", {})

    known_zones = [
        {"id": z["id"], "name": z.get("name", z["id"])}
        for z in zones_cfg.get("zones", [])
    ] if analytics_cfg.get("reporting", {}).get("include_empty_zones", True) else []

    timeline_interval = float(analytics_cfg.get("timeline", {}).get("interval_seconds", 2.0))

    # 2. Read event logs
    reader = EventLogReader.from_config(settings)
    records = reader.read(source=args.input, format_hint=None if args.format == "auto" else args.format)

    if reader.errors:
        print(f"[WARNING] {len(reader.errors)} reader issue(s) reported during parsing.")

    # 3. Run Analytics Engine
    engine = AnalyticsEngine(
        timeline_interval_seconds=timeline_interval,
        known_zones=known_zones,
    )
    analytics_result = engine.process(records)

    # 4. Generate Reports
    generator = ReportGenerator(settings)
    json_path = generator.generate_json(analytics_result, output_path=args.output_json)
    html_path = generator.generate_html(analytics_result, output_path=args.output_html)

    zone_csv_path, event_csv_path = None, None
    if args.export_csv:
        zone_csv_path, event_csv_path = generator.generate_csv_summaries(analytics_result)

    # 5. Print Summary
    gm = analytics_result.global_metrics
    perf = analytics_result.performance
    cons = analytics_result.consistency

    print("\n=== PERIMETER ANALYTICS ===")
    print(f"Events: {gm.total_events}")
    print(f"Alerts: {gm.total_alerts}")
    print(f"Snapshots: {gm.total_snapshots}")
    print(f"Unique Tracks: {gm.unique_track_ids}")
    print(f"Entries: {gm.total_entries}")
    print(f"Exits: {gm.total_exits}")
    print(f"Dwell Alerts: {gm.total_dwell_alerts}")
    print(f"Count Threshold Events: {gm.total_count_threshold_events}")
    print(f"\nPerformance: {perf.records_processed} records in {perf.processing_time_ms} ms ({perf.records_per_second} rec/s)")
    print(f"Consistency: {'PASSED' if cons.is_consistent else 'WARNING (' + str(len(cons.issues)) + ' issues)'}")

    print("\nReports:")
    print(f"- {json_path}")
    print(f"- {html_path}")
    if zone_csv_path and event_csv_path:
        print(f"- {zone_csv_path}")
        print(f"- {event_csv_path}")
    print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
