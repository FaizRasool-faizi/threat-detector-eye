"""Mobile IP Camera Stream Prober and Auto-Connector."""

import sys
import time
import cv2
import requests

def probe_stream(url: str, timeout_sec: int = 5) -> bool:
    print(f"[*] Probing mobile stream: {url} ...")
    cap = cv2.VideoCapture(url)
    start_time = time.time()
    success = False
    
    while time.time() - start_time < timeout_sec:
        ret, frame = cap.read()
        if ret and frame is not None and frame.size > 0:
            h, w = frame.shape[:2]
            print(f"[+] SUCCESS! Stream connected: {w}x{h} resolution.")
            success = True
            break
        time.sleep(0.2)
        
    cap.release()
    return success

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python probe_mobile_cam.py <STREAM_URL>")
        sys.exit(1)
        
    stream_url = sys.argv[1]
    is_live = probe_stream(stream_url)
    if is_live:
        print("[+] Stream is READY for real-time perimeter processing!")
    else:
        print("[-] Could not reach stream. Check if phone & PC are on the same Wi-Fi.")
