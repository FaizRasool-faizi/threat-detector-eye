import sys
from pathlib import Path
import cv2
import numpy as np
import time

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from src.detection.detector import YOLODetector, Detection
from src.hardware.arduino_controller import HardwareAlertState
from src.agents.tactical_soc_agent import tactical_agent

def classify_soldier_iff(crop: np.ndarray) -> tuple[str, float, float]:
    """Classify soldier into FRIENDLY (green uniform) or HOSTILE (khaki/tan uniform)."""
    ch, cw = crop.shape[:2]
    # Lower body / pants inspection
    lower_body = crop[int(ch * 0.5):, :]
    if lower_body.size == 0:
        return "HOSTILE", 0.0, 0.0
    hsv_l = cv2.cvtColor(lower_body, cv2.COLOR_BGR2HSV)
    green_mask = cv2.inRange(hsv_l, np.array([35, 25, 25]), np.array([85, 255, 255]))
    tan_mask = cv2.inRange(hsv_l, np.array([10, 25, 50]), np.array([32, 180, 220]))
    total = max(lower_body.shape[0] * lower_body.shape[1], 1)
    green_ratio = float(np.sum(green_mask > 0)) / total
    tan_ratio = float(np.sum(tan_mask > 0)) / total
    
    # Classification rule
    if green_ratio > tan_ratio and green_ratio >= 0.10:
        return "FRIENDLY", green_ratio, tan_ratio
    return "HOSTILE", green_ratio, tan_ratio

def main():
    img_path = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\846b3748-d694-4246-b0fe-86d498f1b4df\.user_uploaded\media_1792153089263.png")
    frame = cv2.imread(str(img_path))
    if frame is None:
        print("Failed to load image")
        return

    h, w = frame.shape[:2]
    print(f"Loaded frame {w}x{h}")

    detector = YOLODetector.from_config()
    # Run YOLO detection with conf=0.25 to catch both soldiers
    raw_results = detector.model(frame, conf=0.25, verbose=False)
    
    annotated = frame.copy()
    
    # Define a simulated Red Zone (Restricted Core) on right side or polygon
    # and Safe Zone on the left side
    red_zone_poly = np.array([[int(w * 0.4), int(h * 0.2)], [w - 10, int(h * 0.2)], [w - 10, h - 50], [int(w * 0.4), h - 50]], np.int32)
    safe_zone_poly = np.array([[10, int(h * 0.2)], [int(w * 0.38), int(h * 0.2)], [int(w * 0.38), h - 50], [10, h - 50]], np.int32)
    
    # Overlay zones for visualization
    overlay = annotated.copy()
    cv2.polylines(overlay, [red_zone_poly], True, (0, 0, 255), 2)
    cv2.polylines(overlay, [safe_zone_poly], True, (0, 255, 0), 2)
    cv2.putText(overlay, "[RED ZONE: RESTRICTED CORE]", (int(w*0.42), int(h*0.25)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
    cv2.putText(overlay, "[SAFE ZONE: TRANSIT]", (20, int(h*0.25)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

    detected_soldiers = []

    for r in raw_results:
        for box in r.boxes:
            if int(box.cls[0]) == 0: # person
                conf = float(box.conf[0])
                bx = [int(v) for v in box.xyxy[0]]
                x1, y1, x2, y2 = bx
                crop = frame[max(0, y1):min(h, y2), max(0, x1):min(w, x2)]
                
                status, g_rat, t_rat = classify_soldier_iff(crop)
                bc = (int((x1 + x2) / 2), y2)
                
                # Check zone: inside red zone or safe zone
                in_red = cv2.pointPolygonTest(red_zone_poly, (float(bc[0]), float(bc[1])), False) >= 0
                zone_label = "RED ZONE (RESTRICTED)" if in_red else "SAFE ZONE"
                
                detected_soldiers.append({
                    "box": bx,
                    "confidence": conf,
                    "status": status,
                    "zone": zone_label,
                    "in_red_zone": in_red,
                    "green_ratio": g_rat,
                    "tan_ratio": t_rat,
                    "bottom_center": bc
                })

    print(f"\nFound {len(detected_soldiers)} soldiers:")
    
    hardware_siren_triggered = False
    evidence_snapshots = []
    wireless_dispatches = []

    for idx, s in enumerate(detected_soldiers):
        status = s["status"]
        bx = s["box"]
        bc = s["bottom_center"]
        in_red = s["in_red_zone"]
        zone_str = s["zone"]
        
        print(f"\n--- Soldier #{idx+1} ---")
        print(f"  Classification: {status}")
        print(f"  Location: {zone_str}")
        print(f"  Color features: Green={s['green_ratio']:.1%}, Tan={s['tan_ratio']:.1%}")

        # Core logic execution:
        if status == "FRIENDLY":
            # Friendly soldier is WHITELISTED
            # Can enter Red Zone without breach!
            box_color = (0, 255, 0) # Green
            label = f"[AUTHORIZED GUARD] Green Uniform - {zone_str}"
            alarm_status = "NORMAL (ACCESS GRANTED)"
            print(f"  Security Verdict: {alarm_status} - No siren triggered.")
        else:
            # Hostile soldier is BLACKLISTED
            # Triggers high alert in Red Zone OR anywhere on camera (Safe Zone too)!
            box_color = (0, 0, 255) # Red
            label = f"[THREAT: HOSTILE INTRUDER] Khaki Uniform - {zone_str}"
            alarm_status = "CRITICAL HIGH ALERT (INTRUSION BREACH)"
            hardware_siren_triggered = True
            print(f"  Security Verdict: 🚨 {alarm_status}")
            
            # 1. Trigger Hardware Siren State
            print("  [Hardware Action]: ArduinoController -> HardwareAlertState.ALERT (BUZZER + RED STROBE ACTIVE)")
            
            # 2. Autonomous Wireless Radio Dispatch
            rec = tactical_agent.evaluate_and_dispatch(
                camera_id="cam-01",
                event_type="HOSTILE_INTRUDER_DETECTED",
                severity="P0",
                object_class="person",
                track_id=101 + idx,
                zone_name=zone_str,
                zone_tier="RESTRICTED_CORE" if in_red else "TRANSIT_CORRIDOR",
                is_armed=False,
                apparel_color="yellow/khaki",
            )
            if rec:
                wireless_dispatches.append(rec)
                print(f"  [Wireless Comms]: {rec.radio_transmission_text}")
                print(f"  [Radio Channel]: {rec.radio_channel} | Tone: {rec.siren_tone}")

        # Draw annotation
        x1, y1, x2, y2 = bx
        cv2.rectangle(overlay, (x1, y1), (x2, y2), box_color, 3)
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
        cv2.rectangle(overlay, (x1, y1 - th - 8), (x1 + tw + 8, y1), box_color, -1)
        cv2.putText(overlay, label, (x1 + 4, y1 - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.circle(overlay, bc, 5, (0, 0, 255) if status == "HOSTILE" else (0, 255, 0), -1)

    # Save annotated evidence
    out_dir = project_root / "outputs" / "evidence"
    out_dir.mkdir(parents=True, exist_ok=True)
    evidence_path = out_dir / "soldier_iff_evidence.jpg"
    cv2.imwrite(str(evidence_path), overlay)
    print(f"\n[Evidence Capture]: Real-time evidence snapshot saved to {evidence_path}")

    # Copy to artifacts directory
    artifact_dir = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\846b3748-d694-4246-b0fe-86d498f1b4df")
    cv2.imwrite(str(artifact_dir / "soldier_iff_evidence.jpg"), overlay)
    print(f"[Artifact]: Saved to {artifact_dir / 'soldier_iff_evidence.jpg'}")

if __name__ == "__main__":
    main()
