import cv2
from pathlib import Path
import sys

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

from src.detection.detector import YOLODetector
from src.utils.config_loader import load_settings

settings = load_settings()
detector = YOLODetector.from_config(settings)

img_path = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\f4da6ee0-245b-47c8-88c5-83b641fa504c\.user_uploaded\media_1791988439460.jpg")
img = cv2.imread(str(img_path))

dets = detector.detect(img)
for d in dets:
    x1, y1, x2, y2 = [int(v) for v in d.box]
    cv2.rectangle(img, (x1, y1), (x2, y2), (50, 178, 255), 4) # Cyan for vehicle
    label = f"{d.class_name.upper()} {d.confidence*100:.1f}%"
    cv2.putText(img, label, (x1, max(30, y1 - 10)), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (50, 178, 255), 2)

out_dir = root / "outputs" / "screenshots"
out_dir.mkdir(parents=True, exist_ok=True)
out_file = out_dir / "user_toy_car_detected.jpg"
cv2.imwrite(str(out_file), img)
print(f"[✓] Saved annotated test image to: {out_file}")
