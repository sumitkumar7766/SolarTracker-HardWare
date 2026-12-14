"""
ESP32 Sensor Packet Processor
Matches preprocess/esp32_sensor_sender.ino 24-field CSV telemetry:
  1-20: Base telemetry & motor state
  21:   LDR_OK
  22:   BH1750_OK
  23:   POWER_ESTIMATE_OK (Lux-based Voltage/Current/Power estimate, not INA260)
  24:   DHT22_OK
Also remains compatible with 20-field legacy CSV lines.
Never fabricates missing sensor values: NAN/ERR tokens become None.
"""
import math
from typing import Optional
from .config import settings


def _parse_optional_float(token: str) -> Optional[float]:
    val_str = token.strip().upper()
    if val_str in ("", "NAN", "NULL", "NONE", "ERR", "NA"):
        return None
    try:
        val = float(val_str)
        if not math.isfinite(val):
            return None
        return val
    except ValueError:
        return None


def _parse_optional_int(token: str) -> Optional[int]:
    val = _parse_optional_float(token)
    if val is None:
        return None
    return int(round(val))


def parse_esp32_packet(line: str) -> Optional[dict]:
    """
    Parses a 20-element or 24-element CSV line from ESP32:
    1.  ESP32_Timestamp_ms
    2.  Top_LDR (GPIO 34)
    3.  Bottom_LDR (GPIO 35)
    4.  Left_LDR (GPIO 32)
    5.  Right_LDR (GPIO 33)
    6.  Horizontal_Error
    7.  Vertical_Error
    8.  Horizontal_Normalized
    9.  Vertical_Normalized
    10. Lux (BH1750)
    11. Light_Status
    12. Horizontal_Direction
    13. Vertical_Direction
    14. Temperature_C (DHT22)
    15. Humidity_percent (DHT22)
    16. Voltage_V (Lux-based estimate)
    17. Current_A (Lux-based estimate)
    18. Power_W (Lux-based estimate)
    19. Azimuth_Command (PWM us)
    20. Elevation_Servo_Angle (deg)
    21. LDR_OK (1/0)
    22. BH1750_OK (1/0)
    23. POWER_ESTIMATE_OK (1/0)
    24. DHT22_OK (1/0)
    """
    parts = line.strip().split(",")
    if len(parts) not in (20, 24):
        return None

    try:
        ts_ms = _parse_optional_int(parts[0])
        if ts_ms is None:
            return None

        raw_top = _parse_optional_int(parts[1])
        raw_bottom = _parse_optional_int(parts[2])
        raw_left = _parse_optional_int(parts[3])
        raw_right = _parse_optional_int(parts[4])

        lux = _parse_optional_float(parts[9])
        light_status = parts[10].strip()

        temp_c = _parse_optional_float(parts[13])
        hum_pct = _parse_optional_float(parts[14])
        voltage_v = _parse_optional_float(parts[15])
        current_a = _parse_optional_float(parts[16])
        power_w = _parse_optional_float(parts[17])

        az_cmd = _parse_optional_int(parts[18])
        el_servo = _parse_optional_float(parts[19])

        if len(parts) == 24:
            ldr_flag = _parse_optional_int(parts[20]) == 1
            bh1750_ok = _parse_optional_int(parts[21]) == 1 and lux is not None
            power_estimate_ok = (
                _parse_optional_int(parts[22]) == 1
                and voltage_v is not None
                and current_a is not None
                and power_w is not None
            )
            dht22_ok = (
                _parse_optional_int(parts[23]) == 1
                and temp_c is not None
                and hum_pct is not None
            )
        else:
            ldr_flag = True
            bh1750_ok = lux is not None and light_status not in ("SENSOR_ERR", "ERR", "UNAVAILABLE")
            power_estimate_ok = voltage_v is not None and current_a is not None and power_w is not None
            dht22_ok = temp_c is not None and hum_pct is not None

        if not bh1750_ok:
            lux = None
            light_status = "SENSOR_ERR"
        if not dht22_ok:
            temp_c = None
            hum_pct = None
        if not power_estimate_ok:
            voltage_v = None
            current_a = None
            power_w = None

        # Validate & calibrate 4 LDR readings
        ldr_valid = False
        ldr_error: Optional[str] = None
        top_ldr = bottom_ldr = left_ldr = right_ldr = None
        horiz_err = vert_err = None
        horiz_norm = vert_norm = None
        horiz_dir = "UNKNOWN"
        vert_dir = "UNKNOWN"

        raw_vals = (raw_top, raw_bottom, raw_left, raw_right)
        if any(v is None for v in raw_vals):
            ldr_error = "One or more LDR readings missing/NaN"
        elif any(v < settings.LDR_MIN_VALID_ADC or v > settings.LDR_MAX_VALID_ADC for v in raw_vals):
            ldr_error = (
                f"LDR reading outside valid ADC range "
                f"[{settings.LDR_MIN_VALID_ADC}, {settings.LDR_MAX_VALID_ADC}]"
            )
        elif not ldr_flag:
            ldr_error = "ESP32 reported invalid LDR sensor state"
        else:
            top_ldr = max(0, min(4095, raw_top + settings.LDR_TOP_OFFSET))
            bottom_ldr = max(0, min(4095, raw_bottom + settings.LDR_BOTTOM_OFFSET))
            left_ldr = max(0, min(4095, raw_left + settings.LDR_LEFT_OFFSET))
            right_ldr = max(0, min(4095, raw_right + settings.LDR_RIGHT_OFFSET))

            total_sum = top_ldr + bottom_ldr + left_ldr + right_ldr
            if total_sum < settings.LDR_MIN_SUM_THRESHOLD:
                ldr_error = f"LDR sum ({total_sum}) below minimum valid threshold ({settings.LDR_MIN_SUM_THRESHOLD})"
            else:
                ldr_valid = True
                horiz_err = right_ldr - left_ldr
                vert_err = top_ldr - bottom_ldr

                horiz_sum = right_ldr + left_ldr
                vert_sum = top_ldr + bottom_ldr
                horiz_norm = round(horiz_err / horiz_sum, 4) if horiz_sum > 0 else 0.0
                vert_norm = round(vert_err / vert_sum, 4) if vert_sum > 0 else 0.0

                if horiz_err > settings.AZ_DEADZONE:
                    horiz_dir = "RIGHT"
                elif horiz_err < -settings.AZ_DEADZONE:
                    horiz_dir = "LEFT"
                else:
                    horiz_dir = "CENTER"

                if vert_err > settings.EL_DEADZONE:
                    vert_dir = "TOP"
                elif vert_err < -settings.EL_DEADZONE:
                    vert_dir = "BOTTOM"
                else:
                    vert_dir = "CENTER"

        return {
            "esp32_timestamp_ms": ts_ms,
            # Calibrated 4-LDR Readings
            "Top_LDR": top_ldr,
            "Bottom_LDR": bottom_ldr,
            "Left_LDR": left_ldr,
            "Right_LDR": right_ldr,
            "ldr_valid": ldr_valid,
            "ldr_error": ldr_error,
            "ldr_ok": ldr_valid,
            # Differential & Normalized Errors
            "Horizontal_Error": horiz_err,
            "Vertical_Error": vert_err,
            "Horizontal_Normalized": horiz_norm,
            "Vertical_Normalized": vert_norm,
            "Horizontal_Direction": horiz_dir,
            "Vertical_Direction": vert_dir,
            # Environmental
            "Lux": lux,
            "Light_Status": light_status,
            "Temperature_C": temp_c,
            "Humidity_percent": hum_pct,
            # Lux-estimated Electrical Telemetry from ESP32
            "Voltage_V": voltage_v,
            "Current_A": current_a,
            "Power_W": power_w,
            "power_source": "LUX_ESTIMATE" if power_estimate_ok else "UNAVAILABLE",
            # Sensor health flags (exact match to 24-field ESP32 CSV)
            "bh1750_ok": bh1750_ok,
            "power_estimate_ok": power_estimate_ok,
            "ina260_ok": False,  # Firmware uses Lux-based estimate, not INA260 hardware
            "dht22_ok": dht22_ok,
            # Hardware Actuator Feedback
            "Azimuth_Command": az_cmd if az_cmd is not None else settings.AZ_NEUTRAL,
            "Elevation_Servo_Angle": el_servo,
        }
    except (ValueError, IndexError, TypeError):
        return None
