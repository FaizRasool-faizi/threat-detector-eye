"""Non-blocking USB-Serial Hardware Controller for Arduino Nano Actuator.

Connects the Computer Vision threat scoring engine and AlertEngine to physical
indicators (LEDs and Active Buzzer) mounted on the perimeter awareness model.
Features:
- Automatic COM port discovery (CH340 / FTDI / Arduino Nano)
- Non-blocking worker thread (zero CV frame pipeline delay)
- State deduplication & throttling (prevents serial buffer flooding)
- Graceful disconnect & background auto-reconnect
"""

from __future__ import annotations

from enum import Enum
import logging
import queue
import threading
import time
from typing import Any, Dict, List, Optional

try:
    import serial
    import serial.tools.list_ports
    HAS_PYSERIAL = True
except ImportError:
    HAS_PYSERIAL = False

logger = logging.getLogger(__name__)


class HardwareAlertState(str, Enum):
    """High-level hardware alert states dispatched to Arduino Nano."""
    OK = "OK"            # Normal perimeter: LED OFF, Buzzer OFF
    WARN = "WARN"        # Suspicious presence: LED slow strobe, Buzzer OFF
    ALERT = "ALERT"      # Critical intrusion breach: LED rapid strobe, Buzzer audio alarm
    SILENCE = "SILENCE"  # Mute audio alarm, retain visual indicators
    TEST = "TEST"        # Self-test confirmation sequence


class ArduinoController:
    """Manages serial communication with the Arduino Nano actuator board."""

    def __init__(
        self,
        port: Optional[str] = None,
        baud_rate: int = 115200,
        timeout: float = 1.0,
        auto_reconnect: bool = True,
        enabled: bool = True,
    ) -> None:
        self.port = port
        self.baud_rate = baud_rate
        self.timeout = timeout
        self.auto_reconnect = auto_reconnect
        self.enabled = enabled

        self._serial: Optional[Any] = None
        self._current_state = HardwareAlertState.OK
        self._last_sent_state: Optional[HardwareAlertState] = None
        self._last_sent_time = 0.0

        # Background worker queue to prevent CV inference blocking
        self._command_queue: queue.Queue[str] = queue.Queue(maxsize=32)
        self._worker_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()

        if self.enabled:
            self._start_worker()

    @property
    def is_connected(self) -> bool:
        """Returns True if the serial port is currently open and valid."""
        with self._lock:
            return self._serial is not None and getattr(self._serial, "is_open", False)

    def _find_arduino_port(self) -> Optional[str]:
        """Scans system serial ports to auto-locate Arduino Nano or USB-UART converter."""
        if not HAS_PYSERIAL:
            return None

        ports = list(serial.tools.list_ports.comports())
        for p in ports:
            desc = (p.description or "").lower()
            hwid = (p.hwid or "").lower()
            # Common Arduino Nano USB-UART bridges (CH340, FTDI, CP2102, Arduino)
            if any(k in desc or k in hwid for k in ["ch340", "ch341", "ftdi", "arduino", "usb-serial", "usb serial"]):
                logger.info(f"Auto-detected Arduino hardware port: {p.device} ({p.description})")
                return p.device

        # If a single COM port exists, pick it as best fallback
        if len(ports) == 1:
            logger.info(f"Single COM port detected, selecting: {ports[0].device} ({ports[0].description})")
            return ports[0].device

        return None

    def connect(self) -> bool:
        """Attempts to open the serial port connection to Arduino Nano."""
        if not self.enabled:
            return False

        if not HAS_PYSERIAL:
            logger.warning("pyserial is not installed. Arduino hardware integration disabled.")
            return False

        with self._lock:
            if self._serial and getattr(self._serial, "is_open", False):
                return True

            target_port = self.port or self._find_arduino_port()
            if not target_port:
                logger.debug("No Arduino COM port found.")
                return False

            try:
                self._serial = serial.Serial(
                    port=target_port,
                    baudrate=self.baud_rate,
                    timeout=self.timeout,
                    write_timeout=self.timeout,
                )
                time.sleep(2.0)  # Allow Arduino Nano bootloader reset
                logger.info(f"Successfully connected to Arduino Nano on {target_port} at {self.baud_rate} baud.")
                self.port = target_port
                return True
            except Exception as e:
                if self.port:
                    logger.info(f"Configured Arduino port '{self.port}' not accessible ({e}), falling back to auto-detection.")
                    self.port = None
                else:
                    logger.debug(f"Failed to connect to Arduino on {target_port}: {e}")
                self._serial = None
                return False

    def disconnect(self) -> None:
        """Safely closes the serial connection."""
        with self._lock:
            if self._serial:
                try:
                    if getattr(self._serial, "is_open", False):
                        # Send safe OK state before disconnecting
                        self._serial.write(b"OK\n")
                        self._serial.flush()
                        self._serial.close()
                except Exception:
                    pass
                self._serial = None
                logger.info("Arduino hardware connection closed.")

    def _start_worker(self) -> None:
        """Launches the dedicated background thread for non-blocking serial I/O."""
        self._stop_event.clear()
        self._worker_thread = threading.Thread(target=self._worker_loop, daemon=True, name="ArduinoSerialWorker")
        self._worker_thread.start()

    def _worker_loop(self) -> None:
        """Continuously pulls commands from the queue and sends them to the Arduino."""
        last_reconnect_attempt = 0.0

        while not self._stop_event.is_set():
            # Handle connection lifecycle
            if not self.is_connected:
                now = time.time()
                if self.auto_reconnect and (now - last_reconnect_attempt >= 3.0):
                    last_reconnect_attempt = now
                    self.connect()

            try:
                # Wait for command with short timeout
                command = self._command_queue.get(timeout=0.2)
            except queue.Empty:
                # Send periodic heartbeat keepalive every 4s
                if self.is_connected and (time.time() - self._last_sent_time > 4.0):
                    self._send_raw_command(self._current_state.value)
                continue

            self._send_raw_command(command)
            self._command_queue.task_done()

    def _send_raw_command(self, cmd_str: str) -> bool:
        """Writes newline-terminated ASCII command to the serial interface."""
        with self._lock:
            if not self._serial or not getattr(self._serial, "is_open", False):
                return False
            try:
                line = f"{cmd_str.strip()}\n".encode("ascii")
                self._serial.write(line)
                self._serial.flush()
                self._last_sent_time = time.time()
                logger.debug(f"Dispatched hardware command: {cmd_str}")
                return True
            except Exception as e:
                logger.warning(f"Error communicating with Arduino: {e}")
                try:
                    self._serial.close()
                except Exception:
                    pass
                self._serial = None
                return False

    def set_state(self, state: HardwareAlertState, force: bool = False) -> None:
        """Sets the desired physical alert state. Deduplicates to avoid queue clogging."""
        if not self.enabled:
            return

        now = time.time()
        # Deduplication: only send if changed or at least 2.0s passed
        if not force and state == self._last_sent_state and (now - self._last_sent_time < 2.0):
            return

        self._current_state = state
        self._last_sent_state = state

        try:
            self._command_queue.put_nowait(state.value)
        except queue.Full:
            # Drop older pending item to prioritize freshest tactical state
            try:
                _ = self._command_queue.get_nowait()
                self._command_queue.put_nowait(state.value)
            except Exception:
                pass

    def trigger_threat_level(self, threat_level: str) -> None:
        """Maps threat assessment levels (P0-P4) directly to physical hardware states.
        
        P0 (Critical) / P1 (High) -> ALERT (Rapid strobe + Buzzer)
        P2 (Elevated) / P3 (Warning) -> WARN (Slow strobe, no buzzer)
        P4 (Info) / Clear -> OK (Idle)
        """
        threat = threat_level.upper()
        if threat in ("P0", "P1", "CRITICAL", "HIGH"):
            self.set_state(HardwareAlertState.ALERT)
        elif threat in ("P2", "P3", "MEDIUM", "ELEVATED", "WARNING"):
            self.set_state(HardwareAlertState.WARN)
        else:
            self.set_state(HardwareAlertState.OK)

    def close(self) -> None:
        """Stops worker thread and releases serial resource."""
        self._stop_event.set()
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=1.0)
        self.disconnect()


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    print("\n--- Physical Arduino Perimeter Hardware Diagnostic ---")
    ctrl = ArduinoController(baud_rate=115200)
    print("Searching for Arduino Nano on USB...")

    time.sleep(2.5)
    if ctrl.is_connected:
        print(f"Connected to Arduino Nano on {ctrl.port}!")
        print("\nTesting: ALERT (Intrusion strobe + chirp)")
        ctrl.set_state(HardwareAlertState.ALERT, force=True)
        time.sleep(3.0)

        print("\nTesting: WARN (Warning visual strobe)")
        ctrl.set_state(HardwareAlertState.WARN, force=True)
        time.sleep(3.0)

        print("\nTesting: OK (Clear perimeter state)")
        ctrl.set_state(HardwareAlertState.OK, force=True)
        time.sleep(2.0)

        print("\nHardware test sequence completed successfully!")
    else:
        print("Could not auto-connect to Arduino Nano. Please check USB cable connection.")
    ctrl.close()
