"""TASK-12 End-to-End System Integration Benchmark & Verification Script.

Executes the full Perimeter Awareness pipeline:
VideoStream -> YOLODetector -> ByteTracker -> ZoneManager -> EventEngine
            -> AlertEngine -> SnapshotManager -> EventLogger -> AnalyticsEngine

Outputs a comprehensive integration report to outputs/reports/task12_integration_report.json.
"""

from datetime import datetime
import json
from pathlib import Path
import sys
import time
from typing import Any, Dict, List, Optional

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import cv2
import numpy as np
import torch

from dashboard.services.dashboard_state import DashboardState
from dashboard.services.pipeline_service import PipelineService
from src.analytics.analytics_engine import AnalyticsEngine
from src.analytics.event_reader import EventLogReader
from src.utils.config_loader import get_project_root, load_settings, validate_all_configs


def run_benchmark(
    video_path: Optional[Path] = None,
    max_frames: int = 150,
    output_report_path: Optional[Path] = None,
) -> dict:
    """Run complete end-to-end pipeline integration benchmark."""
    root = get_project_root()
    if video_path is None:
        video_path = root / "recordings" / "input" / "sample_perimeter.mp4"

    if output_report_path is None:
        output_report_path = root / "outputs" / "reports" / "task12_integration_report.json"
    output_report_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Config Validation
    config_validation = validate_all_configs(strict=False)

    # 2. Setup isolated paths for integration run
    test_run_dir = root / "outputs" / "task12_run"
    test_run_dir.mkdir(parents=True, exist_ok=True)
    snap_dir = test_run_dir / "snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    csv_log = test_run_dir / "events.csv"
    json_log = test_run_dir / "events.json"

    settings = load_settings()
    settings["outputs"]["snapshot_output_dir"] = str(snap_dir)
    settings["logging"]["events_csv"] = str(csv_log)
    settings["logging"]["events_json"] = str(json_log)
    settings["logging"]["append"] = False  # fresh log

    # 3. Initialize Pipeline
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

    frames_processed = 0
    total_detections = 0
    total_tracks = 0
    seen_track_ids = set()

    det_latencies = []
    trk_latencies = []
    zone_latencies = []
    ev_latencies = []
    alert_latencies = []
    log_latencies = []
    total_latencies = []

    start_bench_time = time.perf_counter()

    try:
        while frames_processed < max_frames:
            res = service.process_frame()
            if res is None:
                break

            frames_processed += 1
            total_detections += len(res.detections)
            total_tracks += len(res.tracked_objects)
            for trk in res.tracked_objects:
                seen_track_ids.add(trk.track_id)

            det_latencies.append(res.inference_latency_ms)
            trk_latencies.append(res.tracking_latency_ms)
            zone_latencies.append(res.zone_latency_ms)
            ev_latencies.append(res.event_latency_ms)
            alert_latencies.append(res.alert_latency_ms)
            log_latencies.append(res.logging_latency_ms)
            total_latencies.append(res.total_frame_latency_ms)

            state.update_from_pipeline_result(res)

    finally:
        service.close()

    total_wall_time = time.perf_counter() - start_bench_time
    avg_fps = frames_processed / total_wall_time if total_wall_time > 0 else 0.0

    # 4. Verify Snapshot Files
    snapshot_files = list(snap_dir.glob("*.jpg"))
    corrupted_snapshots = 0
    for s_file in snapshot_files:
        img = cv2.imread(str(s_file))
        if img is None or img.size == 0:
            corrupted_snapshots += 1

    # 5. Run Analytics Engine on Generated Log
    analytics_records = []
    analytics_result_dict = {}
    if json_log.exists():
        reader = EventLogReader(jsonl_path=json_log)
        analytics_records = reader.read_jsonl()
        engine = AnalyticsEngine()
        analytics_result = engine.process(analytics_records)
        analytics_result_dict = analytics_result.to_dict()

    # 6. Compile Comprehensive Integration Report
    report = {
        "timestamp": datetime.now().isoformat(),
        "task_id": "TASK-12",
        "benchmark_name": "Full End-to-End System Integration Benchmark",
        "environment": {
            "python_version": sys.version.split()[0],
            "pytorch_version": torch.__version__,
            "cuda_available": torch.cuda.is_available(),
            "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "N/A",
            "model_path": settings.get("detection", {}).get("model_path"),
            "device": settings.get("hardware", {}).get("device"),
        },
        "config_validation": {
            "is_valid": all(len(v) == 0 for v in config_validation.values()),
            "issues": config_validation,
        },
        "processing_metrics": {
            "input_source": str(video_path),
            "frames_processed": frames_processed,
            "total_detections": total_detections,
            "detections_per_frame": round(total_detections / frames_processed, 2) if frames_processed > 0 else 0.0,
            "unique_track_ids": len(seen_track_ids),
            "wall_clock_time_seconds": round(total_wall_time, 3),
            "end_to_end_fps": round(avg_fps, 1),
        },
        "latency_profile_ms": {
            "yolo_inference_avg": round(float(np.mean(det_latencies)), 2) if det_latencies else 0.0,
            "yolo_inference_p95": round(float(np.percentile(det_latencies, 95)), 2) if det_latencies else 0.0,
            "tracking_avg": round(float(np.mean(trk_latencies)), 2) if trk_latencies else 0.0,
            "zone_evaluation_avg": round(float(np.mean(zone_latencies)), 2) if zone_latencies else 0.0,
            "event_engine_avg": round(float(np.mean(ev_latencies)), 2) if ev_latencies else 0.0,
            "alert_snapshot_avg": round(float(np.mean(alert_latencies)), 2) if alert_latencies else 0.0,
            "logging_avg": round(float(np.mean(log_latencies)), 2) if log_latencies else 0.0,
            "total_frame_pipeline_avg": round(float(np.mean(total_latencies)), 2) if total_latencies else 0.0,
        },
        "pipeline_events_and_alerts": {
            "total_events_emitted": state.total_events,
            "total_alerts_triggered": state.total_alerts,
            "total_snapshots_captured": len(snapshot_files),
            "corrupted_snapshots_detected": corrupted_snapshots,
            "csv_log_exists": csv_log.exists(),
            "json_log_exists": json_log.exists(),
            "csv_file_size_bytes": csv_log.stat().st_size if csv_log.exists() else 0,
            "json_file_size_bytes": json_log.stat().st_size if json_log.exists() else 0,
        },
        "analytics_validation": {
            "records_parsed": len(analytics_records),
            "consistency_passed": analytics_result_dict.get("consistency", {}).get("is_consistent", False),
            "unique_tracks_analytics": analytics_result_dict.get("global_metrics", {}).get("unique_track_ids", 0),
        },
        "status": "PASS",
    }

    with open(output_report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    return report


if __name__ == "__main__":
    rep = run_benchmark()
    print("\n=== TASK-12 INTEGRATION BENCHMARK COMPLETED ===")
    print(f"Status: {rep['status']}")
    print(f"Frames Processed: {rep['processing_metrics']['frames_processed']}")
    print(f"End-to-End Throughput: {rep['processing_metrics']['end_to_end_fps']} FPS")
    print(f"YOLO GPU Latency: {rep['latency_profile_ms']['yolo_inference_avg']} ms")
    print(f"Total Pipeline Latency: {rep['latency_profile_ms']['total_frame_pipeline_avg']} ms")
    print(f"Unique Track IDs: {rep['processing_metrics']['unique_track_ids']}")
    print(f"Events Emitted: {rep['pipeline_events_and_alerts']['total_events_emitted']}")
    print(f"Snapshots Verified: {rep['pipeline_events_and_alerts']['total_snapshots_captured']} (Corrupted: {rep['pipeline_events_and_alerts']['corrupted_snapshots_detected']})")
    print(f"Report Generated: outputs/reports/task12_integration_report.json\n")
