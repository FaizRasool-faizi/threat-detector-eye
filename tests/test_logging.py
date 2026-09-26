"""Comprehensive tests for EventLogger (CSV and JSON Lines persistence)."""

from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import shutil
import pytest

from src.alerts.alert_engine import AlertDecision
from src.events.event_engine import PerimeterEvent
from src.logging.event_logger import CSV_FIELDNAMES, EventLogger


@pytest.fixture
def temp_log_dir(tmp_path: Path) -> Path:
    """Create isolated temporary log directory."""
    log_dir = tmp_path / "test_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    yield log_dir
    shutil.rmtree(log_dir, ignore_errors=True)


@pytest.fixture
def sample_event() -> PerimeterEvent:
    return PerimeterEvent(
        timestamp=14.25,
        frame_idx=142,
        event_type="OBJECT_ENTERED_ZONE",
        severity="MEDIUM",
        zone_id="zone_transit",
        zone_name="Perimeter Transit",
        track_id=7,
        object_class="person",
        confidence=0.9123,
        details={
            "dwell_duration_seconds": 4.5,
            "occupancy_count": 2,
            "box": [100.0, 150.0, 200.0, 300.0],
        },
    )


@pytest.fixture
def sample_decision(sample_event: PerimeterEvent) -> AlertDecision:
    return AlertDecision(
        event=sample_event,
        alert_triggered=True,
        snapshot_requested=True,
        severity="MEDIUM",
        severity_color=(0, 165, 255),
        message="Person (Track 07) entered Perimeter Transit",
        snapshot_path="outputs/snapshots/test_snap.jpg",
        timestamp=14.25,
        frame_idx=142,
    )


def test_1_logger_initialization(temp_log_dir: Path) -> None:
    """Test 1: Logger creates parent directories and initializes files."""
    csv_p = temp_log_dir / "events.csv"
    json_p = temp_log_dir / "events.json"

    logger = EventLogger(csv_path=csv_p, json_path=json_p, flush_interval=5)
    assert logger.enabled is True
    assert csv_p.exists()
    assert logger.flush_interval == 5
    logger.close()


def test_2_csv_header_integrity(temp_log_dir: Path) -> None:
    """Test 2: CSV contains the expected header exactly once."""
    csv_p = temp_log_dir / "events.csv"
    json_p = temp_log_dir / "events.json"

    logger = EventLogger(csv_path=csv_p, json_path=json_p)
    logger.close()

    with open(csv_p, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        rows = list(reader)

    assert len(rows) == 1
    assert rows[0] == CSV_FIELDNAMES


def test_3_single_event_logging(
    temp_log_dir: Path, sample_event: PerimeterEvent, sample_decision: AlertDecision
) -> None:
    """Test 3: Logging a single event produces exactly one row in CSV and one line in JSONL."""
    csv_p = temp_log_dir / "events.csv"
    json_p = temp_log_dir / "events.json"

    with EventLogger(csv_path=csv_p, json_path=json_p, flush_interval=1) as logger:
        logger.log_event(sample_event, sample_decision)

    # Validate CSV rows
    with open(csv_p, "r", encoding="utf-8") as f:
        csv_rows = list(csv.DictReader(f))
    assert len(csv_rows) == 1

    # Validate JSON lines
    with open(json_p, "r", encoding="utf-8") as f:
        json_lines = [line.strip() for line in f if line.strip()]
    assert len(json_lines) == 1


def test_4_field_mapping(
    temp_log_dir: Path, sample_event: PerimeterEvent, sample_decision: AlertDecision
) -> None:
    """Test 4: Verify all fields are accurately mapped from Event and AlertDecision."""
    csv_p = temp_log_dir / "events.csv"
    json_p = temp_log_dir / "events.json"

    with EventLogger(csv_path=csv_p, json_path=json_p, flush_interval=1) as logger:
        logger.log_event(sample_event, sample_decision)

    with open(csv_p, "r", encoding="utf-8") as f:
        row = list(csv.DictReader(f))[0]

    assert float(row["timestamp"]) == 14.25
    assert int(row["frame_index"]) == 142
    assert row["event_type"] == "OBJECT_ENTERED_ZONE"
    assert row["severity"] == "MEDIUM"
    assert int(row["track_id"]) == 7
    assert row["object_class"] == "person"
    assert float(row["confidence"]) == 0.9123
    assert row["zone_id"] == "zone_transit"
    assert row["zone_name"] == "Perimeter Transit"
    assert float(row["dwell_duration_seconds"]) == 4.5
    assert int(row["occupancy_count"]) == 2
    assert row["alert_triggered"] == "True"
    assert row["snapshot_requested"] == "True"
    assert row["snapshot_path"] == "outputs/snapshots/test_snap.jpg"
    assert "Perimeter Transit" in row["message"]


def test_5_missing_optional_fields(temp_log_dir: Path) -> None:
    """Test 5: Events without dwell duration, occupancy, or snapshot path log cleanly."""
    csv_p = temp_log_dir / "events.csv"
    json_p = temp_log_dir / "events.json"

    bare_event = PerimeterEvent(
        timestamp=1.0,
        frame_idx=10,
        event_type="OBJECT_ENTERED_ZONE",
        severity="LOW",
        zone_id="z_test",
        zone_name="Test Zone",
        track_id=None,
    )

    with EventLogger(csv_path=csv_p, json_path=json_p, flush_interval=1) as logger:
        res = logger.log_event(bare_event, alert_decision=None)

    assert res is not None
    assert res["dwell_duration_seconds"] is None
    assert res["occupancy_count"] is None
    assert res["snapshot_path"] is None
    assert res["track_id"] is None

    # CSV verify empty strings for None
    with open(csv_p, "r", encoding="utf-8") as f:
        row = list(csv.DictReader(f))[0]
    assert row["dwell_duration_seconds"] == ""
    assert row["occupancy_count"] == ""
    assert row["snapshot_path"] == ""
    assert row["track_id"] == ""


def test_6_json_lines_validity(temp_log_dir: Path, sample_event: PerimeterEvent) -> None:
    """Test 6: Every line in events.json is valid JSON."""
    csv_p = temp_log_dir / "events.csv"
    json_p = temp_log_dir / "events.json"

    with EventLogger(csv_path=csv_p, json_path=json_p, flush_interval=1) as logger:
        for i in range(5):
            ev = PerimeterEvent(float(i), i, "OBJECT_ENTERED_ZONE", "LOW", "z", "Z", i)
            logger.log_event(ev)

    with open(json_p, "r", encoding="utf-8") as f:
        lines = f.readlines()

    assert len(lines) == 5
    for line in lines:
        parsed = json.loads(line)
        assert "event_type" in parsed
        assert "timestamp" in parsed


def test_7_csv_validity(temp_log_dir: Path) -> None:
    """Test 7: csv.DictReader parses file without error and row count matches."""
    csv_p = temp_log_dir / "events.csv"
    json_p = temp_log_dir / "events.json"

    with EventLogger(csv_path=csv_p, json_path=json_p, flush_interval=1) as logger:
        for i in range(10):
            ev = PerimeterEvent(float(i), i, "OBJECT_LEFT_ZONE", "LOW", "z", "Z", i)
            logger.log_event(ev)

    with open(csv_p, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == CSV_FIELDNAMES
        rows = list(reader)

    assert len(rows) == 10


def test_8_append_mode(temp_log_dir: Path, sample_event: PerimeterEvent) -> None:
    """Test 8: Reopening logger in append mode preserves existing records."""
    csv_p = temp_log_dir / "events.csv"
    json_p = temp_log_dir / "events.json"

    # First session
    l1 = EventLogger(csv_path=csv_p, json_path=json_p, append=True, flush_interval=1)
    l1.log_event(sample_event)
    l1.close()

    # Second session
    l2 = EventLogger(csv_path=csv_p, json_path=json_p, append=True, flush_interval=1)
    l2.log_event(sample_event)
    l2.close()

    with open(csv_p, "r", encoding="utf-8") as f:
        csv_rows = list(csv.DictReader(f))
    assert len(csv_rows) == 2

    with open(json_p, "r", encoding="utf-8") as f:
        json_lines = f.readlines()
    assert len(json_lines) == 2


def test_9_flush_behavior(temp_log_dir: Path, sample_event: PerimeterEvent) -> None:
    """Test 9: Buffered events become accessible on disk immediately after flush()."""
    csv_p = temp_log_dir / "events.csv"
    json_p = temp_log_dir / "events.json"

    logger = EventLogger(csv_path=csv_p, json_path=json_p, flush_interval=100)
    logger.log_event(sample_event)

    # Before flush: file exists with only header (CSV) or empty (JSON)
    with open(csv_p, "r", encoding="utf-8") as f:
        assert len(list(csv.DictReader(f))) == 0

    logger.flush()

    # After flush: event is written
    with open(csv_p, "r", encoding="utf-8") as f:
        assert len(list(csv.DictReader(f))) == 1
    logger.close()


def test_10_thread_safety(temp_log_dir: Path) -> None:
    """Test 10: Concurrent multi-threaded logging preserves integrity without corruption."""
    csv_p = temp_log_dir / "events.csv"
    json_p = temp_log_dir / "events.json"

    logger = EventLogger(csv_path=csv_p, json_path=json_p, flush_interval=5)

    num_threads = 10
    events_per_thread = 20
    total_expected = num_threads * events_per_thread

    def _worker(thread_id: int):
        for i in range(events_per_thread):
            ev = PerimeterEvent(
                timestamp=float(i),
                frame_idx=i,
                event_type="OBJECT_ENTERED_ZONE",
                severity="MEDIUM",
                zone_id=f"zone_{thread_id}",
                zone_name=f"Zone {thread_id}",
                track_id=thread_id * 100 + i,
            )
            logger.log_event(ev)

    with ThreadPoolExecutor(max_workers=num_threads) as executor:
        futures = [executor.submit(_worker, tid) for tid in range(num_threads)]
        for f in futures:
            f.result()

    logger.close()

    # Verify CSV count and field integrity
    with open(csv_p, "r", encoding="utf-8") as f:
        csv_rows = list(csv.DictReader(f))
    assert len(csv_rows) == total_expected

    # Verify JSON count and valid parse
    with open(json_p, "r", encoding="utf-8") as f:
        json_lines = f.readlines()
    assert len(json_lines) == total_expected
    for line in json_lines:
        parsed = json.loads(line)
        assert "event_type" in parsed


def test_11_close_behavior_idempotent(temp_log_dir: Path) -> None:
    """Test 11: close() can be called multiple times safely."""
    csv_p = temp_log_dir / "events.csv"
    json_p = temp_log_dir / "events.json"

    logger = EventLogger(csv_path=csv_p, json_path=json_p)
    logger.close()
    logger.close()  # Must not crash
    assert logger._is_closed is True


def test_12_disabled_logging(temp_log_dir: Path, sample_event: PerimeterEvent) -> None:
    """Test 12: When enabled=False, log_event safely returns None and does not write."""
    csv_p = temp_log_dir / "events.csv"
    json_p = temp_log_dir / "events.json"

    logger = EventLogger(csv_path=csv_p, json_path=json_p, enabled=False)
    res = logger.log_event(sample_event)
    assert res is None
    logger.close()

    assert not csv_p.exists()
    assert not json_p.exists()
