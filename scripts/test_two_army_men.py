import sys
from pathlib import Path
import cv2
import numpy as np

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from src.detection.detector import YOLODetector

def main():
    img_path = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\846b3748-d694-4246-b0fe-86d498f1b4df\.user_uploaded\media_1792153089263.png")
    if not img_path.exists():
        print(f"Error: {img_path} not found")
        return

    frame = cv2.imread(str(img_path))
    if frame is None:
        print("Error: Could not read image")
        return

    print("Image shape:", frame.shape)
    detector = YOLODetector.from_config()
    detections = detector.detect(frame)
    print(f"Detected {len(detections)} objects at default conf:")
    for i, d in enumerate(detections):
        print(f"[{i+1}] {d.category} - {d.class_name} ({d.confidence:.2%}) at {d.box}")

    # Let's also check raw detections with lower threshold
    print("\nRaw detections with conf=0.15:")
    raw = detector.model(frame, conf=0.15, verbose=False)
    for r in raw:
        for b in r.boxes:
            c_id = int(b.cls[0])
            conf = float(b.conf[0])
            c_name = detector.names.get(c_id, str(c_id))
            xy = [round(float(v), 1) for v in b.xyxy[0]]
            print(f"  {c_name} ({c_id}): {conf:.2%} at {xy}")

    # Let's inspect color profile of both soldiers
    # For any detected persons:
    for i, b in enumerate(raw[0].boxes):
        if int(b.cls[0]) == 0: # person
            x1, y1, x2, y2 = [int(v) for v in b.xyxy[0]]
            crop = frame[max(0, y1):min(frame.shape[0], y2), max(0, x1):min(frame.shape[1], x2)]
            if crop.size > 0:
                hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
                mean_hsv = np.mean(hsv, axis=(0, 1))
                mean_bgr = np.mean(crop, axis=(0, 1))
                print(f"\nPerson {i+1} Crop {crop.shape}: Mean BGR={mean_bgr.astype(int)}, Mean HSV={mean_hsv.astype(int)}")

if __name__ == "__main__":
    main()
