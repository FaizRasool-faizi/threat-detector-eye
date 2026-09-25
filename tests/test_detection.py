"""Unit and verification tests for the YOLODetector and inference pipeline."""

from pathlib import Path
import cv2
import numpy as np
import pytest
import torch

from src.detection.detector import Detection, YOLODetector
from src.utils.config_loader import get_project_root, load_settings


@pytest.fixture
def project_root() -> Path:
    return get_project_root()


@pytest.fixture
def sample_image_path(project_root: Path) -> Path:
    path = project_root / "data" / "samples" / "sample_persons.jpg"
    assert path.exists(), f"Sample image not found at {path}"
    return path


@pytest.fixture
def detector() -> YOLODetector:
    """Instantiate detector from project settings."""
    settings = load_settings()
    # Ensure person class (0) is targeted with standard threshold
    return YOLODetector.from_config(settings)


def test_detector_initialization_and_device(detector: YOLODetector) -> None:
    """Verify detector loads model onto RTX 4060 GPU."""
    assert detector is not None
    assert detector.model is not None
    assert detector.device == "cuda:0"
    assert torch.cuda.is_available()


def test_detector_inference_on_sample_image(
    detector: YOLODetector, sample_image_path: Path, project_root: Path
) -> None:
    """Run deterministic inference on sample image and validate structured detections."""
    frame = cv2.imread(str(sample_image_path))
    assert frame is not None, "Failed to read sample image"
    h, w = frame.shape[:2]

    detections = detector.detect(frame)

    # We expect multiple people detected in this standard benchmark image
    assert len(detections) >= 3, f"Expected at least 3 person detections, got {len(detections)}"

    for det in detections:
        # Structured typing validation
        assert isinstance(det, Detection)
        assert det.class_id == 0
        assert det.class_name == "person"
        assert 0.0 <= det.confidence <= 1.0
        assert det.confidence >= detector.confidence_threshold

        # Bounding box spatial integrity
        x1, y1, x2, y2 = det.box
        assert 0 <= x1 < x2 <= w, f"Invalid horizontal box bounds: x1={x1}, x2={x2}, width={w}"
        assert 0 <= y1 < y2 <= h, f"Invalid vertical box bounds: y1={y1}, y2={y2}, height={h}"
        assert det.width > 0
        assert det.height > 0

        # Zone reference point (bottom-center)
        bx, by = det.bottom_center
        assert x1 <= bx <= x2
        assert by == y2

    # Render annotations and save snapshot
    annotated = detector.annotate(frame, detections)
    assert annotated.shape == frame.shape

    output_dir = project_root / "outputs" / "snapshots"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "test_detection_output.jpg"

    cv2.imwrite(str(output_path), annotated)

    # Verify physical file creation and integrity
    assert output_path.exists(), f"Annotated image was not written to {output_path}"
    assert output_path.stat().st_size > 10000, "Annotated image file size is suspiciously small"


def test_empty_frame_handling(detector: YOLODetector) -> None:
    """Verify graceful handling of empty or None frames."""
    assert detector.detect(None) == []
    empty_frame = np.zeros((0, 0, 3), dtype=np.uint8)
    assert detector.detect(empty_frame) == []
