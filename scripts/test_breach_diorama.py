import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

import cv2
from ultralytics import YOLO

p = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\f4da6ee0-245b-47c8-88c5-83b641fa504c\.user_uploaded\media_1791992962893.jpg")
img = cv2.imread(str(p))
print("Image shape:", img.shape)

model = YOLO("models/pretrained/yolo11n.pt")
res = model.predict(img, conf=0.15, verbose=False)

for r in res:
    print(f"Total raw detections (conf >= 0.15): {len(r.boxes)}")
    for b in r.boxes:
        cid = int(b.cls[0].item())
        cname = model.names[cid]
        conf = float(b.conf[0].item())
        coords = [round(v, 1) for v in b.xyxy[0].tolist()]
        print(f" -> Found: {cname.upper()} (Class {cid}) with Confidence: {conf * 100:.1f}% | Box: {coords}")
