"""
Solar Position Calculation Engine using pvlib
Calculates Sun Azimuth, Sun Elevation, and >= 30° Tracking Eligibility
with explicit validity and error reporting.
"""
import math
from datetime import datetime
from zoneinfo import ZoneInfo
import pvlib
from .config import settings


class SolarPositionEngine:
    def __init__(self):
        self.location = pvlib.location.Location(
            latitude=settings.LATITUDE,
            longitude=settings.LONGITUDE,
            tz=settings.TIMEZONE
        )

    def calculate(self, dt: datetime = None) -> dict:
        """
        Calculates cyclical time features and astronomical solar coordinates.
        Returns validity metadata, Sun Azimuth, Sun Elevation, and >=30° eligibility.
        """
        try:
            if dt is None:
                dt = datetime.now(ZoneInfo(settings.TIMEZONE))

            seconds_from_midnight = (
                dt.hour * 3600
                + dt.minute * 60
                + dt.second
                + dt.microsecond / 1e6
            )
            time_angle = 2.0 * math.pi * (seconds_from_midnight / 86400.0)
            time_sin = math.sin(time_angle)
            time_cos = math.cos(time_angle)

            solar_position = self.location.get_solarposition(times=[dt])
            solar_azimuth = float(solar_position["azimuth"].iloc[0])
            solar_elevation = float(solar_position["elevation"].iloc[0])

            if not (math.isfinite(solar_azimuth) and math.isfinite(solar_elevation)):
                raise ValueError("pvlib returned non-finite solar coordinates")

            az_rounded = round(solar_azimuth, 3)
            el_rounded = round(solar_elevation, 3)
            min_el = settings.MIN_SUN_ELEVATION_DEG
            tracking_eligible = el_rounded >= min_el

            if el_rounded < 0.0:
                status = "BELOW_HORIZON"
            elif tracking_eligible:
                status = f"ELIGIBLE (>= {min_el:.0f}°)"
            else:
                status = f"BELOW_THRESHOLD (< {min_el:.0f}°)"

            return {
                "is_valid": True,
                "error": None,
                "time_sin": time_sin,
                "time_cos": time_cos,
                "Solar_Azimuth_deg": az_rounded,
                "Solar_Elevation_deg": el_rounded,
                "Baseline_Azimuth_deg": az_rounded,
                "Baseline_Elevation_deg": el_rounded,
                "tracking_eligible": tracking_eligible,
                "min_tracking_elevation_deg": min_el,
                "status": status,
                "latitude": settings.LATITUDE,
                "longitude": settings.LONGITUDE,
                "timezone": settings.TIMEZONE,
            }
        except Exception as e:
            return {
                "is_valid": False,
                "error": f"Solar position calculation failed: {e}",
                "time_sin": None,
                "time_cos": None,
                "Solar_Azimuth_deg": None,
                "Solar_Elevation_deg": None,
                "Baseline_Azimuth_deg": None,
                "Baseline_Elevation_deg": None,
                "tracking_eligible": False,
                "min_tracking_elevation_deg": settings.MIN_SUN_ELEVATION_DEG,
                "status": "UNAVAILABLE",
                "latitude": settings.LATITUDE,
                "longitude": settings.LONGITUDE,
                "timezone": settings.TIMEZONE,
            }


solar_engine = SolarPositionEngine()
