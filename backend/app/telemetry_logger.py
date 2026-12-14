"""
Local Telemetry & Dataset Logger for ESP32 Sensor Data
Stores incoming 24-field ESP32 telemetry + pvlib solar position locally in backend/data/:
  - Daily CSV file        : backend/data/esp32_telemetry_YYYY-MM-DD.csv
  - Master CSV file       : backend/data/esp32_telemetry.csv
  - ML Dataset CSV file   : backend/data/ml_collected_dataset.csv (24-field compatible)
  - Real-time JSON snapshot: backend/data/latest_telemetry.json
"""
import csv
import json
import time
import threading
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List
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

ML_DATASET_HEADERS = [
    "PC_DateTime",
    "ESP32_Timestamp_ms",
    "time_sin",
    "time_cos",
    "Solar_Azimuth_deg",
    "Solar_Elevation_deg",
    "Baseline_Azimuth_deg",
    "Baseline_Elevation_deg",
    "Top_LDR",
    "Bottom_LDR",
    "Left_LDR",
    "Right_LDR",
    "Horizontal_Error",
    "Vertical_Error",
    "Horizontal_Normalized",
    "Vertical_Normalized",
    "Lux",
    "Light_Status",
    "Horizontal_Direction",
    "Vertical_Direction",
    "Temperature_C",
    "Humidity_percent",
    "Voltage_V",
    "Current_A",
    "Power_W",
    "Azimuth_Command",
    "Elevation_Servo_Angle",
    "ground_truth_azimuth_residual_deg",
    "ground_truth_elevation_residual_deg",
    "LDR_OK",
    "BH1750_OK",
    "POWER_ESTIMATE_OK",
    "DHT22_OK",
]


class TelemetryLogger:
    def __init__(self):
        self.data_dir = Path(__file__).resolve().parent.parent / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.tz = ZoneInfo(settings.TIMEZONE)
        self._lock = threading.Lock()
        self.total_records_logged = 0
        self.ml_dataset_records_logged = 0
        self.last_write_time = 0.0

        self.recent_records = deque(maxlen=200)

        self.master_csv_path = self.data_dir / "esp32_telemetry.csv"
        self.ml_dataset_csv_path = self.data_dir / "ml_collected_dataset.csv"
        self.latest_json_path = self.data_dir / "latest_telemetry.json"

        self._ensure_csv_header(self.master_csv_path, CSV_HEADERS)
        self._ensure_csv_header(self.ml_dataset_csv_path, ML_DATASET_HEADERS)

        print(f"[DATA LOGGER] Initialized local telemetry & ML dataset storage at {self.data_dir}")

    def _get_daily_csv_path(self, now_dt: datetime) -> Path:
        date_str = now_dt.strftime("%Y-%m-%d")
        daily_path = self.data_dir / f"esp32_telemetry_{date_str}.csv"
        self._ensure_csv_header(daily_path, CSV_HEADERS)
        return daily_path

    def _ensure_csv_header(self, file_path: Path, headers: list[str]):
        if not file_path.exists() or file_path.stat().st_size == 0:
            try:
                with open(file_path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(headers)
            except Exception as e:
                print(f"[DATA LOGGER ERROR] Failed writing CSV header to {file_path}: {e}")

    def log_record(self, record: Dict[str, Any]):
        """
        Thread-safe logger for incoming ESP32 sensor telemetry packet, solar ephemeris,
        ML dataset collection, and system state.
        """
        now_dt = datetime.now(self.tz)
        now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")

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
            "mode": record.get("mode", "STOPPED"),
            "status": record.get("status", "STOPPED"),
        }

        h_norm = record.get("Horizontal_Normalized")
        v_norm = record.get("Vertical_Normalized")
        gt_az_res = round(max(-30.0, min(30.0, h_norm * 30.0)), 3) if h_norm is not None else ""
        gt_el_res = round(max(-30.0, min(30.0, v_norm * 30.0)), 3) if v_norm is not None else ""

        ml_row = {
            "PC_DateTime": now_str,
            "ESP32_Timestamp_ms": record.get("esp32_timestamp_ms", 0),
            "time_sin": round(record["time_sin"], 6) if record.get("time_sin") is not None else "",
            "time_cos": round(record["time_cos"], 6) if record.get("time_cos") is not None else "",
            "Solar_Azimuth_deg": record.get("sun_azimuth") if record.get("sun_azimuth") is not None else "",
            "Solar_Elevation_deg": record.get("sun_elevation") if record.get("sun_elevation") is not None else "",
            "Baseline_Azimuth_deg": record.get("baseline_azimuth") if record.get("baseline_azimuth") is not None else "",
            "Baseline_Elevation_deg": record.get("baseline_elevation") if record.get("baseline_elevation") is not None else "",
            "Top_LDR": record.get("Top_LDR") if record.get("Top_LDR") is not None else "",
            "Bottom_LDR": record.get("Bottom_LDR") if record.get("Bottom_LDR") is not None else "",
            "Left_LDR": record.get("Left_LDR") if record.get("Left_LDR") is not None else "",
            "Right_LDR": record.get("Right_LDR") if record.get("Right_LDR") is not None else "",
            "Horizontal_Error": record.get("Horizontal_Error") if record.get("Horizontal_Error") is not None else "",
            "Vertical_Error": record.get("Vertical_Error") if record.get("Vertical_Error") is not None else "",
            "Horizontal_Normalized": record.get("Horizontal_Normalized") if record.get("Horizontal_Normalized") is not None else "",
            "Vertical_Normalized": record.get("Vertical_Normalized") if record.get("Vertical_Normalized") is not None else "",
            "Lux": record.get("Lux") if record.get("Lux") is not None else "",
            "Light_Status": record.get("Light_Status", ""),
            "Horizontal_Direction": record.get("Horizontal_Direction", ""),
            "Vertical_Direction": record.get("Vertical_Direction", ""),
            "Temperature_C": record.get("Temperature_C") if record.get("Temperature_C") is not None else "",
            "Humidity_percent": record.get("Humidity_percent") if record.get("Humidity_percent") is not None else "",
            "Voltage_V": record.get("Voltage_V") if record.get("Voltage_V") is not None else "",
            "Current_A": record.get("Current_A") if record.get("Current_A") is not None else "",
            "Power_W": record.get("Power_W") if record.get("Power_W") is not None else "",
            "Azimuth_Command": record.get("Azimuth_Command", 1500),
            "Elevation_Servo_Angle": record.get("Elevation_Servo_Angle", 90),
            "ground_truth_azimuth_residual_deg": gt_az_res,
            "ground_truth_elevation_residual_deg": gt_el_res,
            "LDR_OK": 1 if record.get("ldr_ok") else 0,
            "BH1750_OK": 1 if record.get("bh1750_ok") else 0,
            "POWER_ESTIMATE_OK": 1 if record.get("power_estimate_ok") else 0,
            "DHT22_OK": 1 if record.get("dht22_ok") else 0,
        }

        with self._lock:
            try:
                self.recent_records.append(row_data)
                self.total_records_logged += 1

                daily_csv = self._get_daily_csv_path(now_dt)
                row_values = [row_data.get(h, "") for h in CSV_HEADERS]

                with open(daily_csv, "a", newline="", encoding="utf-8") as f:
                    csv.writer(f).writerow(row_values)

                with open(self.master_csv_path, "a", newline="", encoding="utf-8") as f:
                    csv.writer(f).writerow(row_values)

                ml_values = [ml_row.get(h, "") for h in ML_DATASET_HEADERS]
                with open(self.ml_dataset_csv_path, "a", newline="", encoding="utf-8") as f:
                    csv.writer(f).writerow(ml_values)
                self.ml_dataset_records_logged += 1

                temp_json_path = self.data_dir / "latest_telemetry.tmp"
                with open(temp_json_path, "w", encoding="utf-8") as f:
                    json.dump({**row_data, "power_source": record.get("power_source", "UNAVAILABLE")}, f, indent=2)
                temp_json_path.replace(self.latest_json_path)

                self.last_write_time = time.time()
            except Exception as e:
                print(f"[DATA LOGGER ERROR] Failed to log telemetry record: {e}")

    def get_recent_records(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            records = list(self.recent_records)
            return records[-limit:] if limit > 0 else records

    def get_storage_info(self) -> Dict[str, Any]:
        with self._lock:
            master_size = self.master_csv_path.stat().st_size if self.master_csv_path.exists() else 0
            ml_size = self.ml_dataset_csv_path.stat().st_size if self.ml_dataset_csv_path.exists() else 0
            daily_csvs = list(self.data_dir.glob("esp32_telemetry_*.csv"))
            return {
                "data_directory": str(self.data_dir),
                "total_records_logged": self.total_records_logged,
                "ml_dataset_records_logged": self.ml_dataset_records_logged,
                "buffered_records": len(self.recent_records),
                "master_csv": {
                    "path": str(self.master_csv_path),
                    "size_bytes": master_size,
                },
                "ml_dataset_csv": {
                    "path": str(self.ml_dataset_csv_path),
                    "size_bytes": ml_size,
                },
                "daily_files_count": len(daily_csvs),
                "latest_snapshot_exists": self.latest_json_path.exists(),
            }


telemetry_logger = TelemetryLogger()
