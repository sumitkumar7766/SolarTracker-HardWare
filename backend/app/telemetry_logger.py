"""
Local Telemetry Data Logger for ESP32 Sensor Data
Stores incoming telemetry records locally in backend/data folder.
Outputs:
  - Daily CSV file: backend/data/esp32_telemetry_YYYY-MM-DD.csv
  - Master CSV file: backend/data/esp32_telemetry.csv
  - Real-time JSON snapshot: backend/data/latest_telemetry.json
"""
import os
import csv
import json
import time
import threading
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
from zoneinfo import ZoneInfo
from .config import settings

CSV_HEADERS = [
    "timestamp",
    "esp32_timestamp_ms",
    "top_ldr",
    "bottom_ldr",
    "left_ldr",
    "right_ldr",
    "horizontal_error",
    "vertical_error",
    "horizontal_normalized",
    "vertical_normalized",
    "lux",
    "light_status",
    "horizontal_direction",
    "vertical_direction",
    "temperature_c",
    "humidity_pct",
    "voltage_v",
    "current_a",
    "power_w",
    "azimuth_command",
    "elevation_servo_angle",
    "sun_azimuth",
    "sun_elevation",
    "panel_azimuth",
    "panel_elevation",
    "azimuth_error",
    "elevation_error",
    "is_aligned",
    "mode",
    "status"
]

class TelemetryLogger:
    def __init__(self):
        # Resolve backend/data directory
        self.data_dir = Path(__file__).resolve().parent.parent / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.tz = ZoneInfo(settings.TIMEZONE)
        self._lock = threading.Lock()
        self.total_records_logged = 0
        self.last_write_time = 0.0

        # In-memory recent buffer for quick API inspection
        self.recent_records = deque(maxlen=200)

        # Master log file
        self.master_csv_path = self.data_dir / "esp32_telemetry.csv"
        self.latest_json_path = self.data_dir / "latest_telemetry.json"

        # Ensure master CSV has header
        self._ensure_csv_header(self.master_csv_path)

        print(f"[DATA LOGGER] Initialized local telemetry storage at {self.data_dir}")

    def _get_daily_csv_path(self, now_dt: datetime) -> Path:
        date_str = now_dt.strftime("%Y-%m-%d")
        daily_path = self.data_dir / f"esp32_telemetry_{date_str}.csv"
        self._ensure_csv_header(daily_path)
        return daily_path

    def _ensure_csv_header(self, file_path: Path):
        if not file_path.exists() or file_path.stat().st_size == 0:
            try:
                with open(file_path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(CSV_HEADERS)
            except Exception as e:
                print(f"[DATA LOGGER ERROR] Failed writing CSV header to {file_path}: {e}")

    def log_record(self, record: Dict[str, Any]):
        """
        Thread-safe logger for incoming ESP32 sensor telemetry packet and system state.
        """
        now_dt = datetime.now(self.tz)
        now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")

        # Normalize and construct row dictionary
        row_data = {
            "timestamp": now_str,
            "esp32_timestamp_ms": record.get("esp32_timestamp_ms", 0),
            "top_ldr": record.get("Top_LDR", record.get("top_ldr")),
            "bottom_ldr": record.get("Bottom_LDR", record.get("bottom_ldr")),
            "left_ldr": record.get("Left_LDR", record.get("left_ldr")),
            "right_ldr": record.get("Right_LDR", record.get("right_ldr")),
            "horizontal_error": record.get("Horizontal_Error", record.get("horizontal_error")),
            "vertical_error": record.get("Vertical_Error", record.get("vertical_error")),
            "horizontal_normalized": record.get("Horizontal_Normalized", record.get("horizontal_normalized")),
            "vertical_normalized": record.get("Vertical_Normalized", record.get("vertical_normalized")),
            "lux": record.get("Lux", record.get("lux")),
            "light_status": record.get("Light_Status", record.get("light_status")),
            "horizontal_direction": record.get("Horizontal_Direction", record.get("horizontal_direction", "")),
            "vertical_direction": record.get("Vertical_Direction", record.get("vertical_direction", "")),
            "temperature_c": record.get("Temperature_C", record.get("temperature_c")),
            "humidity_pct": record.get("Humidity_percent", record.get("humidity_pct")),
            "voltage_v": record.get("Voltage_V", record.get("voltage_v")),
            "current_a": record.get("Current_A", record.get("current_a")),
            "power_w": record.get("Power_W", record.get("power_w")),
            "azimuth_command": record.get("Azimuth_Command", record.get("azimuth_command", 1500)),
            "elevation_servo_angle": record.get("Elevation_Servo_Angle", record.get("elevation_servo_angle", 90.0)),
            "sun_azimuth": record.get("sun_azimuth"),
            "sun_elevation": record.get("sun_elevation"),
            "panel_azimuth": record.get("panel_azimuth"),
            "panel_elevation": record.get("panel_elevation"),
            "azimuth_error": record.get("azimuth_error"),
            "elevation_error": record.get("elevation_error"),
            "is_aligned": record.get("is_aligned", False),
            "mode": record.get("mode", "AUTO"),
            "status": record.get("status", "TRACKING")
        }

        with self._lock:
            try:
                # 1. Append to in-memory deque
                self.recent_records.append(row_data)
                self.total_records_logged += 1

                # 2. Append to daily CSV
                daily_csv = self._get_daily_csv_path(now_dt)
                row_values = [row_data.get(h, "") for h in CSV_HEADERS]

                with open(daily_csv, "a", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(row_values)

                # 3. Append to master CSV
                with open(self.master_csv_path, "a", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(row_values)

                # 4. Save latest snapshot as JSON
                temp_json_path = self.data_dir / "latest_telemetry.tmp"
                with open(temp_json_path, "w", encoding="utf-8") as f:
                    json.dump(row_data, f, indent=2)
                temp_json_path.replace(self.latest_json_path)

                self.last_write_time = time.time()
            except Exception as e:
                print(f"[DATA LOGGER ERROR] Failed to log telemetry record: {e}")

    def get_recent_records(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Returns the most recent N records from the in-memory ring buffer."""
        with self._lock:
            records = list(self.recent_records)
            return records[-limit:] if limit > 0 else records

    def get_storage_info(self) -> Dict[str, Any]:
        """Returns directory statistics and log file metadata."""
        with self._lock:
            master_size = self.master_csv_path.stat().st_size if self.master_csv_path.exists() else 0
            daily_csvs = list(self.data_dir.glob("esp32_telemetry_*.csv"))
            return {
                "data_directory": str(self.data_dir),
                "total_records_logged": self.total_records_logged,
                "buffered_records": len(self.recent_records),
                "master_csv": {
                    "path": str(self.master_csv_path),
                    "size_bytes": master_size
                },
                "daily_files_count": len(daily_csvs),
                "latest_snapshot_exists": self.latest_json_path.exists()
            }

telemetry_logger = TelemetryLogger()
