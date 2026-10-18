import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

import cv2
from ultralytics import YOLO

# Load base YOLO11n
model = YOLO("models/pretrained/yolo11n.pt")

img_path = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\f4da6ee0-245b-47c8-88c5-83b641fa504c\.user_uploaded\media_1791989013552.jpg")
print(f"[*] Testing Tank Image: {img_path.name}")
img = cv2.imread(str(img_path))

# Run raw prediction at low confidence threshold (0.15) to see everything YOLO perceives
results = model.predict(img, conf=0.15, verbose=False)

print("\n--- RAW YOLO11n DETECTIONS ---")
for r in results:
    boxes = r.boxes
    if len(boxes) == 0:
        print("No objects detected above 15% threshold.")
    for b in boxes:
        cls_id = int(b.cls[0].item())
        cls_name = model.names[cls_id]
        conf = float(b.conf[0].item())
        coords = [round(v, 1) for v in b.xyxy[0].tolist()]
        print(f" -> Found: {cls_name.upper()} (Class {cls_id}) with Confidence: {conf * 100:.1f}% | Box: {coords}")

# Also test through our YOLODetector wrapper to see what our system pipeline produces
from src.detection.detector import YOLODetector
from src.utils.config_loader import load_settings

settings = load_settings()
detector = YOLODetector.from_config(settings)
pipeline_dets = detector.detect(img)
print(f"\n--- TACTICAL SYSTEM PIPELINE DETECTIONS (Configured Thresholds) ---")
print(f"Total Pipeline Detections: {len(pipeline_dets)}")
for d in pipeline_dets:
    print(f" -> Category: {d.category} | Class: {d.class_name.upper()} | Conf: {d.confidence*100:.1f}%")
