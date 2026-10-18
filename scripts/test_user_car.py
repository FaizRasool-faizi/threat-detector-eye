import sys
from pathlib import Path

# Add project root to path
root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

import cv2
from src.detection.detector import YOLODetector
from src.utils.config_loader import load_settings

settings = load_settings()
detector = YOLODetector.from_config(settings)

img_paths = [
    Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\f4da6ee0-245b-47c8-88c5-83b641fa504c\.user_uploaded\media_1791988439460.jpg"),
    Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\f4da6ee0-245b-47c8-88c5-83b641fa504c\.user_uploaded\media_1791988449610.jpg"),
]

for idx, p in enumerate(img_paths, start=1):
    print(f"\n--- Testing Image {idx}: {p.name} ---")
    if not p.exists():
        print(f"[!] File not found: {p}")
        continue
    img = cv2.imread(str(p))
    if img is None:
        print("[!] Could not read image")
        continue

    dets = detector.detect(img)
    print(f"Total Detections: {len(dets)}")
    for d in dets:
        print(f" -> Found: {d.class_name.upper()} (Class {d.class_id}, Category: {d.category}) with Confidence: {d.confidence * 100:.1f}% | Box: {d.box}")
