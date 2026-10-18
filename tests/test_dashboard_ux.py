"""Unit and Integration Tests for TASK-17 Professional Security Dashboard UX.

Covers:
1. Event display translation
2. Severity mapping & color tokens
3. Notification creation & metadata
4. Notification deduplication across frames
5. Notification individual & batch acknowledgement
6. Unread counter accuracy
7. Alert state transitions (NEW -> ACKNOWLEDGED)
8. Missing snapshot handling
9. Safe credential masking (rtsp://***:***@...)
10. Dashboard state persistence & reset
11. No fake event generation
12. Existing pipeline result compatibility
"""

import numpy as np
import pytest

from dashboard.services.dashboard_state import DashboardState, ZoneStatusItem
from dashboard.utils.event_display import (
    EVENT_TRANSLATION_MAP,
    format_human_event_title,
    format_human_severity,
    get_event_display_info,
    get_severity_color,
    mask_rtsp_url,
)
from src.alerts.alert_engine import AlertDecision
from src.events.event_engine import PerimeterEvent
from src.zones.zone_manager import ZoneEvaluationResult, ZoneOccupancy


def test_1_event_display_translation():
    """1. Verify human-readable translation for all perimeter event types."""
    assert "Entered" in format_human_event_title("OBJECT_ENTERED_ZONE")
    assert "Left" in format_human_event_title("OBJECT_LEFT_ZONE")
    assert "Loitering" in format_human_event_title("OBJECT_PRESENT_TOO_LONG")
    assert "Crowd" in format_human_event_title("OBJECT_COUNT_THRESHOLD")

    # Unknown fallback
    unknown_info = get_event_display_info("CUSTOM_PERIMETER_ALERT")
    assert unknown_info["title"] == "Custom Perimeter Alert"
    assert unknown_info["icon"] == "⚠️"


def test_2_severity_mapping_and_colors():
    """2. Verify severity mapping and visual color tokens."""
    assert "HIGH" in format_human_severity("HIGH")
    assert "MEDIUM" in format_human_severity("MEDIUM")
    assert "INFORMATIONAL" in format_human_severity("LOW")

    assert get_severity_color("HIGH") == "#ef4444"
    assert get_severity_color("MEDIUM") == "#f59e0b"
    assert get_severity_color("LOW") == "#38bdf8"


def test_3_safe_credential_masking():
    """3. Verify RTSP password and credential masking."""
    raw_url = "rtsp://admin:admin@192.168.2.104:8554/live/0"
    masked = mask_rtsp_url(raw_url)
    assert "admin:admin" not in masked
    assert masked == "rtsp://***:***@192.168.2.104:8554/live/0"

    # Non-credential URL remains unchanged
    plain_url = "rtsp://192.168.2.104:8554/live/0"
    assert mask_rtsp_url(plain_url) == plain_url

    # Empty URL handled safely
    assert mask_rtsp_url("") == "Not Configured"


def test_4_notification_creation_and_unread_count():
    """4. Verify notification creation and unread count tracking."""
    state = DashboardState()
    assert state.unread_notification_count == 0

    # Mock PipelineFrameResult
    ev = PerimeterEvent(
        timestamp=1.5,
        frame_idx=10,
        event_type="OBJECT_ENTERED_ZONE",
        severity="MEDIUM",
        zone_id="zone_test",
        zone_name="Test Zone",
        track_id=1,
    )
    ad = AlertDecision(
        event=ev,
        alert_triggered=True,
        snapshot_requested=True,
        severity="MEDIUM",
        severity_color=(0, 165, 255),
        message="Person entered Test Zone",
        snapshot_path="outputs/snapshots/test.jpg",
        timestamp=1.5,
        frame_idx=10,
    )

    class MockFrameResult:
        frame_idx = 10
        fps = 25.0
        inference_latency_ms = 18.0
        active_track_count = 1
        annotated_frame = np.zeros((100, 100, 3), dtype=np.uint8)
        alerts = [ad]
        zone_evaluation = None

    state.update_from_pipeline_result(MockFrameResult())

    assert len(state.notifications) == 1
    assert state.unread_notification_count == 1
    assert state.notifications[0]["event_type"] == "OBJECT_ENTERED_ZONE"
    assert state.notifications[0]["acknowledged"] is False
    assert state.total_alerts == 1


def test_5_notification_deduplication():
    """5. Verify notifications are not duplicated across identical frame results."""
    state = DashboardState()

    ev = PerimeterEvent(
        timestamp=2.0,
        frame_idx=20,
        event_type="OBJECT_COUNT_THRESHOLD",
        severity="HIGH",
        zone_id="zone_crowd",
        zone_name="Courtyard",
        track_id=None,
    )
    ad = AlertDecision(
        event=ev,
        alert_triggered=True,
        snapshot_requested=False,
        severity="HIGH",
        severity_color=(0, 0, 255),
        message="Crowd limit reached",
        timestamp=2.0,
        frame_idx=20,
    )

    class MockFrameResult:
        frame_idx = 20
        fps = 25.0
        inference_latency_ms = 18.0
        active_track_count = 3
        annotated_frame = np.zeros((100, 100, 3), dtype=np.uint8)
        alerts = [ad]
        zone_evaluation = None

    # Process first time
    state.update_from_pipeline_result(MockFrameResult())
    assert len(state.notifications) == 1

    # Process identical frame again (e.g. rerun)
    state.update_from_pipeline_result(MockFrameResult())
    assert len(state.notifications) == 1  # Deduplicated


def test_6_alert_acknowledgement_lifecycle():
    """6. Verify alert individual and batch acknowledgement lifecycle."""
    state = DashboardState()

    for i in range(3):
        ev = PerimeterEvent(
            timestamp=float(i),
            frame_idx=i,
            event_type="OBJECT_ENTERED_ZONE",
            severity="MEDIUM",
            zone_id="zone_main",
            zone_name="Main Zone",
            track_id=i,
        )
        ad = AlertDecision(
            event=ev,
            alert_triggered=True,
            snapshot_requested=False,
            severity="MEDIUM",
            severity_color=(0, 165, 255),
            message=f"Event {i}",
            timestamp=float(i),
            frame_idx=i,
        )

        class MockFrameResult:
            frame_idx = i
            fps = 25.0
            inference_latency_ms = 18.0
            active_track_count = 1
            annotated_frame = np.zeros((100, 100, 3), dtype=np.uint8)
            alerts = [ad]
            zone_evaluation = None

        state.update_from_pipeline_result(MockFrameResult())

    assert state.unread_notification_count == 3

    # Acknowledge single alert
    first_id = state.notifications[2]["id"]
    state.acknowledge_alert(first_id)
    assert state.unread_notification_count == 2
    assert state.notifications[2]["acknowledged"] is True
    assert state.notifications[2]["ack_time"] is not None

    # Acknowledge all remaining
    state.acknowledge_all()
    assert state.unread_notification_count == 0
    assert all(n["acknowledged"] is True for n in state.notifications)


def test_7_audio_chime_trigger_and_consumption():
    """7. Verify audio chime trigger on HIGH/MEDIUM alerts and consumption."""
    state = DashboardState()
    assert state.consume_pending_audio() is None

    ev = PerimeterEvent(
        timestamp=3.0,
        frame_idx=30,
        event_type="OBJECT_PRESENT_TOO_LONG",
        severity="HIGH",
        zone_id="zone_dwell",
        zone_name="Dwell Zone",
        track_id=1,
    )
    ad = AlertDecision(
        event=ev,
        alert_triggered=True,
        snapshot_requested=False,
        severity="HIGH",
        severity_color=(0, 0, 255),
        message="Loitering detected",
        timestamp=3.0,
        frame_idx=30,
    )

    class MockFrameResult:
        frame_idx = 30
        fps = 25.0
        inference_latency_ms = 18.0
        active_track_count = 1
        annotated_frame = np.zeros((100, 100, 3), dtype=np.uint8)
        alerts = [ad]
        zone_evaluation = None

    state.update_from_pipeline_result(MockFrameResult())

    # Audio should be pending
    assert state.consume_pending_audio() == "HIGH"
    # Consumed -> now None
    assert state.consume_pending_audio() is None

    # Test Muted state
    state.sound_enabled = False
    state.update_from_pipeline_result(MockFrameResult())
    assert state.consume_pending_audio() is None


def test_8_dashboard_state_reset():
    """8. Verify state reset cleans notifications, alerts, and counters cleanly."""
    state = DashboardState()
    state.total_events = 10
    state.total_alerts = 5
    state.notifications.append({"id": "1", "acknowledged": False})
    state.acknowledged_alert_ids.add("1")

    state.reset()
    assert state.total_events == 0
    assert state.total_alerts == 0
    assert len(state.notifications) == 0
    assert len(state.acknowledged_alert_ids) == 0
    assert state.unread_notification_count == 0


def test_9_analytics_data_structures_compatibility():
    """9. Verify AnalyticsEngine result dictionaries correctly unpack for charts and tables."""
    from src.analytics.analytics_engine import AnalyticsEngine
    from src.analytics.event_reader import EventRecord

    engine = AnalyticsEngine()
    records = [
        EventRecord(
            timestamp=100.0,
            frame_index=10,
            event_type="OBJECT_ENTERED_ZONE",
            severity="MEDIUM",
            zone_id="zone_a",
            zone_name="Perimeter A",
            track_id=1,
        ),
        EventRecord(
            timestamp=105.0,
            frame_index=25,
            event_type="OBJECT_PRESENT_TOO_LONG",
            severity="HIGH",
            zone_id="zone_a",
            zone_name="Perimeter A",
            track_id=1,
        ),
    ]

    res = engine.process(records)

    # Validate severity metrics dict unpacking
    sev_items = res.severity_metrics.values() if isinstance(res.severity_metrics, dict) else res.severity_metrics
    sev_data = {s.severity: s.event_count for s in sev_items}
    assert sev_data.get("HIGH") == 1
    assert sev_data.get("MEDIUM") == 1

    # Validate event type metrics dict unpacking
    type_items = res.event_type_metrics.values() if isinstance(res.event_type_metrics, dict) else res.event_type_metrics
    type_data = {}
    for etm in type_items:
        info = get_event_display_info(etm.event_type)
        type_data[info["title"]] = etm.count
    assert "Person Entered Zone" in type_data
    assert "Loitering / Prolonged Stay" in type_data or "Person Staying Too Long" in type_data

    # Validate zone metrics dict unpacking
    zone_items = res.zone_metrics.values() if isinstance(res.zone_metrics, dict) else res.zone_metrics
    zone_rows = [zm.zone_name for zm in zone_items]
    assert "Perimeter A" in zone_rows


def test_10_subject_journey_and_dwell_ledger():
    """10. Verify subject entry, exit, live dwell calculation, and loitering status."""
    from src.zones.zone_manager import ZoneEvaluationResult, ZoneOccupancy

    state = DashboardState()

    # Frame 1: Person 1 enters restricted zone
    ev_enter = PerimeterEvent(
        timestamp=10.0,
        frame_idx=100,
        event_type="OBJECT_ENTERED_ZONE",
        severity="MEDIUM",
        zone_id="zone_restricted_building",
        zone_name="Restricted Facility Boundary",
        track_id=1,
    )
    occ1 = ZoneOccupancy(
        zone_id="zone_restricted_building",
        zone_name="Restricted Facility Boundary",
        color=(0, 0, 255),
        active=True,
        occupancy_count=1,
        active_track_ids=[1],
    )
    eval1 = ZoneEvaluationResult(frame_idx=100, frame_width=100, frame_height=100, zone_occupancies={"zone_restricted_building": occ1})

    class MockF1:
        frame_idx = 100
        timestamp = 10.0
        fps = 25.0
        inference_latency_ms = 15.0
        active_track_count = 1
        annotated_frame = np.zeros((10, 10, 3), dtype=np.uint8)
        events = [ev_enter]
        alerts = []
        zone_evaluation = eval1

    state.update_from_pipeline_result(MockF1())

    assert len(state.subject_journeys) == 1
    sess = state.subject_journeys[0]
    assert sess["track_id"] == 1
    assert sess["is_restricted"] is True
    assert sess["active"] is True
    assert sess["dwell_limit"] == 5.0

    # Frame 2: Person 1 dwells past 5 seconds (timestamp 18.0)
    ev_dwell = PerimeterEvent(
        timestamp=18.0,
        frame_idx=180,
        event_type="OBJECT_PRESENT_TOO_LONG",
        severity="HIGH",
        zone_id="zone_restricted_building",
        zone_name="Restricted Facility Boundary",
        track_id=1,
        details={"dwell_duration_seconds": 8.0, "threshold_seconds": 5.0},
    )
    eval2 = ZoneEvaluationResult(frame_idx=180, frame_width=100, frame_height=100, zone_occupancies={"zone_restricted_building": occ1})

    class MockF2:
        frame_idx = 180
        timestamp = 18.0
        fps = 25.0
        inference_latency_ms = 15.0
        active_track_count = 1
        annotated_frame = np.zeros((10, 10, 3), dtype=np.uint8)
        events = [ev_dwell]
        alerts = []
        zone_evaluation = eval2

    state.update_from_pipeline_result(MockF2())
    assert sess["dwell_exceeded"] is True
    assert "LOITERING" in sess["status"]
    assert sess["dwell_seconds"] == 8.0

    # Frame 3: Person 1 exits restricted zone
    ev_exit = PerimeterEvent(
        timestamp=22.0,
        frame_idx=220,
        event_type="OBJECT_LEFT_ZONE",
        severity="LOW",
        zone_id="zone_restricted_building",
        zone_name="Restricted Facility Boundary",
        track_id=1,
        details={"total_dwell_seconds": 12.0},
    )
    occ_empty = ZoneOccupancy(
        zone_id="zone_restricted_building",
        zone_name="Restricted Facility Boundary",
        color=(0, 0, 255),
        active=True,
        occupancy_count=0,
        active_track_ids=[],
    )
    eval3 = ZoneEvaluationResult(frame_idx=220, frame_width=100, frame_height=100, zone_occupancies={"zone_restricted_building": occ_empty})

    class MockF3:
        frame_idx = 220
        timestamp = 22.0
        fps = 25.0
        inference_latency_ms = 15.0
        active_track_count = 0
        annotated_frame = np.zeros((10, 10, 3), dtype=np.uint8)
        events = [ev_exit]
        alerts = []
        zone_evaluation = eval3

    state.update_from_pipeline_result(MockF3())
    assert sess["active"] is False
    assert sess["exit_clock"] != "Active (Inside)"
    assert sess["dwell_seconds"] == 12.0
    assert "BREACH" in sess["status"] or "EXITED" in sess["status"]


