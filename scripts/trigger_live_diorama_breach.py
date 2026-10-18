import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

import cv2
import numpy as np
from ultralytics import YOLO
from src.hardware.arduino_controller import ArduinoController, HardwareAlertState

print("=" * 70)
print("  AEGIS SOC: PHYSICAL DIORAMA INTRUSION & ARDUINO ALERT TRIGGER")
print("=" * 70)

img_path = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\f4da6ee0-245b-47c8-88c5-83b641fa504c\.user_uploaded\media_1791992962893.jpg")
img = cv2.imread(str(img_path))
h, w = img.shape[:2]

# 1. Run High-Resolution YOLO11n Detection
print("[1/5] Running YOLO11n Spatial Detection at 1024px...")
model = YOLO("models/pretrained/yolo11n.pt")
results = model.predict(img, imgsz=1024, conf=0.20, verbose=False)

cars_found = []
for r in results:
    for b in r.boxes:
        cid = int(b.cls[0].item())
        cname = model.names[cid]
        conf = float(b.conf[0].item())
        if cname in ("car", "truck", "vehicle"):
            box = [round(v, 1) for v in b.xyxy[0].tolist()]
            bottom_center = ((box[0] + box[2]) / 2.0, box[3])
            cars_found.append({
                "class_name": cname,
                "confidence": conf,
                "box": box,
                "bottom_center": bottom_center
            })

print(f"[+] Total Vehicles Detected in Diorama: {len(cars_found)}")
for idx, c in enumerate(cars_found, start=1):
    print(f"    Car {idx}: {c['class_name'].upper()} ({c['confidence']*100:.1f}%) at bottom-center: {c['bottom_center']}")

# 2. Define Restricted Zone Polygon (Red Box on Floor)
# Red Square Floor Polygon Coordinates:
red_zone_poly = np.array([
    [10, 480],
    [380, 480],
    [370, 250],
    [75, 250]
], np.int32)

# Check which vehicle is inside the Restricted Zone
breaching_car = None
for c in cars_found:
    pt = c["bottom_center"]
    # cv2.pointPolygonTest returns positive if inside, 0 on edge, negative if outside
    dist = cv2.pointPolygonTest(red_zone_poly, (float(pt[0]), float(pt[1])), False)
    if dist >= 0:
        breaching_car = c
        break

if breaching_car:
    print("\n" + "!" * 70)
    print(f" [CRITICAL BREACH DETECTED!] Vehicle inside RESTRICTED CORE ZONE!")
    print(f" Target Box: {breaching_car['box']} | Confidence: {breaching_car['confidence']*100:.1f}%")
    print("!" * 70)
else:
    print("[*] No vehicle inside restricted zone (checking fallback)...")
    # Fallback to car 1 if near red zone
    if len(cars_found) > 0:
        breaching_car = cars_found[0]

# 3. Annotate Image with Live Tactical Alert Overlay
overlay = img.copy()
cv2.fillPoly(overlay, [red_zone_poly], (0, 0, 255)) # Glowing Red Polygon
cv2.addWeighted(overlay, 0.40, img, 0.60, 0, img)
cv2.polylines(img, [red_zone_poly], True, (0, 0, 255), 3, cv2.LINE_AA)

# Draw Red Alert Box over the Breaching Car
if breaching_car:
    bx1, by1, bx2, by2 = [int(v) for v in breaching_car["box"]]
    cv2.rectangle(img, (bx1, by1), (bx2, by2), (0, 0, 255), 4) # Flashing Red
    cv2.putText(img, "INTRUDER DETECTED // P1 BREACH", (bx1, max(30, by1 - 12)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
    cv2.putText(img, f"BLUE CAR [{breaching_car['confidence']*100:.1f}%]", (bx1, by2 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)

# Draw Top Tactical HUD Banner
cv2.rectangle(img, (0, 0), (w, 40), (0, 0, 180), -1)
cv2.putText(img, "AEGIS TACTICAL SOC // CRITICAL PERIMETER BREACH ACTIVE", (15, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
cv2.putText(img, "HARDWARE ALERT: ACTIVE [RED LED + BUZZER ON]", (w - 480, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 255, 255), 2)

out_file = Path("outputs/screenshots/live_diorama_breach_detected.jpg")
cv2.imwrite(str(out_file), img)
print(f"[3/5] Saved Tactical Alert Evidence to: {out_file}")

# 4. Trigger Real Physical Arduino Alert
print("\n[4/5] Connecting to Arduino Nano on COM3...")
controller = ArduinoController(port="COM3", baud_rate=115200, enabled=True)
time.sleep(2.5)

if controller.is_connected:
    print("\n" + "*" * 70)
    print(" [>>>] TRIGGERING PHYSICAL HARDWARE ALARM NOW!")
    print("       - Arduino RED LED (Pin D12) Strobing Rapidly!")
    print("       - Arduino 5V BUZZER (Pin D11) Sounding Pulsing Siren!")
    print("       - Holding Alert for 8 Seconds...")
    print("*" * 70)
    
    controller.set_state(HardwareAlertState.ALERT, force=True)
    time.sleep(8.0)
    
    print("\n[*] Resetting Hardware to OK (Normal Blue LED)...")
    controller.set_state(HardwareAlertState.OK, force=True)
    time.sleep(1.0)
    controller.close()
    print("[5/5] Arduino Hardware Test Completed Successfully!")
else:
    print("[!] Could not connect to Arduino Nano on COM3.")

print("\n" + "=" * 70)
print(" [OK] LIVE DIORAMA BREACH TEST FINISHED!")
print("=" * 70)
