import cv2
from pathlib import Path
import sys

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

from src.cameras.pipeline_coordinator import PipelineCoordinator
from src.detection.detector import YOLODetector
from src.utils.config_loader import load_settings

settings = load_settings()
detector = YOLODetector.from_config(settings)
coordinator = PipelineCoordinator()

img_path = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\f4da6ee0-245b-47c8-88c5-83b641fa504c\.user_uploaded\media_1791989525050.png")
img = cv2.imread(str(img_path))
dets = detector.detect(img)

for d in dets:
    color = coordinator._estimate_vehicle_color(img, d.box)
    print(f"Vehicle: {d.class_name.upper()} | Confidence: {d.confidence*100:.1f}% | Detected Color: {color.upper()}")
