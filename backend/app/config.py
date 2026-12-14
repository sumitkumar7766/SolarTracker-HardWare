"""
Configuration management for AI Solar Tracker Backend
"""
import os
from pathlib import Path
from pydantic import BaseModel
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings(BaseModel):
    # Serial Port Settings (USB Serial only, no Wi-Fi)
    SERIAL_PORT: str = os.getenv("SERIAL_PORT", "/dev/cu.usbserial-0001")
    BAUD_RATE: int = int(os.getenv("BAUD_RATE", "115200"))

    # Location & Astronomical Solar Ephemeris
    LATITUDE: float = float(os.getenv("LATITUDE", "23.25"))
    LONGITUDE: float = float(os.getenv("LONGITUDE", "77.50"))
    TIMEZONE: str = os.getenv("TIMEZONE", "Asia/Kolkata")

    # Mandatory Sun Elevation Tracking Gate (degrees)
    MIN_SUN_ELEVATION_DEG: float = float(os.getenv("MIN_SUN_ELEVATION_DEG", "30.0"))

    # Safety Test Mode: false by default for pipeline verification without moving hardware
    MOTOR_ENABLED: bool = os.getenv("MOTOR_ENABLED", "false").lower() in ("true", "1", "yes")

    # 4-LDR Dead Zones (ADC counts) & Validity Bounds
    AZ_DEADZONE: int = int(os.getenv("AZ_DEADZONE", "50"))
    EL_DEADZONE: int = int(os.getenv("EL_DEADZONE", "50"))
    LDR_MIN_VALID_ADC: int = int(os.getenv("LDR_MIN_VALID_ADC", "0"))
    LDR_MAX_VALID_ADC: int = int(os.getenv("LDR_MAX_VALID_ADC", "4095"))
    LDR_MIN_SUM_THRESHOLD: int = int(os.getenv("LDR_MIN_SUM_THRESHOLD", "1"))

    # Per-LDR Calibration Offsets (ADC counts)
    LDR_TOP_OFFSET: int = int(os.getenv("LDR_TOP_OFFSET", "0"))
    LDR_BOTTOM_OFFSET: int = int(os.getenv("LDR_BOTTOM_OFFSET", "0"))
    LDR_LEFT_OFFSET: int = int(os.getenv("LDR_LEFT_OFFSET", "0"))
    LDR_RIGHT_OFFSET: int = int(os.getenv("LDR_RIGHT_OFFSET", "0"))

    # Ambient Lux Monitoring Threshold (BH1750, NOT a replacement for 4-LDR tracking)
    LOW_LIGHT_LUX: float = float(os.getenv("LOW_LIGHT_LUX", "150.0"))

    # Watchdogs & Timeouts
    MOTOR_COMMAND_TIMEOUT_MS: int = int(os.getenv("MOTOR_COMMAND_TIMEOUT_MS", "3000"))
    TELEMETRY_TIMEOUT_MS: int = int(os.getenv("TELEMETRY_TIMEOUT_MS", "3000"))
    SOLAR_DATA_MAX_AGE_SEC: float = float(os.getenv("SOLAR_DATA_MAX_AGE_SEC", "10.0"))

    # Motor Mounting Direction Inversion
    AZIMUTH_REVERSE: bool = os.getenv("AZIMUTH_REVERSE", "false").lower() in ("true", "1", "yes")
    ELEVATION_REVERSE: bool = os.getenv("ELEVATION_REVERSE", "false").lower() in ("true", "1", "yes")

    # Azimuth Continuous Rotation MG995 Servo (GPIO 25)
    AZ_NEUTRAL: int = int(os.getenv("AZ_NEUTRAL", os.getenv("AZ_STOP", "1500")))
    AZ_STOP: int = AZ_NEUTRAL
    AZ_SPEED: int = int(os.getenv("AZ_SPEED", "40"))
    AZ_PULSE_MS: int = int(os.getenv("AZ_PULSE_MS", "250"))
    AZ_ESTIMATED_DEG_PER_SEC: float = float(os.getenv("AZ_ESTIMATED_DEG_PER_SEC", "8.0"))

    # Elevation Positional MG995 Servo (GPIO 26)
    ELEVATION_MIN: float = float(os.getenv("ELEVATION_MIN", "10.0"))
    ELEVATION_MAX: float = float(os.getenv("ELEVATION_MAX", "170.0"))
    ELEVATION_INITIAL: float = float(os.getenv("ELEVATION_INITIAL", "90.0"))
    ELEVATION_STEP_DEG: float = float(os.getenv("ELEVATION_STEP_DEG", "1.0"))

    # Legacy angular deadband fields kept for schema compatibility
    AZIMUTH_DEADBAND: float = float(os.getenv("AZIMUTH_DEADBAND", "1.0"))
    ELEVATION_DEADBAND: float = float(os.getenv("ELEVATION_DEADBAND", "1.0"))

    # Model file paths
    MODEL_PATH: str = str(BASE_DIR / os.getenv("MODEL_PATH", "models/solar_tracker_model.pkl"))
    FEATURES_PATH: str = str(BASE_DIR / os.getenv("FEATURES_PATH", "models/features.pkl"))

    # CORS Allowed Origins
    CORS_ORIGINS: list[str] = [
        origin.strip() for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
        ).split(",") if origin.strip()
    ]


settings = Settings()
