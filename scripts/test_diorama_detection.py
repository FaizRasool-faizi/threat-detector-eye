import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

import cv2
from src.detection.detector import YOLODetector
from src.utils.config_loader import load_settings

settings = load_settings()
detector = YOLODetector.from_config(settings)

for fname in ["media_1791990488142.jpg", "media_1791990495362.jpg"]:
    p = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\f4da6ee0-245b-47c8-88c5-83b641fa504c\.user_uploaded") / fname
    print(f"\n==========================================")
    print(f"Testing Diorama Photo: {fname}")
    print(f"==========================================")
    img = cv2.imread(str(p))
    if img is None:
        print("[!] Could not load image")
        continue

    dets = detector.detect(img)
    print(f"Total Detections Found: {len(dets)}")
    for d in dets:
        print(f" -> Class: {d.class_name.upper()} | Category: {d.category} | Confidence: {d.confidence*100:.1f}% | Box: {[round(x,1) for x in d.box]}")
