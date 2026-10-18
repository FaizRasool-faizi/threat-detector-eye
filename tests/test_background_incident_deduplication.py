from src.cameras.pipeline_coordinator import _CameraPipelineSlot
from src.events.event_engine import PerimeterEvent
from src.input.threaded_capture import CaptureTelemetry


def _incident_event(
    *,
    event_type: str = "OBJECT_ENTERED_ZONE",
    zone_id: str = "restricted-zone",
    object_class: str = "person",
    point: tuple[float, float] = (320.0, 240.0),
) -> PerimeterEvent:
    return PerimeterEvent(
        timestamp=1.0,
        frame_idx=1,
        event_type=event_type,
        severity="HIGH",
        zone_id=zone_id,
        zone_name="Restricted Zone",
        object_class=object_class,
        details={"bottom_center": list(point)},
    )


def test_same_demo_incident_scene_is_suppressed_on_video_replay():
    slot = _CameraPipelineSlot("cam-demo", {}, {}, [], [])
    original = _incident_event()

    assert not slot.is_replayed_background_incident(original, 640, 480, loop_count=0)
    assert slot.is_replayed_background_incident(
        _incident_event(point=(342.0, 255.0)),
        640,
        480,
        loop_count=1,
    )


def test_distinct_events_in_a_loop_remain_reportable():
    slot = _CameraPipelineSlot("cam-demo", {}, {}, [], [])

    assert not slot.is_replayed_background_incident(
        _incident_event(),
        640,
        480,
        loop_count=0,
    )
    assert not slot.is_replayed_background_incident(
        _incident_event(zone_id="another-zone"),
        640,
        480,
        loop_count=1,
    )
    assert not slot.is_replayed_background_incident(
        _incident_event(point=(520.0, 400.0)),
        640,
        480,
        loop_count=1,
    )


def test_capture_telemetry_exposes_video_loop_count():
    telemetry = CaptureTelemetry(loop_count=2)

    assert telemetry.to_dict()["loop_count"] == 2


def test_continuous_video_loop_multi_iteration_suppression():
    """Verify that throughout multiple continuous video loops (loop 1, 2, 3), the same person/scene is never re-reported."""
    slot = _CameraPipelineSlot("cam-demo", {}, {}, [], [])
    event = _incident_event()

    # Loop 0: First occurrence is reportable (not suppressed)
    assert not slot.is_replayed_background_incident(event, 640, 480, loop_count=0)

    # Loop 1: Replay of same person/scene is suppressed
    assert slot.is_replayed_background_incident(event, 640, 480, loop_count=1)

    # Loop 2: Continuous replay is still suppressed
    assert slot.is_replayed_background_incident(event, 640, 480, loop_count=2)

    # Loop 3: Continuous replay is still suppressed
    assert slot.is_replayed_background_incident(event, 640, 480, loop_count=3)


def test_rapid_jitter_cooldown_within_same_video():
    """Verify that rapid track ID churn or detector jitter within the same video does not spam duplicate incidents."""
    slot = _CameraPipelineSlot("cam-demo", {}, {}, [], [])
    t0 = 1000.0

    # First detection of person entering zone
    ev1 = _incident_event(point=(320.0, 240.0))
    assert not slot.is_replayed_background_incident(ev1, 640, 480, loop_count=0, now=t0)

    # 3 seconds later, jitter/track churn at same location in the same video
    ev2 = _incident_event(point=(325.0, 242.0))
    assert slot.is_replayed_background_incident(ev2, 640, 480, loop_count=0, now=t0 + 3.0, cooldown_seconds=30.0)

    # 10 seconds later, still suppressed by cooldown
    ev3 = _incident_event(point=(322.0, 241.0))
    assert slot.is_replayed_background_incident(ev3, 640, 480, loop_count=0, now=t0 + 10.0, cooldown_seconds=30.0)

