import cv2
import numpy as np
from pathlib import Path

# Load perspective diorama photo
img_path = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\f4da6ee0-245b-47c8-88c5-83b641fa504c\.user_uploaded\media_1791990495362.jpg")
img = cv2.imread(str(img_path))
h, w = img.shape[:2]

overlay = img.copy()

# 1. RESTRICTED CORE ZONE (Red Polygon over painted red square)
red_poly = np.array([
    [10, 475],
    [385, 475],
    [375, 260],
    [85, 260]
], np.int32)
cv2.fillPoly(overlay, [red_poly], (0, 0, 220)) # Red tint

# 2. TRANSIT CORRIDOR ZONE (Yellow / Amber Polygon over center road)
road_poly = np.array([
    [415, 520],
    [780, 520],
    [640, 220],
    [380, 220]
], np.int32)
cv2.fillPoly(overlay, [road_poly], (0, 180, 240)) # Amber tint

# 3. AUTHORIZED / GUARD SECTOR ZONE (Green Polygon over right base/tower)
green_poly = np.array([
    [790, 520],
    [1010, 520],
    [980, 240],
    [650, 240]
], np.int32)
cv2.fillPoly(overlay, [green_poly], (0, 200, 0)) # Green tint

# Blend overlay with 35% opacity
alpha = 0.35
cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0, img)

# Draw Zone Outlines
cv2.polylines(img, [red_poly], True, (0, 0, 255), 3, cv2.LINE_AA)
cv2.polylines(img, [road_poly], True, (0, 200, 255), 2, cv2.LINE_AA)
cv2.polylines(img, [green_poly], True, (0, 255, 0), 2, cv2.LINE_AA)

# Draw Virtual Tripwire across Roadway
tw_p1 = (430, 440)
tw_p2 = (770, 440)
cv2.line(img, tw_p1, tw_p2, (255, 255, 0), 3, cv2.LINE_AA) # Cyan Tripwire
cv2.circle(img, tw_p1, 6, (0, 165, 255), -1)
cv2.circle(img, tw_p2, 6, (0, 165, 255), -1)

# Annotate Target Bounding Box on Red Car
car_box = (485, 225, 675, 415)
cx1, cy1, cx2, cy2 = car_box
cv2.rectangle(img, (cx1, cy1), (cx2, cy2), (255, 178, 50), 3) # Tactical Cyan/Blue box

# Corner brackets styling
line_len = 18
for (x, y, dx, dy) in [(cx1, cy1, 1, 1), (cx2, cy1, -1, 1), (cx1, cy2, 1, -1), (cx2, cy2, -1, -1)]:
    cv2.line(img, (x, y), (x + dx * line_len, y), (0, 255, 255), 3)
    cv2.line(img, (x, y), (x, y + dy * line_len), (0, 255, 255), 3)

# Add Military / Tactical HUD Labels
font = cv2.FONT_HERSHEY_SIMPLEX

# Red Zone Label
cv2.rectangle(img, (20, 275), (320, 310), (0, 0, 160), -1)
cv2.putText(img, "ZONE 1: RESTRICTED CORE", (25, 298), font, 0.55, (255, 255, 255), 2)
cv2.putText(img, "[TIER: HIGH SECURITY / P0 ALARM]", (25, 330), font, 0.45, (0, 0, 255), 1)

# Roadway Label
cv2.rectangle(img, (420, 235), (630, 265), (0, 120, 180), -1)
cv2.putText(img, "TRANSIT CORRIDOR", (425, 255), font, 0.50, (255, 255, 255), 2)

# Tripwire Label
cv2.rectangle(img, (490, 420), (710, 442), (200, 100, 0), -1)
cv2.putText(img, "TRIPWIRE-ALPHA [ACTIVE]", (495, 436), font, 0.42, (255, 255, 255), 1)

# Authorized Sector Label
cv2.rectangle(img, (720, 255), (960, 285), (0, 120, 0), -1)
cv2.putText(img, "SECTOR BRAVO: GUARD POST", (725, 275), font, 0.50, (255, 255, 255), 2)

# Target Tag on Car
cv2.rectangle(img, (cx1, cy1 - 25), (cx1 + 220, cy1), (255, 178, 50), -1)
cv2.putText(img, "TARGET: RED CAR [88%]", (cx1 + 5, cy1 - 7), font, 0.45, (0, 0, 0), 2)

# Top Tactical Banner
cv2.rectangle(img, (0, 0), (w, 35), (20, 20, 20), -1)
cv2.putText(img, "AEGIS SOC // PHYSICAL PERIMETER SPATIAL CALIBRATION ACTIVE", (15, 24), font, 0.6, (0, 255, 255), 2)
cv2.putText(img, "SYSTEM: ARDUINO NANO LINKED [COM3: OK]", (w - 380, 24), font, 0.5, (0, 255, 0), 1)

out_dir = Path("outputs/screenshots")
out_dir.mkdir(parents=True, exist_ok=True)
out_path = out_dir / "diorama_tactical_zones_annotated.jpg"
cv2.imwrite(str(out_path), img)
print(f"[OK] Successfully generated and saved annotated diorama to: {out_path}")
