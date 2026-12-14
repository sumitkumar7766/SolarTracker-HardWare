"""
Non-blocking USB Serial Manager for ESP32 Communication
Handles auto-reconnection, port listing/switching, real serial event logging,
telemetry packet forwarding, and bidirectional motor/config command dispatch.
"""
import threading
import time
from collections import deque
from datetime import datetime
from typing import Callable, Optional
from zoneinfo import ZoneInfo
import serial
import serial.tools.list_ports
from .config import settings


class SerialManager:
    def __init__(
        self,
        on_packet_received: Callable[[str], None],
        on_status_changed: Callable[[bool], None],
        on_notification: Optional[Callable[[str, str], None]] = None,
    ):
        self.port = settings.SERIAL_PORT
        self.baudrate = settings.BAUD_RATE
        self.on_packet_received = on_packet_received
        self.on_status_changed = on_status_changed
        self.on_notification = on_notification

        self.ser: Optional[serial.Serial] = None
        self.is_connected = False
        self.running = False
        self.thread: Optional[threading.Thread] = None
        self._write_lock = threading.Lock()
        self._events_lock = threading.Lock()
        self._event_seq = 0
        self._config_synced = False
        self.events = deque(maxlen=120)

    def _record_event(self, direction: str, text: str):
        tz = ZoneInfo(settings.TIMEZONE)
        ts = datetime.now(tz).strftime("%H:%M:%S")
        with self._events_lock:
            self._event_seq += 1
            self.events.append({
                "id": f"ser-{self._event_seq}",
                "timestamp": ts,
                "direction": direction,
                "text": text,
            })

    def get_recent_events(self, limit: int = 50) -> list[dict]:
        with self._events_lock:
            items = list(self.events)
            return items[-limit:] if limit > 0 else items

    @staticmethod
    def list_available_ports() -> list[dict]:
        ports = []
        for p in serial.tools.list_ports.comports():
            ports.append({
                "device": p.device,
                "description": p.description,
                "hwid": p.hwid,
            })
        return ports

    def start(self):
        """Starts background daemon reader thread."""
        self.running = True
        self.thread = threading.Thread(target=self._worker_loop, daemon=True)
        self.thread.start()
        self._record_event("SYS", f"Serial monitor started on {self.port} @ {self.baudrate} baud")
        print(f"[SERIAL] Worker started, monitoring {self.port} at {self.baudrate} baud.")

    def stop(self):
        """Stops background reader and closes port safely."""
        self.running = False
        self.send_command("CMD,MOTOR,STOP")
        if self.ser and self.ser.is_open:
            try:
                self.ser.close()
            except Exception:
                pass
        self.is_connected = False
        self.on_status_changed(False)

    def switch_port(self, new_port: str):
        """Updates serial port and forces a clean reconnect."""
        new_port = new_port.strip()
        if not new_port:
            return
        self.port = new_port
        settings.SERIAL_PORT = new_port
        self._record_event("SYS", f"Switching serial port to {new_port}")
        if self.ser and self.ser.is_open:
            try:
                self.send_command("CMD,MOTOR,STOP")
                self.ser.close()
            except Exception:
                pass
        self.ser = None
        if self.is_connected:
            self.is_connected = False
            self.on_status_changed(False)

    def sync_firmware_config(self):
        """Pushes current calibration & safety config to ESP32 firmware."""
        cmds = [
            "CMD,MOTOR,STOP",
            f"CMD,CFG,AZ_NEUTRAL,{settings.AZ_NEUTRAL}",
            f"CMD,CFG,AZ_SPEED,{settings.AZ_SPEED}",
            f"CMD,CFG,AZ_PULSE,{settings.AZ_PULSE_MS}",
            f"CMD,CFG,EL_STEP,{int(round(settings.ELEVATION_STEP_DEG))}",
            f"CMD,CFG,EL_LIMITS,{int(round(settings.ELEVATION_MIN))},{int(round(settings.ELEVATION_MAX))}",
            f"CMD,CFG,DEADZONE,{settings.AZ_DEADZONE}",
            f"CMD,CFG,LDR_OFFSETS,{settings.LDR_TOP_OFFSET},{settings.LDR_BOTTOM_OFFSET},{settings.LDR_LEFT_OFFSET},{settings.LDR_RIGHT_OFFSET}",
        ]
        for c in cmds:
            self.send_command(c)
            time.sleep(0.03)

    def _worker_loop(self):
        while self.running:
            try:
                if self.ser is None or not self.ser.is_open:
                    self.ser = serial.Serial(
                        port=self.port,
                        baudrate=self.baudrate,
                        timeout=1.0,
                    )
                    self.is_connected = True
                    self._config_synced = False
                    self._record_event("SYS", f"Connected to ESP32 on {self.port} @ {self.baudrate}")
                    self.on_status_changed(True)
                    print(f"[SERIAL] Connected to ESP32 on {self.port}")
                    time.sleep(2.0)  # ESP32 USB-UART boot stabilization
                    if not self._config_synced:
                        self.sync_firmware_config()
                        self._config_synced = True

                line = self.ser.readline().decode("utf-8", errors="ignore").strip()
                if line:
                    if line.startswith("ACK,"):
                        self._record_event("ACK", line)
                        if self.on_notification:
                            self.on_notification("ACK", line)
                    elif line.startswith("WARN,"):
                        self._record_event("WARN", line)
                        print(f"[ESP32 WARN] {line}")
                        if self.on_notification:
                            self.on_notification("WARN", line)
                    elif line.startswith("ERR,"):
                        self._record_event("ERR", line)
                        print(f"[ESP32 ERR] {line}")
                        if self.on_notification:
                            self.on_notification("ERR", line)
                    elif line == "SYSTEM_READY":
                        self._record_event("SYS", "ESP32 SYSTEM_READY")
                        self.sync_firmware_config()
                        self._config_synced = True
                    else:
                        self.on_packet_received(line)

            except (serial.SerialException, OSError) as e:
                if self.is_connected:
                    msg = f"Serial connection lost ({self.port}): {e}"
                    self._record_event("ERR", msg)
                    print(f"[SERIAL DISCONNECT] {msg}. Retrying in 2s...")
                    self.is_connected = False
                    self.on_status_changed(False)
                if self.ser:
                    try:
                        self.ser.close()
                    except Exception:
                        pass
                    self.ser = None
                time.sleep(2.0)
            except Exception:
                time.sleep(0.5)

    def send_command(self, command: str) -> bool:
        """Sends command string over serial if connected."""
        if not command:
            return False
        cmd_clean = command.strip()
        with self._write_lock:
            if self.ser and self.ser.is_open:
                try:
                    payload = f"{cmd_clean}\n".encode("utf-8")
                    self.ser.write(payload)
                    self.ser.flush()
                    if cmd_clean != "CMD,PING":
                        self._record_event("TX", cmd_clean)
                    print(f"[SERIAL TX] -> {cmd_clean}")
                    return True
                except Exception as e:
                    self._record_event("ERR", f"TX failed ({cmd_clean}): {e}")
                    print(f"[SERIAL WRITE ERROR] Failed to send {cmd_clean}: {e}")
                    return False
        return False
