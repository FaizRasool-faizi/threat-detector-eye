import cv2
import numpy as np
from pathlib import Path

img_path = Path(r"C:\Users\GIS LAB\.gemini\antigravity-ide\brain\846b3748-d694-4246-b0fe-86d498f1b4df\.user_uploaded\media_1792153089263.png")
frame = cv2.imread(str(img_path))

# Soldier 1 (Front): [215, 252, 465, 600]
crop1 = frame[252:600, 215:465]
# Soldier 2 (Back): [110, 228, 271, 545]
crop2 = frame[228:545, 110:271]

cv2.imwrite("outputs/crop1_front.jpg", crop1)
cv2.imwrite("outputs/crop2_back.jpg", crop2)

# Pants / Lower body crops (lower 40% of the box):
p1_h = crop1.shape[0]
pants1 = crop1[int(p1_h * 0.55):, :]
p2_h = crop2.shape[0]
pants2 = crop2[int(p2_h * 0.55):, :]

cv2.imwrite("outputs/pants1_front.jpg", pants1)
cv2.imwrite("outputs/pants2_back.jpg", pants2)

def analyze_crop(name, img):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    # Define green mask in HSV: Hue ~35 to 85
    green_mask = cv2.inRange(hsv, np.array([35, 30, 30]), np.array([85, 255, 255]))
    green_ratio = np.sum(green_mask > 0) / (img.shape[0] * img.shape[1])
    
    # Define khaki/tan/brown mask: Hue ~10 to 30, Saturation 30 to 180, Value 50 to 220
    tan_mask = cv2.inRange(hsv, np.array([10, 25, 60]), np.array([30, 180, 220]))
    tan_ratio = np.sum(tan_mask > 0) / (img.shape[0] * img.shape[1])
    
    print(f"--- {name} ---")
    print(f"  Green pixel ratio: {green_ratio:.2%}")
    print(f"  Khaki/Tan pixel ratio: {tan_ratio:.2%}")
    if green_ratio > tan_ratio:
        print(f"  => CLASSIFICATION: FRIENDLY (Green Uniform)")
    else:
        print(f"  => CLASSIFICATION: HOSTILE (Khaki Uniform)")

analyze_crop("Soldier 1 (Front)", pants1)
analyze_crop("Soldier 2 (Back)", pants2)
