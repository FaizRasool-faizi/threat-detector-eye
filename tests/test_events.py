"""Comprehensive unit and integration tests for the EventEngine."""

import json
from pathlib import Path
import pytest

from src.events.event_engine import EventEngine, PerimeterEvent
from src.tracking.tracker import TrackedObject
from src.zones.zone import Zone
from src.zones.zone_manager import ZoneManager


@pytest.fixture
def test_config() -> dict:
    return {
        "events": {
            "OBJECT_ENTERED_ZONE": {
                "enabled": True,
                "severity": "MEDIUM",
                "cooldown_seconds": 2.0,
            },
            "OBJECT_LEFT_ZONE": {
                "enabled": True,
                "severity": "LOW",
                "cooldown_seconds": 2.0,
            },
            "OBJECT_PRESENT_TOO_LONG": {
                "enabled": True,
                "severity": "HIGH",
                "dwell_threshold_seconds": 10.0,
                "cooldown_seconds": 5.0,
            },
            "OBJECT_COUNT_THRESHOLD": {
                "enabled": True,
                "severity": "HIGH",
                "zone_count_limit": 3,
                "cooldown_seconds": 10.0,
            },
        }
    }


@pytest.fixture
def zone_square() -> Zone:
    """A 200x200 square zone located at [100, 100] to [300, 300]."""
    return Zone(
        zone_id="zone_a",
        name="Zone Alpha",
        description="",
        coordinate_mode="absolute",
        raw_polygon=[(100.0, 100.0), (300.0, 100.0), (300.0, 300.0), (100.0, 300.0)],
    )


@pytest.fixture
def zone_second() -> Zone:
    """A second distinct zone located at [400, 400] to [600, 600]."""
    return Zone(
        zone_id="zone_b",
        name="Zone Beta",
        description="",
        coordinate_mode="absolute",
        raw_polygon=[(400.0, 400.0), (600.0, 400.0), (600.0, 600.0), (400.0, 600.0)],
    )


def _make_track(track_id: int, bc_x: float, bc_y: float) -> TrackedObject:
    """Helper to construct a TrackedObject with a specific bottom-center coordinate."""
    return TrackedObject(
        track_id=track_id,
        class_id=0,
        class_name="person",
        confidence=0.95,
        box=(bc_x - 20.0, bc_y - 60.0, bc_x + 20.0, bc_y),
        bottom_center=(bc_x, bc_y),
    )


def test_1_entry_outside_to_inside(test_config: dict, zone_square: Zone) -> None:
    """Test 1: Outside -> Inside transition triggers exactly 1 ENTER event."""
    engine = EventEngine(test_config)
    zm = ZoneManager([zone_square])

    # Frame 0: Outside (50, 50)
    t = _make_track(1, 50.0, 50.0)
    ev0 = engine.update(zm.evaluate([t], 1000, 1000, 0), [t], timestamp=0.0, frame_idx=0)
    assert ev0 == []

    # Frame 1: Inside (200, 200)
    t = _make_track(1, 200.0, 200.0)
    ev1 = engine.update(zm.evaluate([t], 1000, 1000, 1), [t], timestamp=1.0, frame_idx=1)
    assert len(ev1) == 1
    assert ev1[0].event_type == "OBJECT_ENTERED_ZONE"
    assert ev1[0].track_id == 1
    assert ev1[0].zone_id == "zone_a"


def test_2_no_repeated_entry_while_remaining_inside(test_config: dict, zone_square: Zone) -> None:
    """Test 2: Remaining inside across frames does not repeat ENTER events."""
    engine = EventEngine(test_config)
    zm = ZoneManager([zone_square])

    all_events = []
    # Outside -> Inside -> Inside -> Inside
    coords = [(50.0, 50.0), (150.0, 150.0), (160.0, 160.0), (170.0, 170.0)]
    for f_idx, (x, y) in enumerate(coords):
        t = _make_track(1, x, y)
        ev = engine.update(zm.evaluate([t], 1000, 1000, f_idx), [t], timestamp=float(f_idx), frame_idx=f_idx)
        all_events.extend(ev)

    enter_events = [e for e in all_events if e.event_type == "OBJECT_ENTERED_ZONE"]
    assert len(enter_events) == 1


def test_3_exit_inside_to_outside(test_config: dict, zone_square: Zone) -> None:
    """Test 3: Inside -> Outside transition triggers exactly 1 EXIT event."""
    engine = EventEngine(test_config)
    zm = ZoneManager([zone_square])

    # Enter inside
    t = _make_track(1, 150.0, 150.0)
    engine.update(zm.evaluate([t], 1000, 1000, 0), [t], timestamp=0.0, frame_idx=0)

    # Step outside
    t = _make_track(1, 50.0, 50.0)
    events = engine.update(zm.evaluate([t], 1000, 1000, 1), [t], timestamp=1.0, frame_idx=1)

    assert len(events) == 1
    assert events[0].event_type == "OBJECT_LEFT_ZONE"
    assert events[0].track_id == 1
    assert events[0].details["total_dwell_seconds"] == 1.0


def test_4_reentry_cycle(test_config: dict, zone_square: Zone) -> None:
    """Test 4: Outside -> Inside -> Outside -> Inside generates 2 ENTER and 1 EXIT."""
    engine = EventEngine(test_config)
    zm = ZoneManager([zone_square])

    positions = [(50, 50), (150, 150), (50, 50), (150, 150)]
    all_events = []

    for f_idx, (x, y) in enumerate(positions):
        t = _make_track(1, float(x), float(y))
        ev = engine.update(zm.evaluate([t], 1000, 1000, f_idx), [t], timestamp=float(f_idx), frame_idx=f_idx)
        all_events.extend(ev)

    enter_events = [e for e in all_events if e.event_type == "OBJECT_ENTERED_ZONE"]
    exit_events = [e for e in all_events if e.event_type == "OBJECT_LEFT_ZONE"]

    assert len(enter_events) == 2
    assert len(exit_events) == 1


def test_5_dwell_threshold_trigger(test_config: dict, zone_square: Zone) -> None:
    """Test 5: Dwell event triggers when timestamp >= dwell_threshold_seconds."""
    engine = EventEngine(test_config)
    zm = ZoneManager([zone_square])

    # dwell threshold = 10s
    timeline = [0.0, 5.0, 9.0, 10.0]
    dwell_events = []

    for f_idx, ts in enumerate(timeline):
        t = _make_track(1, 200.0, 200.0)
        ev = engine.update(zm.evaluate([t], 1000, 1000, f_idx), [t], timestamp=ts, frame_idx=f_idx)
        for e in ev:
            if e.event_type == "OBJECT_PRESENT_TOO_LONG":
                dwell_events.append(e)

    assert len(dwell_events) == 1
    assert dwell_events[0].timestamp == 10.0
    assert dwell_events[0].details["dwell_duration_seconds"] == 10.0


def test_6_dwell_deduplication_cooldown(test_config: dict, zone_square: Zone) -> None:
    """Test 6: Dwell event is suppressed by cooldown (5s) and does not fire every frame."""
    engine = EventEngine(test_config)
    zm = ZoneManager([zone_square])

    # t=10: fires dwell event
    # t=11, 12, 13, 14: within 5s cooldown -> suppressed
    # t=15: cooldown elapsed (15 - 10 = 5) -> fires 2nd dwell event
    timeline = [0.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0]
    dwell_events = []

    for f_idx, ts in enumerate(timeline):
        t = _make_track(1, 200.0, 200.0)
        ev = engine.update(zm.evaluate([t], 1000, 1000, f_idx), [t], timestamp=ts, frame_idx=f_idx)
        for e in ev:
            if e.event_type == "OBJECT_PRESENT_TOO_LONG":
                dwell_events.append(e)

    assert len(dwell_events) == 2
    assert dwell_events[0].timestamp == 10.0
    assert dwell_events[1].timestamp == 15.0


def test_7_crowd_threshold_trigger(test_config: dict, zone_square: Zone) -> None:
    """Test 7: Crowd count threshold event triggers when occupancy >= limit (3)."""
    engine = EventEngine(test_config)
    zm = ZoneManager([zone_square])

    # Step 1: 1 occupant
    t1 = _make_track(1, 150.0, 150.0)
    ev1 = engine.update(zm.evaluate([t1], 1000, 1000, 0), [t1], timestamp=1.0, frame_idx=0)
    assert not any(e.event_type == "OBJECT_COUNT_THRESHOLD" for e in ev1)

    # Step 2: 2 occupants
    t2 = _make_track(2, 160.0, 160.0)
    ev2 = engine.update(zm.evaluate([t1, t2], 1000, 1000, 1), [t1, t2], timestamp=2.0, frame_idx=1)
    assert not any(e.event_type == "OBJECT_COUNT_THRESHOLD" for e in ev2)

    # Step 3: 3 occupants (limit reached!)
    t3 = _make_track(3, 170.0, 170.0)
    ev3 = engine.update(zm.evaluate([t1, t2, t3], 1000, 1000, 2), [t1, t2, t3], timestamp=3.0, frame_idx=2)
    count_ev = [e for e in ev3 if e.event_type == "OBJECT_COUNT_THRESHOLD"]

    assert len(count_ev) == 1
    assert count_ev[0].details["occupancy_count"] == 3
    assert count_ev[0].zone_id == "zone_a"


def test_8_crowd_deduplication(test_config: dict, zone_square: Zone) -> None:
    """Test 8: Remaining above threshold across frames does not spam crowd events."""
    engine = EventEngine(test_config)
    zm = ZoneManager([zone_square])

    tracks = [_make_track(1, 150, 150), _make_track(2, 160, 160), _make_track(3, 170, 170)]
    all_events = []

    # 4 consecutive frames with occupancy=3
    for f_idx in range(4):
        ev = engine.update(zm.evaluate(tracks, 1000, 1000, f_idx), tracks, timestamp=float(f_idx), frame_idx=f_idx)
        all_events.extend(ev)

    count_events = [e for e in all_events if e.event_type == "OBJECT_COUNT_THRESHOLD"]
    assert len(count_events) == 1  # Exactly 1, no repeated spam


def test_9_multi_zone_state_independence(test_config: dict, zone_square: Zone, zone_second: Zone) -> None:
    """Test 9: Same Track ID in Zone A and outside Zone B maintains independent states."""
    engine = EventEngine(test_config)
    zm = ZoneManager([zone_square, zone_second])

    # Track 1 inside zone_a (200, 200), clearly outside zone_b (400-600)
    t = _make_track(1, 200.0, 200.0)
    ev = engine.update(zm.evaluate([t], 1000, 1000, 0), [t], timestamp=0.0, frame_idx=0)

    assert len(ev) == 1
    assert ev[0].event_type == "OBJECT_ENTERED_ZONE"
    assert ev[0].zone_id == "zone_a"

    # Move Track 1 to Zone B (500, 500) -> exits Zone A and enters Zone B
    t2 = _make_track(1, 500.0, 500.0)
    ev2 = engine.update(zm.evaluate([t2], 1000, 1000, 1), [t2], timestamp=1.0, frame_idx=1)

    ev_types = {(e.zone_id, e.event_type) for e in ev2}
    assert ("zone_a", "OBJECT_LEFT_ZONE") in ev_types
    assert ("zone_b", "OBJECT_ENTERED_ZONE") in ev_types


def test_10_multiple_track_ids_isolation(test_config: dict, zone_square: Zone) -> None:
    """Test 10: Multiple tracks entering and exiting independently without cross-talk."""
    engine = EventEngine(test_config)
    zm = ZoneManager([zone_square])

    # Track 1 enters
    t1 = _make_track(1, 200, 200)
    ev1 = engine.update(zm.evaluate([t1], 1000, 1000, 0), [t1], timestamp=0.0, frame_idx=0)
    assert len(ev1) == 1 and ev1[0].track_id == 1

    # Track 2 enters, Track 1 remains inside
    t2 = _make_track(2, 250, 250)
    ev2 = engine.update(zm.evaluate([t1, t2], 1000, 1000, 1), [t1, t2], timestamp=1.0, frame_idx=1)
    assert len(ev2) == 1
    assert ev2[0].event_type == "OBJECT_ENTERED_ZONE"
    assert ev2[0].track_id == 2


def test_11_track_disappearance_while_inside(test_config: dict, zone_square: Zone) -> None:
    """Test 11: A track disappearing while inside a zone triggers exit after missing buffer."""
    engine = EventEngine(test_config, max_missing_frames_before_exit=3)
    zm = ZoneManager([zone_square])

    # Enter zone at frame 0
    t1 = _make_track(1, 200, 200)
    engine.update(zm.evaluate([t1], 1000, 1000, 0), [t1], timestamp=0.0, frame_idx=0)

    # Missing in frame 1, 2, 3
    ev1 = engine.update(zm.evaluate([], 1000, 1000, 1), [], timestamp=1.0, frame_idx=1)
    assert ev1 == []
    ev2 = engine.update(zm.evaluate([], 1000, 1000, 2), [], timestamp=2.0, frame_idx=2)
    assert ev2 == []

    # Frame 3: reaches max_missing_frames (3) -> triggers OBJECT_LEFT_ZONE
    ev3 = engine.update(zm.evaluate([], 1000, 1000, 3), [], timestamp=3.0, frame_idx=3)
    assert len(ev3) == 1
    assert ev3[0].event_type == "OBJECT_LEFT_ZONE"
    assert ev3[0].track_id == 1
    assert ev3[0].details.get("reason") == "track_disappeared"


def test_12_disabled_events_configuration(test_config: dict, zone_square: Zone) -> None:
    """Test 12: If an event type is disabled in config, it is not emitted."""
    cfg = dict(test_config)
    cfg["events"]["OBJECT_ENTERED_ZONE"]["enabled"] = False
    engine = EventEngine(cfg)
    zm = ZoneManager([zone_square])

    # Enter zone
    t = _make_track(1, 200.0, 200.0)
    ev = engine.update(zm.evaluate([t], 1000, 1000, 0), [t], timestamp=0.0, frame_idx=0)
    assert ev == []  # Suppressed because disabled


def test_13_event_schema_integrity(test_config: dict, zone_square: Zone) -> None:
    """Test 13: Validate structured event attributes and JSON serializability."""
    engine = EventEngine(test_config)
    zm = ZoneManager([zone_square])

    t = _make_track(1, 200.0, 200.0)
    events = engine.update(zm.evaluate([t], 1000, 1000, 0), [t], timestamp=123.45, frame_idx=42)

    assert len(events) == 1
    ev = events[0]

    assert isinstance(ev, PerimeterEvent)
    assert ev.timestamp == 123.45
    assert ev.frame_idx == 42
    assert ev.event_type == "OBJECT_ENTERED_ZONE"
    assert ev.severity == "MEDIUM"
    assert ev.track_id == 1
    assert ev.zone_id == "zone_a"
    assert ev.zone_name == "Zone Alpha"
    assert ev.object_class == "person"
    assert isinstance(ev.details, dict)

    # Test serialization to JSON
    d = ev.to_dict()
    serialized = json.dumps(d)
    assert "OBJECT_ENTERED_ZONE" in serialized
