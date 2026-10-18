import cv2
from pathlib import Path
from ultralytics import YOLO

p = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\f4da6ee0-245b-47c8-88c5-83b641fa504c\.user_uploaded\media_1791990488142.jpg")
img = cv2.imread(str(p))
print("Top-down shape:", img.shape)

model = YOLO("models/pretrained/yolo11n.pt")

for rot, name in [(img, "Original"), (cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE), "90_CW"), (cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE), "90_CCW")]:
    res = model.predict(rot, conf=0.15, verbose=False)
    for r in res:
        for b in r.boxes:
            cid = int(b.cls[0].item())
            cname = model.names[cid]
            conf = float(b.conf[0].item())
            print(f"[{name}] -> {cname.upper()} ({conf*100:.1f}%) | Box: {[round(v, 1) for v in b.xyxy[0].tolist()]}")
