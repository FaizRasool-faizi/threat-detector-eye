"""Mobile Phone IP/RTSP Stream Diagnostic Tool.

Tests connectivity, frame arrival, stream stability, and resolution
for an IP camera or mobile phone RTSP/HTTP stream without running the full detector.
Exits with code 0 on success, or code 1 on connection/stream failure.
"""

import argparse
from pathlib import Path
import sys
import time
from typing import Optional

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import cv2
import numpy as np

from src.utils.config_loader import load_settings


def test_mobile_stream(
    stream_url: str,
    duration_seconds: float = 10.0,
    max_frames: int = 150,
) -> bool:
    """Test mobile stream connectivity and frame acquisition.

    Returns:
        True if stream opened and produced valid frames; False otherwise.
    """
    print("==================================================")
    print("MOBILE IP/RTSP STREAM DIAGNOSTIC")
    print("==================================================")
    print(f"Source URL: {stream_url}")

    if not stream_url or not stream_url.strip():
        print("Connection: FAILED (Empty stream URL provided)")
        print("Resolution: N/A")
        print("FPS: N/A")
        print("Frames Tested: 0")
        print("Successful Frames: 0")
        print("Failed Frames: 0")
        print("Average Read FPS: 0.0")
        print("Frame Shape: N/A")
        print("Codec/Backend: N/A")
        print("Stream Stability: FAILED (No URL)")
        print("==================================================")
        return False

    t0_conn = time.perf_counter()
    cap = cv2.VideoCapture(stream_url)
    conn_time = time.perf_counter() - t0_conn

    if not cap.isOpened():
        print(f"Connection: FAILED (Could not connect after {conn_time:.2f}s)")
        print("Resolution: N/A")
        print("FPS: N/A")
        print("Frames Tested: 0")
        print("Successful Frames: 0")
        print("Failed Frames: 0")
        print("Average Read FPS: 0.0")
        print("Frame Shape: N/A")
        print("Codec/Backend: N/A")
        print("Stream Stability: FAILED (Unreachable host or invalid stream)")
        print("==================================================")
        return False

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    hw_fps = float(cap.get(cv2.CAP_PROP_FPS))
    backend_name = cap.getBackendName()

    print(f"Connection: SUCCESS (Connected in {conn_time:.2f}s)")
    print(f"Resolution: {width}x{height}")
    print(f"FPS: {hw_fps if hw_fps > 0 else 'Variable / Not reported'}")
    print(f"Codec/Backend: {backend_name}")

    # Read frames over test window
    successful_frames = 0
    failed_frames = 0
    last_shape = None
    start_test = time.perf_counter()

    try:
        while True:
            elapsed = time.perf_counter() - start_test
            if elapsed >= duration_seconds or successful_frames >= max_frames:
                break

            ret, frame = cap.read()
            if ret and frame is not None and frame.size > 0:
                successful_frames += 1
                last_shape = frame.shape
            else:
                failed_frames += 1
                time.sleep(0.05)
    finally:
        cap.release()

    total_time = time.perf_counter() - start_test
    total_frames = successful_frames + failed_frames
    read_fps = round(successful_frames / total_time, 2) if total_time > 0 else 0.0

    if total_frames > 0:
        success_ratio = successful_frames / total_frames
        if success_ratio == 1.0 and successful_frames >= 10:
            stability = f"EXCELLENT (100% arrival, {failed_frames} dropped)"
        elif success_ratio >= 0.85:
            stability = f"GOOD ({round(success_ratio * 100, 1)}% arrival, {failed_frames} dropped)"
        elif successful_frames > 0:
            stability = f"UNSTABLE ({round(success_ratio * 100, 1)}% arrival, {failed_frames} dropped)"
        else:
            stability = "FAILED (Zero frames decoded)"
    else:
        stability = "FAILED (No frames read)"

    print(f"Frames Tested: {total_frames}")
    print(f"Successful Frames: {successful_frames}")
    print(f"Failed Frames: {failed_frames}")
    print(f"Average Read FPS: {read_fps}")
    print(f"Frame Shape: {last_shape if last_shape else 'N/A'}")
    print(f"Stream Stability: {stability}")
    print("==================================================")

    return successful_frames > 0


def main():
    parser = argparse.ArgumentParser(description="Test mobile phone IP/RTSP camera stream connectivity")
    parser.add_argument(
        "--url",
        type=str,
        default=None,
        help="RTSP or HTTP stream URL (defaults to configs/settings.yaml mobile_camera.url)",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=10.0,
        help="Diagnostic test duration in seconds (default: 10.0)",
    )
    args = parser.parse_args()

    url = args.url
    if not url:
        settings = load_settings()
        url = settings.get("mobile_camera", {}).get("url")
        if not url:
            url = settings.get("dashboard", {}).get("default_rtsp_url", "rtsp://192.168.1.100:8554/live")

    success = test_mobile_stream(stream_url=url, duration_seconds=args.duration)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
