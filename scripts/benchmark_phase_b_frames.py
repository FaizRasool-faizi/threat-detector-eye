"""Measure the production coordinator against a local, recorded video fixture."""

import argparse
import json
import math
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import torch

from src.cameras.camera_manager import CameraManager
from src.cameras.pipeline_coordinator import PipelineCoordinator
from src.storage.db_manager import DatabaseManager
from src.storage.models import CameraRecord, ZoneRecord
from src.utils.config_loader import load_settings


def measure(args):
    settings = load_settings()
    settings["hardware"].update(device=args.device, arduino={"enabled": False})
    settings["detection"].update(
        model_path=str(args.weights.resolve()), weapon_model_path="",
        license_plate={"enabled": False},
    )
    camera_id = "phase-b-fixture"
    with tempfile.TemporaryDirectory(prefix="phase-b-frames-") as directory:
        root = Path(directory)
        settings["outputs"]["snapshot_output_dir"] = str(root / "evidence")
        db = DatabaseManager(root / "benchmark.sqlite")
        db.register_camera(CameraRecord(
            id=camera_id, name="Recorded fixture", source_type="file",
            stream_url=str(args.video.resolve()), fps_target=args.target_fps,
        ))
        db.register_zone(ZoneRecord(
            id="fixture-zone", name="Fixture transit zone", camera_id=camera_id,
            polygon=[[0, 0], [1, 0], [1, 1], [0, 1]],
        ))
        with patch("src.cameras.pipeline_coordinator.load_settings", return_value=settings):
            pipeline = PipelineCoordinator(db=db, camera_manager=CameraManager(db))
        try:
            pipeline.initialize_detector()
            previous = None
            samples = []
            for index in range(args.warmup + args.frames):
                started = time.perf_counter()
                pipeline._process_camera_step(camera_id)
                elapsed_ms = (time.perf_counter() - started) * 1000
                frame = pipeline.get_camera_telemetry(camera_id)
                if not frame or frame is previous:
                    raise RuntimeError(f"No new telemetry for frame {index + 1}")
                previous = frame
                if index >= args.warmup:
                    samples.append(elapsed_ms)
        finally:
            pipeline.stop()
    budget = 1000 / args.target_fps
    return {
        "platform": platform.platform(),
        "torch_version": str(torch.__version__),
        "device": args.device,
        "device_name": torch.cuda.get_device_name(args.device) if args.device.startswith("cuda") else "CPU",
        "video": args.video.name,
        "weights": args.weights.name,
        "frame_size": [frame["frame_width"], frame["frame_height"]],
        "warmup_frames": args.warmup,
        "measured_frames": len(samples),
        "target_fps": args.target_fps,
        "budget_ms": budget,
        "frames_within_budget": sum(value <= budget for value in samples),
        "p50_ms": round(statistics.median(samples), 3),
        "p95_ms": round(sorted(samples)[math.ceil(len(samples) * 0.95) - 1], 3),
        "max_ms": round(max(samples), 3),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, default=ROOT / "recordings/input/sample_short.mp4")
    parser.add_argument("--weights", type=Path, default=ROOT / "models/pretrained/yolo11n.pt")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--frames", type=int, default=40)
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--target-fps", type=float, default=20)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.video.is_file() or not args.weights.is_file():
        parser.error("Both the local video and weights files must exist.")
    if args.frames < 1 or args.warmup < 0 or not math.isfinite(args.target_fps) or args.target_fps <= 0:
        parser.error("Use at least one measured frame, nonnegative warmup, and a positive target FPS.")
    if args.device.startswith("cuda") and not torch.cuda.is_available():
        parser.error("CUDA was requested but is unavailable.")
    report = json.dumps(measure(args), indent=2)
    print(report)
    if args.output:
        args.output.write_text(report + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
