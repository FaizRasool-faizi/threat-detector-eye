"""Optional live license-plate detection and OCR adapter."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
from src.utils.config_loader import get_project_root


class LivePlateReader:
    """Run FastALPR on live BGR frames when its optional dependencies are installed."""

    def __init__(self, ocr_model: str = "cct-xs-v2-global-model") -> None:
        # Store auto-downloaded weights inside the project workspace, whose path is writable.
        cache_root = get_project_root() / "outputs" / "models"
        import open_image_models.detection.core.hub as detector_hub
        import fast_plate_ocr.inference.hub as ocr_hub

        detector_hub.MODEL_CACHE_DIR = cache_root / "license-plate-detector"
        ocr_hub.MODEL_CACHE_DIR = cache_root / "license-plate-ocr"
        from fast_alpr import ALPR

        self._alpr = ALPR(
            detector_model="yolo-v9-t-384-license-plate-end2end",
            detector_conf_thresh=0.4,
            ocr_model=ocr_model,
            ocr_device="auto",
        )

    def predict(self, frame: np.ndarray) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for result in self._alpr.predict(frame):
            bbox = result.detection.bounding_box
            ocr = result.ocr
            if ocr is None or not ocr.text:
                continue
            confidence = ocr.confidence
            if isinstance(confidence, list):
                confidence = sum(confidence) / len(confidence) if confidence else 0.0
            rows.append({
                "plate_number": str(ocr.text).strip(),
                "confidence": round(float(confidence), 3),
                "box": [int(bbox.x1), int(bbox.y1), int(bbox.x2), int(bbox.y2)],
                "region": ocr.region,
            })
        return rows
