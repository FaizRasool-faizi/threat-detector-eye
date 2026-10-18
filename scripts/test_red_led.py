import sys
import time
from pathlib import Path

# Add project root to path
root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

from src.hardware.arduino_controller import ArduinoController, HardwareAlertState

print("=" * 60)
print("  TESTING STEP 1: RED LED (PIN D12 & GND)")
print("=" * 60)

controller = ArduinoController(port="COM3", baud_rate=115200, enabled=True)
print("[*] Connecting to Arduino Nano on COM3...")
time.sleep(2.5)

if not controller.is_connected:
    print("[!] ERROR: Arduino Nano not connected on COM3. Please check USB cable.")
    sys.exit(1)

print("[+] Connected! Triggering RED LED (ALERT state) for 5 seconds...")
controller.set_state(HardwareAlertState.ALERT, force=True)

# Hold ALERT for 5 seconds
time.sleep(5.0)

print("[*] Turning OFF Red LED (Setting state to OK)...")
controller.set_state(HardwareAlertState.OK, force=True)
time.sleep(1.0)
controller.close()
print("[✓] Step 1 Test Completed!")
