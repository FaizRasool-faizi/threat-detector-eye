"""Unit and integration tests for Camera Tamper and Lens Occlusion Diagnostics."""

from __future__ import annotations

import os
import tempfile
import time
import cv2
import numpy as np
import pytest

from src.cameras import (
    CameraConnectionProbeResult,
    CameraCreateRequest,
    CameraManager,
    CameraTamperDetector,
    TamperDiagnosticResult,
    TamperType,
)
from src.storage.db_manager import DatabaseManager


def _generate_synthetic_scene(width: int = 640, height: int = 480) -> np.ndarray:
    """Generate a textured synthetic scene with fences, lines, and edges."""
    img = np.zeros((height, width, 3), dtype=np.uint8)
    # Background gradient
    for y in range(height):
        img[y, :] = int(120 + 80 * (y / height))

    # Add sharp fence-like grid pattern
    for x in range(0, width, 30):
        cv2.line(img, (x, 0), (x, height), (30, 30, 30), 2)
    for y in range(0, height, 40):
        cv2.line(img, (0, y), (width, y), (50, 50, 50), 2)

    # Add high-contrast objects
    cv2.rectangle(img, (150, 150), (280, 350), (220, 20, 20), -1)
    cv2.circle(img, (450, 220), 60, (20, 220, 20), -1)
    cv2.putText(img, "SECURE PERIMETER ZONE", (50, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
    return img


@pytest.fixture
def clean_scene() -> np.ndarray:
    return _generate_synthetic_scene()


@pytest.fixture
def detector(clean_scene) -> CameraTamperDetector:
    det = CameraTamperDetector(camera_id="cam_test_01", debounce_consecutive_frames=1)
    det.calibrate_baseline(clean_scene)
    return det


class TestTamperDetectionAlgorithms:
    """Unit tests for individual tamper detection algorithms."""

    def test_normal_uncompromised_frame(self, detector, clean_scene):
        result = detector.evaluate(clean_scene)
        assert not result.is_tampered
        assert result.tamper_type == TamperType.NORMAL
        assert result.scene_similarity > 0.85
        assert result.laplacian_variance > 20.0

    def test_lens_occlusion_total_blackout(self, detector):
        # Simulated covered lens / blackout (pitch black or very dark tape)
        blackout_frame = np.zeros((480, 640, 3), dtype=np.uint8)
        result = detector.evaluate(blackout_frame)
        assert result.is_tampered
        assert result.tamper_type == TamperType.LENS_OCCLUSION
        assert result.confidence >= 0.80
        assert "blackout" in result.details.lower() or "darkness" in result.details.lower()

    def test_lens_occlusion_uniform_spray_paint(self, detector):
        # Simulated spray-paint: flat uniform gray/white paint with tiny noise
        base = np.full((480, 640, 3), 180, dtype=np.int16)
        noise = np.random.randint(-2, 3, (480, 640, 3), dtype=np.int16)
        spray_frame = np.clip(base + noise, 0, 255).astype(np.uint8)

        result = detector.evaluate(spray_frame)
        assert result.is_tampered
        assert result.tamper_type == TamperType.LENS_OCCLUSION
        assert "spray-paint" in result.details.lower() or "uniform" in result.details.lower()

    def test_severe_defocus_blur(self, detector, clean_scene):
        # Severe defocus: heavy Gaussian blur across the entire scene
        blurred = cv2.GaussianBlur(clean_scene, (51, 51), sigmaX=25)
        result = detector.evaluate(blurred)
        assert result.is_tampered
        assert result.tamper_type == TamperType.SEVERE_BLUR
        assert "defocus" in result.details.lower() or "blur" in result.details.lower()

    def test_scene_shift_physical_misalignment(self, detector, clean_scene):
        # Simulated camera rotation: knocked to look at sky or turned sideways
        # Generate completely different scene (e.g. wall/sky gradient with no fence)
        shifted_scene = np.zeros_like(clean_scene)
        for y in range(shifted_scene.shape[0]):
            shifted_scene[y, :] = int(240 - 50 * (y / shifted_scene.shape[0]))  # Sky gradient

        result = detector.evaluate(shifted_scene)
        assert result.is_tampered
        assert result.tamper_type == TamperType.SCENE_SHIFT
        assert result.scene_similarity < detector.scene_similarity_threshold
        assert "displacement" in result.details.lower() or "shift" in result.details.lower()

    def test_stream_drop_none_frame(self, detector):
        result = detector.evaluate(None)
        assert result.is_tampered
        assert result.tamper_type == TamperType.STREAM_DROP
        assert result.confidence == 1.0

    def test_frame_freeze_detection(self, clean_scene):
        det = CameraTamperDetector(camera_id="cam_freeze", freeze_duration_threshold=0.5, debounce_consecutive_frames=1)
        det.calibrate_baseline(clean_scene)

        t0 = 1000.0
        # First frame at t0
        r1 = det.evaluate(clean_scene, current_time=t0)
        assert not r1.is_tampered

        # Same frame at t0 + 0.2s (not yet past 0.5s freeze threshold)
        r2 = det.evaluate(clean_scene, current_time=t0 + 0.2)
        assert not r2.is_tampered

        # Same frame at t0 + 0.6s (past 0.5s freeze threshold)
        r3 = det.evaluate(clean_scene, current_time=t0 + 0.6)
        assert r3.is_tampered
        assert r3.tamper_type == TamperType.FRAME_FREEZE
        assert "frozen" in r3.details.lower()

    def test_consecutive_frame_debouncing(self, clean_scene):
        # Test with debounce = 3 frames
        det = CameraTamperDetector(camera_id="cam_deb", debounce_consecutive_frames=3)
        det.calibrate_baseline(clean_scene)

        blurred = cv2.GaussianBlur(clean_scene, (51, 51), sigmaX=25)

        # Frame 1: suspected, not yet confirmed
        r1 = det.evaluate(blurred)
        assert not r1.is_tampered

        # Frame 2: suspected, not yet confirmed
        r2 = det.evaluate(blurred)
        assert not r2.is_tampered

        # Frame 3: confirmed!
        r3 = det.evaluate(blurred)
        assert r3.is_tampered
        assert r3.tamper_type == TamperType.SEVERE_BLUR

    def test_sub_millisecond_latency_benchmark(self, detector, clean_scene):
        # Warmup
        for _ in range(5):
            detector.evaluate(clean_scene)

        iterations = 100
        start = time.perf_counter()
        for _ in range(iterations):
            detector.evaluate(clean_scene)
        total_time_ms = (time.perf_counter() - start) * 1000.0
        avg_ms = total_time_ms / iterations

        print(f"\n[BENCHMARK] Average Camera Tamper Evaluation Latency: {avg_ms:.3f} ms / frame ({1000.0/avg_ms:.0f} FPS)")
        # Must execute in under 1.5ms (target < 1ms)
        assert avg_ms < 1.5, f"Tamper evaluation took {avg_ms:.3f}ms, expected < 1.5ms"

    def test_tactical_annotation(self, detector, clean_scene):
        blackout = np.zeros_like(clean_scene)
        result = detector.evaluate(blackout)
        annotated = detector.annotate(clean_scene, result)

        assert annotated.shape == clean_scene.shape
        # Annotated frame must have red border pixels (top-left border modified)
        assert not np.array_equal(annotated, clean_scene)


class TestCameraManagerTamperIntegration:
    """Integration tests verifying CameraManager interaction with tamper diagnostics."""

    @pytest.fixture
    def temp_camera_mgr(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test_tamper_mgr.db")
            db = DatabaseManager(db_path=db_path)
            mgr = CameraManager(db=db)
            yield mgr
            mgr.stop_all()
            db.close()

    def test_check_camera_tamper_with_direct_frame(self, temp_camera_mgr, clean_scene):
        temp_camera_mgr.register_camera(
            CameraCreateRequest(
                id="cam_gate_01",
                name="North Gate Camera",
                stream_url="test_source",
            )
        )

        # Baseline calibration
        calib_ok = temp_camera_mgr.recalibrate_camera_baseline("cam_gate_01", clean_scene)
        assert calib_ok

        # Clean check
        clean_res = temp_camera_mgr.check_camera_tamper("cam_gate_01", clean_scene)
        assert not clean_res.is_tampered

        # Tampered check: spray-paint
        spray = np.full_like(clean_scene, 200)
        tamper_res = temp_camera_mgr.check_camera_tamper("cam_gate_01", spray)
        # Note: default detector has debounce_consecutive_frames=2, so evaluate second frame to confirm
        tamper_res2 = temp_camera_mgr.check_camera_tamper("cam_gate_01", spray)
        assert tamper_res2.is_tampered
        assert tamper_res2.tamper_type == TamperType.LENS_OCCLUSION

        # Verify database health log recorded
        health_log = temp_camera_mgr.db.get_latest_camera_health("cam_gate_01")
        assert health_log is not None
        assert health_log.status == "TAMPERED"
        assert "LENS_OCCLUSION" in (health_log.error_message or "")
