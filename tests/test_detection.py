"""Unit and verification tests for the YOLODetector and multi-class inference pipeline."""

from pathlib import Path
import cv2
import numpy as np
import pytest
import torch

from src.detection.detector import DEFAULT_CATEGORIES, DEFAULT_CATEGORY_COLORS, Detection, YOLODetector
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
    """Instantiate detector from project settings with multi-class configuration."""
    settings = load_settings()
    return YOLODetector.from_config(settings)


def test_detector_initialization_and_device(detector: YOLODetector) -> None:
    """Verify detector loads multi-class model onto designated device."""
    assert detector is not None
    assert detector.model is not None
    assert detector.device in ("cuda:0", "cpu")
    if torch.cuda.is_available():
        assert detector.device == "cuda:0"

    # Verify multi-class targets and categories
    assert len(detector.target_classes) >= 9
    assert 0 in detector.target_classes   # person
    assert 2 in detector.target_classes   # car
    assert 5 in detector.target_classes   # bus
    assert 7 in detector.target_classes   # truck
    assert 24 in detector.target_classes  # backpack

    assert "PERSON" in detector.categories
    assert "VEHICLE" in detector.categories
    assert "OBJECT" in detector.categories


def test_detector_multi_class_inference_on_sample_image(
    detector: YOLODetector, sample_image_path: Path, tmp_path: Path
) -> None:
    """Run multi-class inference on sample image and validate structured detections and categories."""
    frame = cv2.imread(str(sample_image_path))
    assert frame is not None, "Failed to read sample image"
    h, w = frame.shape[:2]

    # Reset any dynamic filters to default
    detector.set_enabled_categories(None)
    detections = detector.detect(frame)

    # In sample_persons.jpg we expect both persons and background vehicle (bus)
    assert len(detections) >= 4, f"Expected at least 4 detections, got {len(detections)}"

    categories_detected = set()
    classes_detected = set()

    for det in detections:
        # Structured typing validation
        assert isinstance(det, Detection)
        assert 0.0 <= det.confidence <= 1.0
        assert det.confidence >= detector.confidence_threshold
        assert det.category in ("PERSON", "VEHICLE", "OBJECT")

        categories_detected.add(det.category)
        classes_detected.add(det.class_name)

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

    # Verify both PERSON and VEHICLE categories were detected in real image
    assert "PERSON" in categories_detected
    assert "VEHICLE" in categories_detected
    assert "person" in classes_detected

    # Render annotations and save snapshot
    annotated = detector.annotate(frame, detections)
    assert annotated.shape == frame.shape

    output_dir = tmp_path / "snapshots"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "test_multi_class_detection_output.jpg"

    cv2.imwrite(str(output_path), annotated)
    assert output_path.exists(), f"Annotated image was not written to {output_path}"
    assert output_path.stat().st_size > 10000, "Annotated image file size is suspiciously small"


def test_category_filtering_toggle(detector: YOLODetector, sample_image_path: Path) -> None:
    """Verify category group filter allows operators to toggle vehicle vs. person monitoring."""
    frame = cv2.imread(str(sample_image_path))
    assert frame is not None

    # Filter 1: Only PERSON category
    detector.set_enabled_categories(["PERSON"])
    person_only_dets = detector.detect(frame)
    assert len(person_only_dets) > 0
    for det in person_only_dets:
        assert det.category == "PERSON"
        assert det.class_id == 0

    # Filter 2: Only VEHICLE category
    detector.set_enabled_categories(["VEHICLE"])
    vehicle_only_dets = detector.detect(frame)
    assert len(vehicle_only_dets) > 0
    for det in vehicle_only_dets:
        assert det.category == "VEHICLE"
        assert det.class_id in [1, 2, 3, 5, 7]

    # Filter 3: Reset to all categories
    detector.set_enabled_categories(None)
    all_dets = detector.detect(frame)
    assert len(all_dets) == len(person_only_dets) + len(vehicle_only_dets)


def test_class_specific_threshold_filtering(detector: YOLODetector, sample_image_path: Path) -> None:
    """Verify class-specific confidence thresholds override global threshold."""
    frame = cv2.imread(str(sample_image_path))
    assert frame is not None

    # Set very high threshold (0.99) for person (class 0)
    detector.class_thresholds[0] = 0.99
    detector.set_enabled_categories(None)
    dets_high_person = detector.detect(frame)

    # All person detections below 0.99 should be filtered out
    for det in dets_high_person:
        if det.class_id == 0:
            assert det.confidence >= 0.99

    # Reset threshold back to standard
    detector.class_thresholds[0] = 0.35


def test_empty_frame_handling(detector: YOLODetector) -> None:
    """Verify graceful handling of empty or None frames."""
    assert detector.detect(None) == []
    empty_frame = np.zeros((0, 0, 3), dtype=np.uint8)
    assert detector.detect(empty_frame) == []


def test_detector_metadata_warmup_metrics_and_cuda_fallback(monkeypatch: pytest.MonkeyPatch, project_root: Path) -> None:
    """Model identity contains artifact metadata only; unavailable CUDA falls back cleanly."""
    class FakeModel:
        names = {0: "person"}

        def to(self, device: str) -> "FakeModel":
            self.device = device
            return self

        def __call__(self, **kwargs: object) -> list:
            return []

    monkeypatch.setattr("src.detection.detector.YOLO", lambda _path: FakeModel())
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    detector = YOLODetector(
        model_path=str(project_root / "models" / "pretrained" / "yolo11n.pt"),
        device="cuda:0",
        imgsz=32,
    )

    assert detector.device == "cpu"
    assert detector.metadata.model_name == "yolo11n.pt"
    assert len(detector.metadata.sha256) == 64
    assert "path" not in detector.metadata.__dict__
    assert detector.warmup_seconds >= 0
    assert detector.detect(np.zeros((32, 32, 3), dtype=np.uint8)) == []
    metrics = detector.performance_metrics()
    assert metrics["inference_count"] == 1
    assert metrics["last_inference_seconds"] >= 0
