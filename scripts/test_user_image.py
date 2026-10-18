import sys
from pathlib import Path
import cv2
import json

# Ensure project root is in path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from src.detection.detector import YOLODetector

def main():
    img_path = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\846b3748-d694-4246-b0fe-86d498f1b4df\.user_uploaded\media_1792152256644.jpg")
    if not img_path.exists():
        print(f"Error: Image not found at {img_path}")
        return

    frame = cv2.imread(str(img_path))
    if frame is None:
        print("Error: Failed to read image with OpenCV")
        return

    h, w, c = frame.shape
    print(f"Image loaded successfully: {w}x{h}, {c} channels")

    # 1. Initialize detector from project config
    print("\n--- Initializing Aegis Perimeter YOLODetector ---")
    detector = YOLODetector.from_config()
    print(f"Primary model: {detector.model_path}")
    print(f"Confidence threshold: {detector.confidence_threshold}")
    print(f"Device: {detector.device}")

    # Run detection with standard detector
    detections = detector.detect(frame)
    print(f"\nStandard Detections count: {len(detections)}")
    for i, d in enumerate(detections):
        print(f"  [{i+1}] Category: {d.category} | Class: {d.class_name} ({d.class_id}) | Conf: {d.confidence:.2%} | Box: {[round(x, 1) for x in d.box]}")

    # If nothing detected at default threshold, let's also test raw model across classes with lower conf to see what YOLO sees
    if len(detections) == 0:
        print("\nTesting with lower confidence thresholds (0.10)...")
        raw_results = detector.model(frame, conf=0.10, verbose=False)
        for r in raw_results:
            for box in r.boxes:
                cls_id = int(box.cls[0])
                conf = float(box.conf[0])
                cname = detector.names.get(cls_id, str(cls_id))
                xy = [round(float(v), 1) for v in box.xyxy[0]]
                print(f"  Raw detection -> Class: {cname} ({cls_id}) | Conf: {conf:.2%} | Box: {xy}")

    # Annotate frame
    annotated = detector.annotate(frame, detections)

    # Save output
    out_dir = project_root / "outputs"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / "detected_army_man.jpg"
    cv2.imwrite(str(out_path), annotated)
    print(f"\nSaved annotated image to: {out_path}")

    # Also save to conversation artifacts directory for direct user viewing
    artifact_dir = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\846b3748-d694-4246-b0fe-86d498f1b4df")
    if artifact_dir.exists():
        artifact_out = artifact_dir / "detected_army_man.jpg"
        cv2.imwrite(str(artifact_out), annotated)
        print(f"Saved artifact image to: {artifact_out}")

if __name__ == "__main__":
    main()
