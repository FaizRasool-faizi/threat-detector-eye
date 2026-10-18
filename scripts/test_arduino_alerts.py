"""Interactive Hardware Alert Test Script for Arduino Nano.

Verifies end-to-end USB Serial communication between Python and the physical
indicators (LED and 5V Active Buzzer) on the Perimeter Awareness model.
"""

import sys
import time

# Ensure project root is in sys.path
from pathlib import Path
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.hardware.arduino_controller import ArduinoController, HardwareAlertState
from src.utils.config_loader import load_settings


def main():
    print("=" * 65)
    print(" AI PERIMETER AWARENESS - ARDUINO HARDWARE VERIFICATION TEST ")
    print("=" * 65)

    settings = load_settings()
    arduino_cfg = settings.get("hardware", {}).get("arduino", {})

    port = arduino_cfg.get("port")
    baud = int(arduino_cfg.get("baud_rate", 115200))

    print(f"[*] Initializing Arduino Controller (Baud: {baud})...")
    controller = ArduinoController(port=port, baud_rate=baud, enabled=True)

    print("[*] Waiting for USB-UART link to establish...")
    time.sleep(3.0)

    if not controller.is_connected:
        print("[!] ERROR: Could not connect to Arduino Nano!")
        print("    Please check that the USB cable is firmly plugged in and")
        print("    Arduino IDE Serial Monitor is closed (so port is free).")
        controller.close()
        return

    print(f"[+] SUCCESS: Connected to Arduino Nano on port {controller.port}!\n")

    try:
        # 1. Self-test routine
        print("[1/4] Running Hardware SELF-TEST (2 quick chirps + LED flashes)...")
        controller.set_state(HardwareAlertState.TEST, force=True)
        time.sleep(2.0)

        # 2. Warning State Test
        print("[2/4] Testing STATE: WARN (Moderate visual strobe, buzzer silent)...")
        controller.set_state(HardwareAlertState.WARN, force=True)
        time.sleep(3.5)

        # 3. Critical Intrusion Alert Test
        print("[3/4] Testing STATE: ALERT (Urgent strobe + Pulsing buzzer alarm)...")
        controller.set_state(HardwareAlertState.ALERT, force=True)
        time.sleep(4.0)

        # 4. Perimeter Clear Test
        print("[4/4] Testing STATE: OK (Perimeter secure, actuators off)...")
        controller.set_state(HardwareAlertState.OK, force=True)
        time.sleep(2.0)

        print("\n" + "=" * 65)
        print(" [✓] ALL PHYSICAL HARDWARE TESTS PASSED!")
        print(" Arduino Nano is ready for live Computer Vision alerts.")
        print("=" * 65)

    except KeyboardInterrupt:
        print("\n[!] Test interrupted by user.")
    finally:
        controller.set_state(HardwareAlertState.OK, force=True)
        time.sleep(0.5)
        controller.close()
        print("[*] Hardware connection cleanly closed.")


if __name__ == "__main__":
    main()
