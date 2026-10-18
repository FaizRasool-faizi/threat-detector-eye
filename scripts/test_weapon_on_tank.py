from pathlib import Path
from ultralytics import YOLO
import cv2

weapon_model_path = Path("models/custom/weapon_yolov8n.pt")
img_path = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\f4da6ee0-245b-47c8-88c5-83b641fa504c\.user_uploaded\media_1791989013552.jpg")

if weapon_model_path.exists():
    w_model = YOLO(str(weapon_model_path))
    res = w_model.predict(str(img_path), conf=0.15, verbose=False)
    print("--- CUSTOM WEAPON MODEL PREDICTIONS ---")
    for r in res:
        for b in r.boxes:
            c_id = int(b.cls[0].item())
            c_name = w_model.names[c_id]
            conf = float(b.conf[0].item())
            print(f" -> Found Weapon: {c_name.upper()} ({conf*100:.1f}%)")
else:
    print("No weapon model at path")
