"""Modular Object Detector Wrapper using Ultralytics YOLO with GPU acceleration."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
import torch
from ultralytics import YOLO

from src.utils.config_loader import get_project_root, load_settings


@dataclass
class Detection:
    """Structured representation of a single detected object."""

    box: Tuple[float, float, float, float]  # (x1, y1, x2, y2)
    confidence: float
    class_id: int
    class_name: str
    bottom_center: Tuple[float, float]  # (x, y) reference point for zone testing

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
    ) -> None:
        """Initialize the detector.

        Args:
            model_path: Path to YOLO weights (.pt) or model identifier.
            confidence_threshold: Minimum confidence score to accept detection.
            iou_threshold: NMS IoU threshold.
            target_classes: List of class IDs to filter (e.g. [0] for person). None = all.
            imgsz: Inference input dimension.
            device: Target execution device ('cuda:0', 'cuda', 'cpu').

        Raises:
            FileNotFoundError: If model_path file does not exist locally and is not a valid identifier.
            RuntimeError: If CUDA device is requested but unavailable.
        """
        self.confidence_threshold = confidence_threshold
        self.iou_threshold = iou_threshold
        self.target_classes = target_classes
        self.imgsz = imgsz

        # Resolve model path
        path = Path(model_path)
        if not path.is_absolute():
            path = get_project_root() / path
        self.model_path = path

        if not self.model_path.exists():
            raise FileNotFoundError(f"YOLO model weights not found at: {self.model_path}")

        # Validate and resolve device
        self.device = self._resolve_device(device)

        # Load YOLO model onto designated device
        try:
            self.model = YOLO(str(self.model_path))
            self.model.to(self.device)
        except Exception as e:
            raise RuntimeError(f"Failed to load YOLO model onto device '{self.device}': {e}") from e

        # Cache class names mapping
        self.names: Dict[int, str] = self.model.names if hasattr(self.model, "names") else {}

    def _resolve_device(self, requested_device: Optional[str]) -> str:
        """Determine and validate the execution device."""
        if requested_device is None:
            return "cuda:0" if torch.cuda.is_available() else "cpu"

        req = requested_device.lower()
        if "cuda" in req:
            if not torch.cuda.is_available():
                raise RuntimeError(
                    f"CUDA device '{requested_device}' was requested, but torch.cuda.is_available() is False. "
                    "Ensure NVIDIA drivers and CUDA-enabled PyTorch are installed."
                )
            return requested_device
        return "cpu"

    @classmethod
    def from_config(cls, settings: Optional[Dict[str, Any]] = None) -> "YOLODetector":
        """Instantiate detector using application configuration settings."""
        if settings is None:
            settings = load_settings()

        hardware_cfg = settings.get("hardware", {})
        det_cfg = settings.get("detection", {})

        return cls(
            model_path=det_cfg.get("model_path", "models/pretrained/yolo11n.pt"),
            confidence_threshold=det_cfg.get("confidence_threshold", 0.35),
            iou_threshold=det_cfg.get("iou_threshold", 0.45),
            target_classes=det_cfg.get("target_classes", [0]),
            imgsz=det_cfg.get("imgsz", 640),
            device=hardware_cfg.get("device", "cuda:0"),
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

        results = self.model(
            source=frame,
            conf=self.confidence_threshold,
            iou=self.iou_threshold,
            classes=self.target_classes,
            imgsz=self.imgsz,
            device=self.device,
            verbose=False,
        )

        detections: List[Detection] = []
        if not results:
            return detections

        first_res = results[0]
        boxes = first_res.boxes
        if boxes is None or len(boxes) == 0:
            return detections

        xyxy = boxes.xyxy.cpu().numpy()
        confs = boxes.conf.cpu().numpy()
        cls_ids = boxes.cls.cpu().numpy().astype(int)

        for i in range(len(xyxy)):
            x1, y1, x2, y2 = [float(v) for v in xyxy[i]]
            conf = float(confs[i])
            cid = int(cls_ids[i])
            cname = self.names.get(cid, str(cid))
            bottom_center = ((x1 + x2) / 2.0, y2)

            detections.append(
                Detection(
                    box=(x1, y1, x2, y2),
                    confidence=conf,
                    class_id=cid,
                    class_name=cname,
                    bottom_center=bottom_center,
                )
            )

        return detections

    def annotate(
        self,
        frame: np.ndarray,
        detections: List[Detection],
        draw_reference_points: bool = True,
        color: Tuple[int, int, int] = (0, 255, 0),
    ) -> np.ndarray:
        """Render detection boxes, labels, and bottom-center reference points on a frame."""
        annotated = frame.copy()

        for det in detections:
            x1, y1, x2, y2 = [int(round(v)) for v in det.box]
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

            label = f"{det.class_name} {det.confidence:.2f}"
            (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(
                annotated,
                (x1, max(0, y1 - th - baseline - 4)),
                (x1 + tw + 4, max(th + baseline + 4, y1)),
                color,
                -1,
            )
            cv2.putText(
                annotated,
                label,
                (x1 + 2, max(th, y1 - 4)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 0, 0),
                1,
                cv2.LINE_AA,
            )

            if draw_reference_points:
                bx, by = int(round(det.bottom_center[0])), int(round(det.bottom_center[1]))
                cv2.circle(annotated, (bx, by), 4, (0, 0, 255), -1)  # Red dot for zone reference

        return annotated
