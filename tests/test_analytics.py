"""Unit and Integration Tests for Perimeter Analytics and Reporting Engine.

Covers:
- Empty datasets, single events, multi-events, multi-zones
- Severity, alert, snapshot, track ID aggregations
- Dwell and occupancy statistics
- Numeric vs. ISO timestamp handling
- Missing optional fields and malformed line fault tolerance
- CSV and JSONL event log reading
- JSON and HTML report generation
- Integration verification on CSV and JSON files produced by EventLogger
"""

import json
from pathlib import Path
import tempfile
import pytest

from src.analytics.analytics_engine import (
    AnalyticsEngine,
    AnalyticsResult,
    GlobalMetrics,
)
from src.analytics.event_reader import EventLogReader, EventRecord
from src.analytics.report_generator import ReportGenerator
from src.events.event_engine import PerimeterEvent
from src.logging.event_logger import EventLogger


# ---------------------------------------------------------------------------
# Unit Tests
# ---------------------------------------------------------------------------


def test_empty_event_dataset():
    """1. Empty event dataset yields zeroed metrics and consistent report."""
    engine = AnalyticsEngine()
    result = engine.process([])

    assert result.global_metrics.total_events == 0
    assert result.global_metrics.unique_track_ids == 0
    assert result.global_metrics.total_alerts == 0
    assert result.global_metrics.total_snapshots == 0
    assert result.global_metrics.total_entries == 0
    assert result.global_metrics.total_exits == 0
    assert len(result.event_type_metrics) == 0
    assert result.dwell_analytics.average_dwell_duration is None
    assert result.occupancy_analytics.maximum_occupancy is None
    assert result.consistency.is_consistent is True
    assert result.time_analytics.timestamp_mode == "empty"


def test_single_event():
    """2. Single event produces precise metric calculations."""
    record = EventRecord(
        timestamp=1.5,
        frame_index=15,
        event_type="OBJECT_ENTERED_ZONE",
        severity="MEDIUM",
        track_id=10,
        object_class="person",
        confidence=0.85,
        zone_id="zone_test",
        zone_name="Test Zone",
        alert_triggered=True,
        snapshot_requested=True,
    )
    engine = AnalyticsEngine()
    result = engine.process([record])

    assert result.global_metrics.total_events == 1
    assert result.global_metrics.unique_track_ids == 1
    assert result.global_metrics.total_alerts == 1
    assert result.global_metrics.total_snapshots == 1
    assert result.global_metrics.total_entries == 1
    assert "OBJECT_ENTERED_ZONE" in result.event_type_metrics
    assert result.event_type_metrics["OBJECT_ENTERED_ZONE"].count == 1
    assert result.event_type_metrics["OBJECT_ENTERED_ZONE"].average_confidence == 0.85
    assert result.severity_metrics["MEDIUM"].event_count == 1
    assert result.severity_metrics["MEDIUM"].percentage == 100.0
    assert "zone_test" in result.zone_metrics
    assert result.zone_metrics["zone_test"].entries == 1
    assert result.consistency.is_consistent is True


def test_multiple_event_types():
    """3. Multiple event types are individually and globally aggregated."""
    records = [
        EventRecord(timestamp=1.0, frame_index=10, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=1, alert_triggered=True),
        EventRecord(timestamp=2.0, frame_index=20, event_type="OBJECT_PRESENT_TOO_LONG", severity="HIGH", track_id=1, alert_triggered=True, dwell_duration_seconds=5.0),
        EventRecord(timestamp=3.0, frame_index=30, event_type="OBJECT_LEFT_ZONE", severity="LOW", track_id=1, alert_triggered=False, dwell_duration_seconds=6.0),
        EventRecord(timestamp=4.0, frame_index=40, event_type="OBJECT_COUNT_THRESHOLD", severity="HIGH", track_id=None, alert_triggered=True, occupancy_count=4),
    ]
    engine = AnalyticsEngine()
    result = engine.process(records)

    assert result.global_metrics.total_events == 4
    assert result.global_metrics.total_entries == 1
    assert result.global_metrics.total_exits == 1
    assert result.global_metrics.total_dwell_alerts == 1
    assert result.global_metrics.total_count_threshold_events == 1
    assert len(result.event_type_metrics) == 4
    assert result.consistency.is_consistent is True


def test_multiple_zones():
    """4. Events spanning multiple zones compute distinct zone activity metrics."""
    records = [
        EventRecord(timestamp=1.0, frame_index=10, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=1, zone_id="zone_a", zone_name="Zone A", alert_triggered=True),
        EventRecord(timestamp=1.5, frame_index=15, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=2, zone_id="zone_b", zone_name="Zone B", alert_triggered=True),
        EventRecord(timestamp=2.0, frame_index=20, event_type="OBJECT_LEFT_ZONE", severity="LOW", track_id=1, zone_id="zone_a", zone_name="Zone A", dwell_duration_seconds=3.0),
    ]
    engine = AnalyticsEngine()
    result = engine.process(records)

    assert "zone_a" in result.zone_metrics
    assert "zone_b" in result.zone_metrics
    assert result.zone_metrics["zone_a"].total_events == 2
    assert result.zone_metrics["zone_a"].entries == 1
    assert result.zone_metrics["zone_a"].exits == 1
    assert result.zone_metrics["zone_a"].unique_tracks == 1
    assert result.zone_metrics["zone_b"].total_events == 1
    assert result.zone_metrics["zone_b"].entries == 1
    assert result.consistency.is_consistent is True


def test_severity_aggregation():
    """5. Severity breakdown calculates event counts, alerts, and percentages accurately."""
    records = [
        EventRecord(timestamp=1.0, frame_index=10, event_type="OBJECT_LEFT_ZONE", severity="LOW", track_id=1, alert_triggered=False),
        EventRecord(timestamp=2.0, frame_index=20, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=2, alert_triggered=True),
        EventRecord(timestamp=3.0, frame_index=30, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=3, alert_triggered=True),
        EventRecord(timestamp=4.0, frame_index=40, event_type="OBJECT_COUNT_THRESHOLD", severity="HIGH", track_id=None, alert_triggered=True),
    ]
    engine = AnalyticsEngine()
    result = engine.process(records)

    assert result.severity_metrics["LOW"].event_count == 1
    assert result.severity_metrics["LOW"].percentage == 25.0
    assert result.severity_metrics["MEDIUM"].event_count == 2
    assert result.severity_metrics["MEDIUM"].percentage == 50.0
    assert result.severity_metrics["HIGH"].event_count == 1
    assert result.severity_metrics["HIGH"].percentage == 25.0
    assert result.consistency.is_consistent is True


def test_alert_aggregation():
    """6. Alerts aggregated globally and by type correctly."""
    records = [
        EventRecord(timestamp=1.0, frame_index=10, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=1, alert_triggered=True),
        EventRecord(timestamp=2.0, frame_index=20, event_type="OBJECT_LEFT_ZONE", severity="LOW", track_id=1, alert_triggered=False),
        EventRecord(timestamp=3.0, frame_index=30, event_type="OBJECT_PRESENT_TOO_LONG", severity="HIGH", track_id=1, alert_triggered=True),
    ]
    engine = AnalyticsEngine()
    result = engine.process(records)

    assert result.global_metrics.total_alerts == 2
    assert result.event_type_metrics["OBJECT_ENTERED_ZONE"].alert_count == 1
    assert result.event_type_metrics["OBJECT_LEFT_ZONE"].alert_count == 0
    assert result.event_type_metrics["OBJECT_PRESENT_TOO_LONG"].alert_count == 1


def test_snapshot_aggregation():
    """7. Snapshot requests aggregated accurately."""
    records = [
        EventRecord(timestamp=1.0, frame_index=10, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=1, snapshot_requested=True),
        EventRecord(timestamp=2.0, frame_index=20, event_type="OBJECT_LEFT_ZONE", severity="LOW", track_id=1, snapshot_requested=False),
    ]
    engine = AnalyticsEngine()
    result = engine.process(records)

    assert result.global_metrics.total_snapshots == 1
    assert result.event_type_metrics["OBJECT_ENTERED_ZONE"].snapshot_count == 1
    assert result.event_type_metrics["OBJECT_LEFT_ZONE"].snapshot_count == 0


def test_unique_track_calculation():
    """8. Unique track IDs exclude non-tracked and count distinct track numbers."""
    records = [
        EventRecord(timestamp=1.0, frame_index=10, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=1),
        EventRecord(timestamp=2.0, frame_index=20, event_type="OBJECT_PRESENT_TOO_LONG", severity="HIGH", track_id=1),
        EventRecord(timestamp=3.0, frame_index=30, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=2),
        EventRecord(timestamp=4.0, frame_index=40, event_type="OBJECT_COUNT_THRESHOLD", severity="HIGH", track_id=None),  # crowd
    ]
    engine = AnalyticsEngine()
    result = engine.process(records)

    assert result.global_metrics.unique_track_ids == 2


def test_dwell_calculations():
    """9. Dwell min, max, average, and breach counts are calculated accurately."""
    records = [
        EventRecord(timestamp=1.0, frame_index=10, event_type="OBJECT_LEFT_ZONE", severity="LOW", track_id=1, dwell_duration_seconds=2.0),
        EventRecord(timestamp=2.0, frame_index=20, event_type="OBJECT_PRESENT_TOO_LONG", severity="HIGH", track_id=2, dwell_duration_seconds=5.0),
        EventRecord(timestamp=3.0, frame_index=30, event_type="OBJECT_LEFT_ZONE", severity="LOW", track_id=2, dwell_duration_seconds=8.0),
    ]
    engine = AnalyticsEngine()
    result = engine.process(records)

    assert result.dwell_analytics.minimum_dwell_duration == 2.0
    assert result.dwell_analytics.maximum_dwell_duration == 8.0
    assert result.dwell_analytics.average_dwell_duration == 5.0
    assert result.dwell_analytics.dwell_threshold_events == 1


def test_occupancy_calculations():
    """10. Maximum and average occupancy statistics computed from count events."""
    records = [
        EventRecord(timestamp=1.0, frame_index=10, event_type="OBJECT_COUNT_THRESHOLD", severity="HIGH", track_id=None, occupancy_count=3),
        EventRecord(timestamp=2.0, frame_index=20, event_type="OBJECT_COUNT_THRESHOLD", severity="HIGH", track_id=None, occupancy_count=5),
    ]
    engine = AnalyticsEngine()
    result = engine.process(records)

    assert result.occupancy_analytics.maximum_occupancy == 5
    assert result.occupancy_analytics.average_occupancy == 4.0
    assert result.occupancy_analytics.count_threshold_events == 2


def test_numeric_video_timestamp_handling():
    """11. Numeric stream timestamps are correctly identified and window-binned."""
    records = [
        EventRecord(timestamp=0.5, frame_index=5, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=1),
        EventRecord(timestamp=1.8, frame_index=18, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=2),
        EventRecord(timestamp=3.2, frame_index=32, event_type="OBJECT_LEFT_ZONE", severity="LOW", track_id=1),
    ]
    engine = AnalyticsEngine(timeline_interval_seconds=2.0)
    result = engine.process(records)

    assert result.time_analytics.timestamp_mode == "numeric"
    assert len(result.time_analytics.timeline) >= 2
    # Bin 0.0 - 2.0 should have 2 events
    assert result.time_analytics.timeline[0]["event_count"] == 2
    # Bin 2.0 - 4.0 should have 1 event
    assert result.time_analytics.timeline[1]["event_count"] == 1


def test_iso_timestamp_handling():
    """12. ISO-8601 timestamps are parsed into hourly/minute calendar buckets."""
    records = [
        EventRecord(timestamp="2026-09-26T08:15:00Z", frame_index=1, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=1),
        EventRecord(timestamp="2026-09-26T08:15:30Z", frame_index=30, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=2),
        EventRecord(timestamp="2026-09-26T09:05:00Z", frame_index=1500, event_type="OBJECT_LEFT_ZONE", severity="LOW", track_id=1),
    ]
    engine = AnalyticsEngine()
    result = engine.process(records)

    assert result.time_analytics.timestamp_mode == "iso"
    assert "2026-09-26 08:00" in result.time_analytics.events_by_hour
    assert result.time_analytics.events_by_hour["2026-09-26 08:00"] == 2
    assert result.time_analytics.events_by_hour["2026-09-26 09:00"] == 1


def test_missing_optional_fields():
    """13. Missing optional fields (e.g. dwell, occupancy, snapshot) use safe defaults."""
    raw_dict = {
        "timestamp": 2.5,
        "frame_index": 25,
        "event_type": "OBJECT_ENTERED_ZONE",
        "severity": "MEDIUM",
        # track_id omitted/None
        # dwell_duration_seconds omitted
        # occupancy_count omitted
    }
    reader = EventLogReader()
    record = reader._parse_dict(raw_dict, line_idx=1, source_fmt="dict")

    assert record is not None
    assert record.track_id is None
    assert record.dwell_duration_seconds is None
    assert record.occupancy_count is None
    assert record.snapshot_path is None
    assert record.alert_triggered is False


def test_malformed_record_handling():
    """14. Malformed records missing mandatory fields are reported cleanly without crashing."""
    reader = EventLogReader()
    # Missing required 'event_type'
    record1 = reader._parse_dict({"frame_index": 1, "severity": "LOW"}, line_idx=1, source_fmt="csv")
    assert record1 is None
    assert len(reader.errors) == 1
    assert "Missing required field" in reader.errors[0]

    # Non-numeric frame_index
    record2 = reader._parse_dict({"frame_index": "not_an_int", "event_type": "TEST", "severity": "LOW"}, line_idx=2, source_fmt="csv")
    assert record2 is None
    assert len(reader.errors) == 2


def test_csv_reader(tmp_path: Path):
    """15. CSV reader parses structured tabular records into typed EventRecord objects."""
    csv_file = tmp_path / "test_events.csv"
    csv_file.write_text(
        "timestamp,frame_index,event_type,severity,track_id,object_class,confidence,zone_id,zone_name,dwell_duration_seconds,occupancy_count,alert_triggered,snapshot_requested,snapshot_path,message\n"
        "1.2,12,OBJECT_ENTERED_ZONE,MEDIUM,5,person,0.85,zone_1,Main Gate,,,True,True,path/to/snap.jpg,Entered gate\n"
        "2.4,24,OBJECT_LEFT_ZONE,LOW,5,person,0.88,zone_1,Main Gate,1.2,,False,False,,Left gate\n",
        encoding="utf-8",
    )
    reader = EventLogReader(csv_path=csv_file)
    records = reader.read_csv()

    assert len(records) == 2
    assert records[0].frame_index == 12
    assert records[0].track_id == 5
    assert records[0].alert_triggered is True
    assert records[0].snapshot_requested is True
    assert records[1].dwell_duration_seconds == 1.2
    assert records[1].alert_triggered is False


def test_jsonl_reader(tmp_path: Path):
    """16. JSONL reader handles newline-delimited JSON and gracefully skips blank lines."""
    jsonl_file = tmp_path / "test_events.json"
    content = (
        '{"timestamp": 0.5, "frame_index": 5, "event_type": "OBJECT_ENTERED_ZONE", "severity": "MEDIUM", "track_id": 1, "alert_triggered": true}\n'
        '\n'  # Blank line
        '{"timestamp": 1.5, "frame_index": 15, "event_type": "OBJECT_LEFT_ZONE", "severity": "LOW", "track_id": 1, "dwell_duration_seconds": 1.0, "alert_triggered": false}\n'
        '   \n'  # Whitespace line
    )
    jsonl_file.write_text(content, encoding="utf-8")

    reader = EventLogReader(jsonl_path=jsonl_file)
    records = reader.read_jsonl()

    assert len(records) == 2
    assert records[0].track_id == 1
    assert records[0].alert_triggered is True
    assert records[1].dwell_duration_seconds == 1.0


def test_html_report_generation(tmp_path: Path):
    """17. HTML report is generated with all expected visual sections."""
    records = [
        EventRecord(timestamp=1.0, frame_index=10, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=1, zone_id="z1", zone_name="Zone 1", alert_triggered=True),
        EventRecord(timestamp=2.0, frame_index=20, event_type="OBJECT_LEFT_ZONE", severity="LOW", track_id=1, zone_id="z1", zone_name="Zone 1", dwell_duration_seconds=4.0),
    ]
    engine = AnalyticsEngine()
    result = engine.process(records)

    generator = ReportGenerator()
    html_target = tmp_path / "report.html"
    out_path = generator.generate_html(result, output_path=html_target)

    assert out_path.exists()
    content = out_path.read_text(encoding="utf-8")
    assert "PERIMETER AWARENESS ANALYTICS" in content
    assert "SYSTEM SUMMARY" in content
    assert "EVENT BREAKDOWN" in content
    assert "SEVERITY BREAKDOWN" in content
    assert "ZONE ANALYTICS" in content
    assert "DWELL ANALYTICS" in content
    assert "OCCUPANCY ANALYTICS" in content
    assert "ACTIVITY TIMELINE" in content
    assert "PRIVACY & COMPLIANCE ASSURANCE" in content


def test_json_report_generation(tmp_path: Path):
    """18. JSON summary report is valid and round-trips correctly."""
    records = [
        EventRecord(timestamp=1.0, frame_index=10, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", track_id=1, zone_id="z1", zone_name="Zone 1", alert_triggered=True),
    ]
    engine = AnalyticsEngine()
    result = engine.process(records)

    generator = ReportGenerator()
    json_target = tmp_path / "report.json"
    out_path = generator.generate_json(result, output_path=json_target)

    assert out_path.exists()
    with open(out_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["global_metrics"]["total_events"] == 1
    assert data["global_metrics"]["total_alerts"] == 1
    assert "OBJECT_ENTERED_ZONE" in data["event_type_metrics"]
    assert data["consistency"]["is_consistent"] is True


# ---------------------------------------------------------------------------
# Integration Test
# ---------------------------------------------------------------------------


def test_real_log_integration(tmp_path):
    """Round-trip logs from the application writer through analytics."""
    csv_path = tmp_path / "events.csv"
    json_path = tmp_path / "events.json"
    with EventLogger(csv_path=csv_path, json_path=json_path, log_to_db=False) as logger:
        for index, (event_type, severity, zone) in enumerate((
            ("OBJECT_ENTERED_ZONE", "MEDIUM", "entry"),
            ("OBJECT_PRESENT_TOO_LONG", "HIGH", "restricted"),
            ("OBJECT_LEFT_ZONE", "LOW", "entry"),
        ), start=1):
            logger.log_event(PerimeterEvent(
                timestamp=float(index), frame_idx=index * 10, event_type=event_type,
                severity=severity, zone_id=zone, zone_name=zone, track_id=1,
            ))

    reader = EventLogReader(csv_path=csv_path, jsonl_path=json_path)
    csv_records = reader.read_csv()
    json_records = reader.read_jsonl()

    # Verify matching counts between CSV and JSONL
    assert len(csv_records) == len(json_records), f"CSV count ({len(csv_records)}) != JSONL count ({len(json_records)})"
    assert len(csv_records) == 3

    # Run analytics on real records
    engine = AnalyticsEngine()
    result = engine.process(json_records)

    # 1. Total event matches record count
    assert result.global_metrics.total_events == len(json_records)

    # 2. Consistency validation passes with 0 issues
    assert result.consistency.is_consistent is True
    assert len(result.consistency.issues) == 0

    # 3. Sum of event type counts equals total events
    assert sum(m.count for m in result.event_type_metrics.values()) == result.global_metrics.total_events

    # 4. Sum of severity counts equals total events
    assert sum(m.event_count for m in result.severity_metrics.values()) == result.global_metrics.total_events

    # 5. Zone total equals total events
    assert sum(m.total_events for m in result.zone_metrics.values()) == result.global_metrics.total_events

    # 6. Generate reports into temp directory
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_p = Path(tmp_dir)
        gen = ReportGenerator()

        json_out = gen.generate_json(result, output_path=tmp_p / "analytics_summary.json")
        html_out = gen.generate_html(result, output_path=tmp_p / "analytics_report.html")
        zone_csv_out, event_csv_out = gen.generate_csv_summaries(
            result,
            zone_csv_path=tmp_p / "zone_summary.csv",
            event_csv_path=tmp_p / "event_summary.csv",
        )

        assert json_out.exists() and json_out.stat().st_size > 0
        assert html_out.exists() and html_out.stat().st_size > 0
        assert zone_csv_out.exists() and zone_csv_out.stat().st_size > 0
        assert event_csv_out.exists() and event_csv_out.stat().st_size > 0

        # Validate JSON content
        with open(json_out, "r", encoding="utf-8") as f:
            summary_data = json.load(f)
        assert summary_data["global_metrics"]["total_events"] == len(json_records)

        # Validate HTML sections
        html_text = html_out.read_text(encoding="utf-8")
        assert "PERIMETER AWARENESS ANALYTICS" in html_text
        assert "SYSTEM SUMMARY" in html_text
        assert "ZONE ANALYTICS" in html_text
