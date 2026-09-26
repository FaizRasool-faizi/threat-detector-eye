"""Unit and Integration Tests for Real-Time Perimeter Monitoring Dashboard.

Tests:
1. Dashboard configuration loading
2. Dashboard state initialization and resetting
3. PipelineService initialization
4. Recorded-video source configuration
5. Webcam source configuration
6. RTSP/IP source configuration
7. Invalid source handling
8. Runtime metrics update
9. Event history update
10. Alert state update
11. Zone state update
12. Snapshot discovery
13. GPU/system information retrieval
14. Pipeline shutdown and cleanup
15. Error handling
16. Real recorded-video integration test via PipelineService
"""

from pathlib import Path
import tempfile
import numpy as np
import pytest

from dashboard.components.system_panel import get_system_diagnostics
from dashboard.services.dashboard_state import DashboardState, ZoneStatusItem
from dashboard.services.pipeline_service import PipelineFrameResult, PipelineService
from src.alerts.alert_engine import AlertDecision
from src.detection.detector import Detection
from src.events.event_engine import PerimeterEvent
from src.tracking.tracker import TrackedObject
from src.utils.config_loader import get_project_root, load_settings
from src.zones.zone_manager import ZoneEvaluationResult, ZoneOccupancy


# ---------------------------------------------------------------------------
# Unit Tests
# ---------------------------------------------------------------------------


def test_1_dashboard_configuration_loading():
    """1. Verify dashboard configuration section loads correctly from settings."""
    settings = load_settings()
    assert "dashboard" in settings
    dash_cfg = settings["dashboard"]
    assert dash_cfg.get("enabled") is True
    assert "default_source_type" in dash_cfg
    assert "default_recorded_path" in dash_cfg
    assert dash_cfg.get("show_zones") is True
    assert dash_cfg.get("show_tracking") is True


def test_2_dashboard_state_initialization():
    """2. Verify DashboardState initializes cleanly and resets properly."""
    state = DashboardState(max_recent_events=20, max_recent_snapshots=5)
    assert state.running is False
    assert state.stopped is True
    assert state.paused is False
    assert state.total_events == 0
    assert state.total_alerts == 0
    assert state.current_frame is None
    assert len(state.recent_events) == 0

    # Mutate and test reset
    state.running = True
    state.total_events = 10
    state.recent_events.append({"event": "test"})
    state.reset()

    assert state.running is False
    assert state.total_events == 0
    assert len(state.recent_events) == 0


def test_3_pipeline_service_initialization():
    """3. Verify PipelineService instantiates and exposes proper configuration."""
    root = get_project_root()
    video_path = root / "recordings" / "input" / "sample_perimeter.mp4"
    service = PipelineService(source=video_path, source_type="recorded")

    assert service.source_type == "recorded"
    assert service.is_initialized is False
    assert service.is_completed is False


def test_4_recorded_video_source_configuration():
    """4. Verify recorded-video source resolution and initialization."""
    root = get_project_root()
    video_path = root / "recordings" / "input" / "sample_perimeter.mp4"
    service = PipelineService(source=video_path, source_type="recorded")
    service.initialize()

    assert service.is_initialized is True
    assert service.stream is not None
    assert service.stream.is_opened is True
    assert service.stream.is_live is False
    assert service.stream.frame_count > 0
    service.close()


def test_5_webcam_source_configuration():
    """5. Verify webcam source configuration accepts device indices."""
    service = PipelineService.from_source(source_type="webcam", source_val=0)
    assert service.source_type == "webcam"
    assert service.source == 0


def test_6_rtsp_source_configuration():
    """6. Verify RTSP/IP source configuration accepts stream URLs."""
    url = "rtsp://192.168.1.50:8554/live"
    service = PipelineService.from_source(source_type="rtsp", source_val=url)
    assert service.source_type == "rtsp"
    assert service.source == url


def test_7_invalid_source_handling():
    """7. Verify non-existent file source raises FileNotFoundError on initialize."""
    service = PipelineService(source="non_existent_perimeter_feed.mp4", source_type="recorded")
    with pytest.raises(FileNotFoundError):
        service.initialize()


def test_8_runtime_metrics_update():
    """8. Verify DashboardState updates telemetry from a PipelineFrameResult."""
    state = DashboardState()
    frame = np.full((100, 100, 3), 50, dtype=np.uint8)

    mock_result = PipelineFrameResult(
        frame_idx=15,
        timestamp=1.5,
        raw_frame=frame,
        annotated_frame=frame,
        detections=[],
        tracked_objects=[],
        zone_evaluation=ZoneEvaluationResult(frame_idx=15, frame_width=100, frame_height=100),
        events=[],
        alerts=[],
        fps=28.5,
        inference_latency_ms=12.4,
        active_track_count=2,
    )

    state.update_from_pipeline_result(mock_result)

    assert state.frame_index == 15
    assert state.fps == 28.5
    assert state.latency_ms == 12.4
    assert state.active_track_count == 2
    assert state.current_frame is not None


def test_9_event_history_update():
    """9. Verify event history buffers new events up to configured maximum."""
    state = DashboardState(max_recent_events=3)
    frame = np.zeros((50, 50, 3), dtype=np.uint8)

    event1 = PerimeterEvent(timestamp=1.0, frame_idx=10, event_type="OBJECT_ENTERED_ZONE", severity="MEDIUM", zone_id="z1", zone_name="Zone 1", track_id=1)
    decision1 = AlertDecision(event=event1, alert_triggered=True, snapshot_requested=False, severity="MEDIUM", severity_color=(0, 165, 255), message="Entered Zone 1")

    res = PipelineFrameResult(
        frame_idx=10, timestamp=1.0, raw_frame=frame, annotated_frame=frame,
        detections=[], tracked_objects=[],
        zone_evaluation=ZoneEvaluationResult(frame_idx=10, frame_width=50, frame_height=50),
        events=[event1], alerts=[decision1], fps=30.0, inference_latency_ms=10.0, active_track_count=1,
    )

    state.update_from_pipeline_result(res)
    assert len(state.recent_events) == 1
    assert state.total_events == 1
    assert state.recent_events[0]["event_type"] == "OBJECT_ENTERED_ZONE"


def test_10_alert_state_update():
    """10. Verify alert triggering updates active alerts and total alert counter."""
    state = DashboardState()
    frame = np.zeros((50, 50, 3), dtype=np.uint8)

    event = PerimeterEvent(timestamp=2.0, frame_idx=20, event_type="OBJECT_PRESENT_TOO_LONG", severity="HIGH", zone_id="z2", zone_name="Zone 2", track_id=5)
    decision = AlertDecision(event=event, alert_triggered=True, snapshot_requested=True, severity="HIGH", severity_color=(0, 0, 255), message="Dwell threshold exceeded", snapshot_path="outputs/snapshots/test.jpg")

    res = PipelineFrameResult(
        frame_idx=20, timestamp=2.0, raw_frame=frame, annotated_frame=frame,
        detections=[], tracked_objects=[],
        zone_evaluation=ZoneEvaluationResult(frame_idx=20, frame_width=50, frame_height=50),
        events=[event], alerts=[decision], fps=30.0, inference_latency_ms=10.0, active_track_count=1,
    )

    state.update_from_pipeline_result(res)
    assert state.total_alerts == 1
    assert state.total_snapshots == 1
    assert len(state.current_alerts) == 1
    assert state.current_alerts[0]["severity"] == "HIGH"


def test_11_zone_state_update():
    """11. Verify zone occupancy updates reflect NORMAL, OCCUPIED, and THRESHOLD EXCEEDED statuses."""
    state = DashboardState()
    frame = np.zeros((50, 50, 3), dtype=np.uint8)

    zone_occ_normal = ZoneOccupancy(zone_id="z_norm", zone_name="Normal Zone", color=(0, 255, 0), active=True, occupancy_count=0)
    zone_occ_occupied = ZoneOccupancy(zone_id="z_occ", zone_name="Occupied Zone", color=(0, 255, 0), active=True, occupancy_count=1, active_track_ids=[3])
    zone_occ_exceeded = ZoneOccupancy(zone_id="z_crowd", zone_name="Crowded Zone", color=(0, 0, 255), active=True, occupancy_count=4, active_track_ids=[1, 2, 3, 4])

    eval_result = ZoneEvaluationResult(
        frame_idx=5,
        frame_width=50,
        frame_height=50,
        zone_occupancies={
            "z_norm": zone_occ_normal,
            "z_occ": zone_occ_occupied,
            "z_crowd": zone_occ_exceeded,
        },
    )

    res = PipelineFrameResult(
        frame_idx=5, timestamp=0.5, raw_frame=frame, annotated_frame=frame,
        detections=[], tracked_objects=[],
        zone_evaluation=eval_result,
        events=[], alerts=[], fps=30.0, inference_latency_ms=10.0, active_track_count=4,
    )

    events_cfg = {"events": {"OBJECT_COUNT_THRESHOLD": {"count_threshold": 3}}}
    state.update_from_pipeline_result(res, events_config=events_cfg)

    assert state.zone_status["z_norm"].status == "NORMAL"
    assert state.zone_status["z_occ"].status == "OCCUPIED"
    assert state.zone_status["z_crowd"].status == "THRESHOLD EXCEEDED"


def test_12_snapshot_discovery(tmp_path: Path):
    """12. Verify snapshot discovery parses filenames and timestamps correctly."""
    snap_dir = tmp_path / "snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)

    # Create dummy snapshot
    f = snap_dir / "2026-09-26_100000_OBJECT_ENTERED_ZONE_track_02_zone_transit_f0010_seq001.jpg"
    f.write_bytes(b"dummy")

    state = DashboardState(max_recent_snapshots=5)
    state.refresh_snapshots(snapshot_dir=snap_dir)

    assert len(state.recent_snapshots) == 1
    assert state.recent_snapshots[0]["event_type"] == "OBJECT"
    assert state.recent_snapshots[0]["track_id"] == "02"


def test_13_system_diagnostics():
    """13. Verify get_system_diagnostics returns programmatic environment information."""
    state = DashboardState(running=True, fps=27.2, latency_ms=8.5)
    diag = get_system_diagnostics(state)

    assert "python_version" in diag
    assert "pytorch_version" in diag
    assert "cuda_available" in diag
    assert "gpu_name" in diag
    assert diag["app_status"] == "RUNNING"
    assert diag["processing_fps"] == 27.2
    assert diag["inference_latency_ms"] == 8.5


def test_14_pipeline_shutdown_and_cleanup():
    """14. Verify pipeline close releases resources cleanly and marks status completed."""
    root = get_project_root()
    video_path = root / "recordings" / "input" / "sample_perimeter.mp4"
    service = PipelineService(source=video_path, source_type="recorded")
    service.initialize()
    assert service.is_initialized is True

    service.close()
    assert service.is_initialized is False
    assert service.is_completed is True
    assert service.stream._cap is None or not service.stream.is_opened


def test_15_error_handling():
    """15. Verify error messages are added to DashboardState and kept bounded."""
    state = DashboardState()
    for i in range(25):
        state.add_error(f"Error {i}")

    assert len(state.pipeline_errors) == 20
    assert state.pipeline_errors[-1] == "Error 24"


# ---------------------------------------------------------------------------
# Integration Test
# ---------------------------------------------------------------------------


def test_16_recorded_video_dashboard_integration():
    """16. Run controlled live pipeline execution on recorded video through PipelineService."""
    root = get_project_root()
    video_path = root / "recordings" / "input" / "sample_perimeter.mp4"
    assert video_path.exists(), f"Sample perimeter video not found at {video_path}"

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_p = Path(tmp_dir)
        temp_snap_dir = tmp_p / "snapshots"
        temp_log_csv = tmp_p / "events.csv"
        temp_log_json = tmp_p / "events.json"

        settings = load_settings()
        # Override output paths for test isolation
        settings["outputs"]["snapshot_output_dir"] = str(temp_snap_dir)
        settings["logging"]["events_csv"] = str(temp_log_csv)
        settings["logging"]["events_json"] = str(temp_log_json)

        service = PipelineService(
            source=video_path,
            source_type="recorded",
            confidence_threshold=0.35,
            show_zones=True,
            show_tracking=True,
            show_alerts=True,
            save_snapshots=True,
            logging_enabled=True,
            settings=settings,
        )
        service.initialize()

        state = DashboardState()

        # Process first 30 frames
        frames_processed = 0
        total_detections = 0
        total_tracks = 0
        max_frames_to_test = 30

        for _ in range(max_frames_to_test):
            res = service.process_frame()
            if res is None:
                break

            frames_processed += 1
            total_detections += len(res.detections)
            total_tracks += len(res.tracked_objects)
            state.update_from_pipeline_result(res)

        service.close()

        # Assertions on real pipeline output
        assert frames_processed == max_frames_to_test
        assert total_detections > 0, "Detections should be produced on sample video"
        assert total_tracks > 0, "Tracks should be produced by ByteTrack"
        assert state.frame_index == max_frames_to_test - 1
        assert state.fps > 0.0
        assert state.latency_ms > 0.0
        assert state.current_frame is not None
        assert state.current_frame.shape[0] > 0 and state.current_frame.shape[1] > 0
        assert len(state.zone_status) > 0, "Configured zones should be tracked"
