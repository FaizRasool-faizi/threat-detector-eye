"""Modular Object Detector Wrapper using Ultralytics YOLO with GPU acceleration."""

from dataclasses import dataclass
import hashlib
import logging
from pathlib import Path
from time import perf_counter
from typing import Any, Dict, List, Optional, Set, Tuple

import cv2
import numpy as np
import torch
from ultralytics import YOLO

from src.utils.config_loader import get_project_root, load_settings

logger = logging.getLogger(__name__)

# Default tactical category groupings (COCO 80 classes + custom firearm weights)
DEFAULT_CATEGORIES: Dict[str, List[int]] = {
    "PERSON": [0],
    "VEHICLE": [1, 2, 3, 5, 7],  # bicycle, car, motorcycle, bus, truck
    "OBJECT": [24, 26, 28],      # backpack, handbag, suitcase
    "WEAPON": [43, 100],         # 43: knife (COCO); 100: gun/firearm (custom weapon model)
    "DRONE": [4],                # 4: airplane / drone / UAV
}

# Tactical color palette per category (BGR format)
DEFAULT_CATEGORY_COLORS: Dict[str, Tuple[int, int, int]] = {
    "PERSON": (0, 255, 0),        # Vibrant Green
    "VEHICLE": (255, 178, 50),    # Cyan / Electric Blue
    "OBJECT": (0, 165, 255),      # Amber / Orange
    "WEAPON": (0, 0, 255),        # Crimson Red for Lethal Threat
    "DRONE": (255, 0, 255),       # Vibrant Magenta for Airspace Threat
    "FRIENDLY": (0, 220, 0),      # Tactical Green for Whitelisted Security
    "HOSTILE": (0, 0, 255),       # Crimson Red for Intruder / Threat
}


@dataclass
class Detection:
    """Structured representation of a single detected object."""

    box: Tuple[float, float, float, float]  # (x1, y1, x2, y2)
    confidence: float
    class_id: int
    class_name: str
    bottom_center: Tuple[float, float]  # (x, y) reference point for zone testing
    category: str = "PERSON"

    @property
    def x1(self) -> float:
        return self.box[0]

    @property
    def y1(self) -> float:
        return self.box[1]

    @property
    def x2(self) -> float:
        return self.box[2]

    @property
    def y2(self) -> float:
        return self.box[3]

    @property
    def width(self) -> float:
        return self.box[2] - self.box[0]

    @property
    def height(self) -> float:
        return self.box[3] - self.box[1]


@dataclass(frozen=True)
class ModelMetadata:
    """Privacy-safe identity for the local model artifact."""

    model_name: str
    sha256: str
    framework: str
    framework_version: str


class YOLODetector:
    """Production-grade YOLO detector wrapper for perimeter situational awareness."""

    def __init__(
        self,
        model_path: str = "models/pretrained/yolo11n.pt",
        confidence_threshold: float = 0.35,
        iou_threshold: float = 0.45,
        target_classes: Optional[List[int]] = None,
        imgsz: int = 640,
        device: Optional[str] = None,
        class_thresholds: Optional[Dict[Any, float]] = None,
        categories: Optional[Dict[str, List[int]]] = None,
        enabled_categories: Optional[List[str]] = None,
        weapon_model_path: Optional[str] = "models/custom/weapon_yolov8n.pt",
        weapon_confidence_threshold: float = 0.35,
        warmup: bool = True,
    ) -> None:
        """Initialize the detector.

        Args:
            model_path: Path to YOLO weights (.pt) or model identifier.
            confidence_threshold: Minimum confidence score to accept detection.
            iou_threshold: NMS IoU threshold.
            target_classes: List of class IDs to filter (e.g. [0, 1, 2, 3, 5, 7, 24, 26, 28, 43]). None = all.
            imgsz: Inference input dimension.
            device: Target execution device ('cuda:0', 'cuda', 'cpu').
            class_thresholds: Optional dictionary mapping class_id -> custom confidence threshold.
            categories: Optional dictionary mapping category name -> list of class_ids.
            enabled_categories: Optional list of category names to actively track (e.g. ['PERSON', 'VEHICLE', 'WEAPON']).
            weapon_model_path: Optional path to dedicated firearm/weapon detector (.pt).
            weapon_confidence_threshold: Minimum confidence score for weapon model.
            warmup: Run GPU warmup pass.

        Raises:
            FileNotFoundError: If model_path file does not exist locally and is not a valid identifier.
            RuntimeError: If CUDA device is requested but unavailable.
        """
        self.confidence_threshold = confidence_threshold
        self.iou_threshold = iou_threshold
        self.target_classes = target_classes
        self.imgsz = imgsz
        self.weapon_confidence_threshold = weapon_confidence_threshold

        # Class-specific confidence thresholds (e.g., higher for bags to avoid false alarms)
        self.class_thresholds: Dict[int, float] = {}
        if class_thresholds:
            self.class_thresholds = {int(k): float(v) for k, v in class_thresholds.items()}

        # Category mapping (PERSON, VEHICLE, OBJECT, WEAPON)
        self.categories: Dict[str, List[int]] = (
            {k: list(v) for k, v in categories.items()} if categories else DEFAULT_CATEGORIES.copy()
        )

        # Active category filter (None = all categories enabled)
        self.enabled_categories: Optional[Set[str]] = (
            set(enabled_categories) if enabled_categories is not None else None
        )

        # Resolve primary model path
        path = Path(model_path)
        if not path.is_absolute():
            path = get_project_root() / path
        self.model_path = path

        if not self.model_path.exists():
            raise FileNotFoundError(f"YOLO model weights not found at: {self.model_path}")

        # CUDA is preferred when requested, but lack of CUDA should degrade to CPU.
        self.device = self._resolve_device(device)

        # Load YOLO model onto designated device
        try:
            self.model = YOLO(str(self.model_path))
            self.model.to(self.device)
        except Exception as e:
            if self.device == "cpu":
                raise RuntimeError(f"Failed to load YOLO model onto device '{self.device}': {e}") from e
            try:
                self.device = "cpu"
                self.model = YOLO(str(self.model_path))
                self.model.to(self.device)
            except Exception as cpu_error:
                raise RuntimeError(
                    f"Failed to load YOLO model on CUDA ({e}) and CPU ({cpu_error})"
                ) from cpu_error

        # Cache class names mapping
        self.names: Dict[int, str] = self.model.names if hasattr(self.model, "names") else {}
        self.metadata = ModelMetadata(
            model_name=self.model_path.name,
            sha256=self._sha256_file(self.model_path),
            framework="ultralytics",
            framework_version=str(getattr(__import__("ultralytics"), "__version__", "unknown")),
        )

        # Dedicated firearm/gun model (optional secondary detector)
        self.weapon_model: Optional[YOLO] = None
        if weapon_model_path:
            w_path = Path(weapon_model_path)
            if not w_path.is_absolute():
                w_path = get_project_root() / w_path
            if w_path.exists():
                try:
                    self.weapon_model = YOLO(str(w_path))
                    self.weapon_model.to(self.device)
                    logger.info("Loaded specialized weapon detection model from %s on %s", w_path, self.device)
                except Exception as w_exc:
                    logger.warning("Could not load weapon model %s: %s", w_path, w_exc)

        self.inference_count = 0
        self.total_inference_seconds = 0.0
        self.last_inference_seconds = 0.0
        self.warmup_seconds = 0.0
        if warmup:
            self.warmup()

    @staticmethod
    def _sha256_file(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as model_file:
            for chunk in iter(lambda: model_file.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def warmup(self) -> float:
        """Run one zero-image inference to initialize the model/device kernels."""
        sample = np.zeros((self.imgsz, self.imgsz, 3), dtype=np.uint8)
        started = perf_counter()
        self.model(
            source=sample,
            conf=self.confidence_threshold,
            iou=self.iou_threshold,
            classes=self.target_classes,
            imgsz=self.imgsz,
            device=self.device,
            verbose=False,
        )
        if self.weapon_model is not None:
            try:
                self.weapon_model(source=sample, conf=self.weapon_confidence_threshold, device=self.device, verbose=False)
            except Exception:
                pass
        self.warmup_seconds = perf_counter() - started
        return self.warmup_seconds

    def performance_metrics(self) -> Dict[str, Any]:
        """Return aggregate inference timing without retaining frames or detections."""
        return {
            "device": self.device,
            "inference_count": self.inference_count,
            "last_inference_seconds": self.last_inference_seconds,
            "mean_inference_seconds": (
                self.total_inference_seconds / self.inference_count if self.inference_count else 0.0
            ),
            "warmup_seconds": self.warmup_seconds,
        }

    def _resolve_device(self, requested_device: Optional[str]) -> str:
        """Determine and validate the execution device."""
        if requested_device is None:
            return "cuda:0" if torch.cuda.is_available() else "cpu"

        req = requested_device.lower()
        if "cuda" in req:
            if not torch.cuda.is_available():
                return "cpu"
            return requested_device
        return "cpu"

    def get_category_for_class(self, class_id: int, class_name: str = "") -> str:
        """Resolve high-level tactical category for a given class ID or class name."""
        c_lower = class_name.lower()
        if class_id == 100 or class_id == 43 or any(w in c_lower for w in ["gun", "handgun", "pistol", "rifle", "firearm", "knife", "blade", "weapon"]):
            return "WEAPON"
        if class_id == 4 or any(w in c_lower for w in ["drone", "uav", "airplane", "quadcopter"]):
            return "DRONE"
        for cat_name, ids in self.categories.items():
            if class_id in ids:
                return cat_name
        return "UNKNOWN"

    def set_enabled_categories(self, categories: Optional[List[str]]) -> None:
        """Dynamically configure category filter for detection (e.g. toggle VEHICLE vs PERSON)."""
        self.enabled_categories = set(categories) if categories is not None else None

    @classmethod
    def from_config(cls, settings: Optional[Dict[str, Any]] = None) -> "YOLODetector":
        """Instantiate detector using application configuration settings."""
        if settings is None:
            settings = load_settings()

        hardware_cfg = settings.get("hardware", {})
        det_cfg = settings.get("detection", {})

        return cls(
            model_path=det_cfg.get("model_path", "models/pretrained/yolo11n.pt"),
            confidence_threshold=float(det_cfg.get("confidence_threshold", 0.35)),
            iou_threshold=float(det_cfg.get("iou_threshold", 0.45)),
            target_classes=det_cfg.get("target_classes", [0, 1, 2, 3, 5, 7, 24, 26, 28, 43]),
            imgsz=int(det_cfg.get("imgsz", 640)),
            device=hardware_cfg.get("device", "cuda:0"),
            class_thresholds=det_cfg.get("class_thresholds"),
            categories=det_cfg.get("categories"),
            enabled_categories=det_cfg.get("enabled_categories"),
            weapon_model_path=det_cfg.get("weapon_model_path", "models/custom/weapon_yolov8n.pt"),
            weapon_confidence_threshold=float(det_cfg.get("weapon_confidence_threshold", 0.35)),
            warmup=bool(det_cfg.get("warmup", True)),
        )

    def detect(self, frame: np.ndarray) -> List[Detection]:
        """Perform object detection on a single image or video frame.

        Args:
            frame: Input BGR image (numpy ndarray).

        Returns:
            List of structured Detection objects.
        """
        if frame is None or frame.size == 0:
            return []

        # Find the lowest confidence threshold required across targeted classes
        lowest_conf = self.confidence_threshold
        if self.class_thresholds:
            lowest_conf = min(lowest_conf, min(self.class_thresholds.values()))

        started = perf_counter()
        results = self.model(
            source=frame,
            conf=lowest_conf,
            iou=self.iou_threshold,
            classes=self.target_classes,
            imgsz=self.imgsz,
            device=self.device,
            verbose=False,
        )
        self.last_inference_seconds = perf_counter() - started
        self.inference_count += 1
        self.total_inference_seconds += self.last_inference_seconds

        detections: List[Detection] = []
        if results and len(results) > 0:
            first_res = results[0]
            boxes = first_res.boxes
            if boxes is not None and len(boxes) > 0:
                xyxy = boxes.xyxy.cpu().numpy()
                confs = boxes.conf.cpu().numpy()
                cls_ids = boxes.cls.cpu().numpy().astype(int)

                for i in range(len(xyxy)):
                    cid = int(cls_ids[i])
                    conf = float(confs[i])
                    cname = self.names.get(cid, str(cid))

                    # 1. Enforce class-specific confidence threshold override
                    req_thresh = self.class_thresholds.get(cid, self.confidence_threshold)
                    if conf < req_thresh:
                        continue

                    # 2. Resolve category group
                    category = self.get_category_for_class(cid, cname)

                    # 3. Filter by enabled categories if configured
                    if self.enabled_categories is not None and category not in self.enabled_categories:
                        continue

                    x1, y1, x2, y2 = [float(v) for v in xyxy[i]]
                    bottom_center = ((x1 + x2) / 2.0, y2)

                    detections.append(
                        Detection(
                            box=(x1, y1, x2, y2),
                            confidence=conf,
                            class_id=cid,
                            class_name=cname,
                            bottom_center=bottom_center,
                            category=category,
                        )
                    )

        # 4. Secondary weapon model inference for dedicated firearm/gun detection
        if (
            self.weapon_model is not None
            and (self.enabled_categories is None or "WEAPON" in self.enabled_categories)
        ):
            try:
                w_results = self.weapon_model(
                    source=frame,
                    conf=self.weapon_confidence_threshold,
                    device=self.device,
                    verbose=False,
                )
                if w_results and len(w_results) > 0 and w_results[0].boxes is not None:
                    w_boxes = w_results[0].boxes
                    w_xyxy = w_boxes.xyxy.cpu().numpy()
                    w_confs = w_boxes.conf.cpu().numpy()
                    for j in range(len(w_xyxy)):
                        w_conf = float(w_confs[j])
                        if w_conf < self.weapon_confidence_threshold:
                            continue
                        wx1, wy1, wx2, wy2 = [float(v) for v in w_xyxy[j]]
                        w_bc = ((wx1 + wx2) / 2.0, wy2)
                        detections.append(
                            Detection(
                                box=(wx1, wy1, wx2, wy2),
                                confidence=w_conf,
                                class_id=100,
                                class_name="gun",
                                bottom_center=w_bc,
                                category="WEAPON",
                            )
                        )
            except Exception as w_err:
                logger.debug("Weapon detector step error: %s", w_err)

        return detections

    def annotate(
        self,
        frame: np.ndarray,
        detections: List[Detection],
        draw_reference_points: bool = True,
        color: Optional[Tuple[int, int, int]] = None,
    ) -> np.ndarray:
        """Render detection boxes, tactical category badges, labels, and bottom-center reference points."""
        annotated = frame.copy()

        for det in detections:
            det_color = (
                color if color is not None else DEFAULT_CATEGORY_COLORS.get(det.category, (0, 255, 0))
            )
            x1, y1, x2, y2 = [int(round(v)) for v in det.box]
            cv2.rectangle(annotated, (x1, y1), (x2, y2), det_color, 2)

            label = f"{det.category}: {det.class_name} {det.confidence:.2f}"
            (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
            cv2.rectangle(
                annotated,
                (x1, max(0, y1 - th - baseline - 4)),
                (x1 + tw + 6, max(th + baseline + 4, y1)),
                det_color,
                -1,
            )
            cv2.putText(
                annotated,
                label,
                (x1 + 3, max(th, y1 - 4)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (0, 0, 0),
                1,
                cv2.LINE_AA,
            )

            if draw_reference_points:
                bx, by = int(round(det.bottom_center[0])), int(round(det.bottom_center[1]))
                cv2.circle(annotated, (bx, by), 4, (0, 0, 255), -1)  # Red dot for zone reference

        return annotated
