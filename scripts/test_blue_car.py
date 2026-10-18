import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

import cv2
from src.detection.detector import YOLODetector
from src.utils.config_loader import load_settings

settings = load_settings()
detector = YOLODetector.from_config(settings)

img_path = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\f4da6ee0-245b-47c8-88c5-83b641fa504c\.user_uploaded\media_1791989525050.png")
print(f"[*] Testing Blue Car Image: {img_path.name}")
img = cv2.imread(str(img_path))

dets = detector.detect(img)
print(f"\n--- TACTICAL SYSTEM PIPELINE DETECTIONS ---")
print(f"Total Detections: {len(dets)}")
for d in dets:
    print(f" -> Found: {d.class_name.upper()} (Class {d.class_id}, Category: {d.category}) with Confidence: {d.confidence*100:.1f}% | Box: {d.box}")

# Also test raw model with lower confidence if nothing found
if len(dets) == 0:
    from ultralytics import YOLO
    raw_model = YOLO("models/pretrained/yolo11n.pt")
    res = raw_model.predict(img, conf=0.15, verbose=False)
    print("\n--- RAW DETECTIONS (conf > 0.15) ---")
    for r in res:
        for b in r.boxes:
            cid = int(b.cls[0].item())
            cname = raw_model.names[cid]
            cconf = float(b.conf[0].item())
            print(f" -> Raw: {cname.upper()} ({cconf*100:.1f}%)")
