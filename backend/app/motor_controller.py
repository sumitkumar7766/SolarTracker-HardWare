"""
Motor Controller & Mandatory 4-LDR + Sun Elevation >= 30° Tracking Logic
Manages:
  - GPIO 25: Continuous-rotation MG995 Azimuth Servo (calibrated PWM us, short pulses)
  - GPIO 26: Positional MG995 Elevation Servo (10° - 170°, init 90°, small smooth steps)
  - Primary 4-LDR closed-loop feedback (Horizontal_Error, Vertical_Error)
  - Independent & simultaneous dual-axis corrections
  - Rotation delta & cumulative travel reporting (with documented dead-reckoning for azimuth)
"""
from typing import Tuple, Optional
from .config import settings
from .schemas import MotorState, PanelData


class MotorController:
    def __init__(self):
        self.azimuth_state: str = "STOP"
        self.elevation_state: str = "HOLD"
        self.azimuth_command: int = settings.AZ_NEUTRAL
        self.elevation_angle: float = settings.ELEVATION_INITIAL

        # Independent Panel Position State (never assumed to match Sun)
        self.panel_elevation: float = settings.ELEVATION_INITIAL  # Known commanded angle
        self.estimated_panel_azimuth: float = 180.0               # Dead-reckoning only (no encoder)

        # Rotation tracking metrics
        self.azimuth_reference_deg: float = 180.0
        self.elevation_reference_deg: float = settings.ELEVATION_INITIAL
        self.azimuth_rotated_deg: float = 0.0
        self.azimuth_total_travel_deg: float = 0.0
        self.azimuth_pulse_count: int = 0
        self.last_azimuth_step_deg: float = 0.0

        self.elevation_rotated_deg: float = 0.0
        self.elevation_total_travel_deg: float = 0.0
        self.elevation_step_count: int = 0
        self.last_elevation_step_deg: float = 0.0
        self._last_tracked_elevation: float = settings.ELEVATION_INITIAL

        # Latest 4-LDR feedback
        self.horizontal_ldr_error: Optional[int] = None
        self.vertical_ldr_error: Optional[int] = None
        self.horizontal_normalized: Optional[float] = None
        self.vertical_normalized: Optional[float] = None
        self.is_aligned: bool = False
        self.was_moving: bool = False
        self._last_auto_az_dir: str = "STOP"

    def reset_rotation_metrics(self):
        """Resets rotation counters using the current position as the new zero reference."""
        self.azimuth_reference_deg = self.estimated_panel_azimuth
        self.elevation_reference_deg = self.panel_elevation
        self.azimuth_rotated_deg = 0.0
        self.azimuth_total_travel_deg = 0.0
        self.azimuth_pulse_count = 0
        self.last_azimuth_step_deg = 0.0
        self.elevation_rotated_deg = 0.0
        self.elevation_total_travel_deg = 0.0
        self.elevation_step_count = 0
        self.last_elevation_step_deg = 0.0
        self._last_tracked_elevation = self.panel_elevation

    def _record_elevation_change(self, new_angle: float):
        delta = round(new_angle - self._last_tracked_elevation, 2)
        if abs(delta) >= 0.01:
            self.elevation_total_travel_deg = round(self.elevation_total_travel_deg + abs(delta), 2)
            self.elevation_step_count += 1
            self.last_elevation_step_deg = delta
            self._last_tracked_elevation = new_angle
        else:
            self.last_elevation_step_deg = 0.0
        self.elevation_rotated_deg = round(new_angle - self.elevation_reference_deg, 1)

    def _record_azimuth_pulse(self, delta_deg: float):
        self.estimated_panel_azimuth = round((self.estimated_panel_azimuth + delta_deg) % 360.0, 2)
        self.azimuth_rotated_deg = round(self.azimuth_rotated_deg + delta_deg, 1)
        self.azimuth_total_travel_deg = round(self.azimuth_total_travel_deg + abs(delta_deg), 1)
        self.azimuth_pulse_count += 1
        self.last_azimuth_step_deg = round(delta_deg, 2)

    def _format_rotation_summary(self) -> str:
        return (
            f"Az: {self.azimuth_rotated_deg:+.1f}° Est. ({self.azimuth_pulse_count} pulses) | "
            f"El: {self.elevation_rotated_deg:+.1f}° (Now {self.panel_elevation:.1f}°)"
        )

    def update_panel_telemetry(
        self,
        ldr_horizontal_error: Optional[int] = None,
        ldr_vertical_error: Optional[int] = None,
        horizontal_normalized: Optional[float] = None,
        vertical_normalized: Optional[float] = None,
        esp32_elevation_angle: Optional[float] = None,
        esp32_azimuth_command: Optional[int] = None,
        ldr_valid: bool = False,
        **kwargs
    ) -> PanelData:
        """
        Updates panel state strictly from hardware feedback:
        - Commanded/reported elevation servo angle (10-170 deg)
        - Reported azimuth PWM command (detects when 250ms pulse finishes)
        - Real 4-LDR differential & normalized errors
        - Azimuth movement state & documented dead-reckoning estimate (no encoder)
        """
        if (
            esp32_elevation_angle is not None
            and settings.ELEVATION_MIN <= esp32_elevation_angle <= settings.ELEVATION_MAX
        ):
            self.panel_elevation = float(esp32_elevation_angle)
            self.elevation_angle = self.panel_elevation
            self._record_elevation_change(self.panel_elevation)

        if esp32_azimuth_command is not None and abs(esp32_azimuth_command - settings.AZ_NEUTRAL) <= 5:
            self.azimuth_command = esp32_azimuth_command
        elif esp32_azimuth_command is not None:
            self.azimuth_command = esp32_azimuth_command

        if ldr_valid and ldr_horizontal_error is not None and ldr_vertical_error is not None:
            self.horizontal_ldr_error = int(ldr_horizontal_error)
            self.vertical_ldr_error = int(ldr_vertical_error)
            self.horizontal_normalized = horizontal_normalized
            self.vertical_normalized = vertical_normalized
            self.is_aligned = (
                abs(self.horizontal_ldr_error) <= settings.AZ_DEADZONE
                and abs(self.vertical_ldr_error) <= settings.EL_DEADZONE
            )
        else:
            self.horizontal_ldr_error = None
            self.vertical_ldr_error = None
            self.horizontal_normalized = None
            self.vertical_normalized = None
            self.is_aligned = False

        return self.get_panel_data()

    def compute_auto_decision(
        self,
        sun_elevation: Optional[float],
        sun_valid: bool,
        ldr_valid: bool,
        ldr_horizontal_error: Optional[int],
        ldr_vertical_error: Optional[int],
        esp32_connected: bool,
        emergency_stop_active: bool,
        horizontal_normalized: Optional[float] = None,
        vertical_normalized: Optional[float] = None,
        esp32_elevation_angle: Optional[float] = None,
    ) -> Tuple[MotorState, PanelData, str, str, Optional[str]]:
        """
        Executes mandatory safety gates and 4-LDR tracking logic.
        Returns:
            (MotorState, PanelData, status_code, decision_message, serial_command_or_none)
        """
        self.update_panel_telemetry(
            ldr_horizontal_error=ldr_horizontal_error,
            ldr_vertical_error=ldr_vertical_error,
            horizontal_normalized=horizontal_normalized,
            vertical_normalized=vertical_normalized,
            esp32_elevation_angle=esp32_elevation_angle,
            ldr_valid=ldr_valid,
        )

        # Gate 1: Emergency Stop
        if emergency_stop_active:
            self.stop_all()
            cmd = "CMD,MOTOR,STOP" if esp32_connected else None
            return (
                self.get_state(),
                self.get_panel_data(),
                "EMERGENCY_STOP",
                "Emergency Stop Engaged – All Motors Halted",
                cmd,
            )

        # Gate 2: ESP32 Connected
        if not esp32_connected:
            self.stop_all()
            return (
                self.get_state(),
                self.get_panel_data(),
                "ESP32_DISCONNECTED",
                "ESP32 Disconnected – Motors Safely Stopped",
                None,
            )

        # Gate 3: Solar Position Data Valid
        if not sun_valid or sun_elevation is None:
            self.stop_all()
            return (
                self.get_state(),
                self.get_panel_data(),
                "SOLAR_DATA_LOST",
                "Solar Position Data Unavailable – Motors Safely Stopped",
                "CMD,MOTOR,STOP" if settings.MOTOR_ENABLED else None,
            )

        # Gate 4: Mandatory Sun Elevation >= 30° Rule
        if sun_elevation < settings.MIN_SUN_ELEVATION_DEG:
            self.stop_all()
            cmd = "CMD,MOTOR,STOP" if settings.MOTOR_ENABLED else None
            return (
                self.get_state(),
                self.get_panel_data(),
                "PAUSED_LOW_SUN_ELEVATION",
                f"Tracking Paused – Sun Elevation Below {settings.MIN_SUN_ELEVATION_DEG:.0f}° ({sun_elevation:.1f}°)",
                cmd,
            )

        # Gate 5: Valid 4-LDR Readings
        if not ldr_valid or ldr_horizontal_error is None or ldr_vertical_error is None:
            self.stop_all()
            cmd = "CMD,MOTOR,STOP" if settings.MOTOR_ENABLED else None
            return (
                self.get_state(),
                self.get_panel_data(),
                "INVALID_LDR",
                "Tracking Paused – Invalid 4-LDR Sensor Readings",
                cmd,
            )

        # ------------------------------------------------------------------
        # Mandatory 4-LDR Primary Feedback Tracking
        # Horizontal_Error = Right_LDR - Left_LDR
        # Vertical_Error   = Top_LDR - Bottom_LDR
        # ------------------------------------------------------------------
        h_err = int(ldr_horizontal_error)
        v_err = int(ldr_vertical_error)

        if h_err > settings.AZ_DEADZONE:
            az_dir = "RIGHT"
        elif h_err < -settings.AZ_DEADZONE:
            az_dir = "LEFT"
        else:
            az_dir = "STOP"

        if az_dir != "STOP" and settings.AZIMUTH_REVERSE:
            az_dir = "LEFT" if az_dir == "RIGHT" else "RIGHT"

        # Anti-chatter settle: if reversing directly LEFT <-> RIGHT, pause 1 cycle at STOP first
        if (
            self._last_auto_az_dir in ("LEFT", "RIGHT")
            and az_dir in ("LEFT", "RIGHT")
            and az_dir != self._last_auto_az_dir
        ):
            az_dir = "STOP"
        self._last_auto_az_dir = az_dir

        if v_err > settings.EL_DEADZONE:
            el_dir = "UP"
        elif v_err < -settings.EL_DEADZONE:
            el_dir = "DOWN"
        else:
            el_dir = "HOLD"

        if el_dir != "HOLD" and settings.ELEVATION_REVERSE:
            el_dir = "DOWN" if el_dir == "UP" else "UP"

        # Enforce positional MG995 safety bounds (10° - 170°)
        if el_dir == "UP" and self.panel_elevation >= settings.ELEVATION_MAX:
            el_dir = "HOLD"
        elif el_dir == "DOWN" and self.panel_elevation <= settings.ELEVATION_MIN:
            el_dir = "HOLD"

        # Both axes inside dead zone -> aligned & hold
        if az_dir == "STOP" and el_dir == "HOLD":
            was_moving_prev = self.was_moving
            self.stop_all()
            self.is_aligned = True
            cmd = None
            if settings.MOTOR_ENABLED:
                cmd = "CMD,MOTOR,STOP" if was_moving_prev else "CMD,PING"
            return (
                self.get_state(),
                self.get_panel_data(),
                "TRACKING_LOCKED",
                f"Tracking Active – LDR Aligned (H_err: {h_err:+d}, V_err: {v_err:+d}) | {self._format_rotation_summary()}",
                cmd,
            )

        self.is_aligned = False
        serial_cmd: Optional[str] = None

        if settings.MOTOR_ENABLED:
            self.was_moving = True
            est_step = settings.AZ_ESTIMATED_DEG_PER_SEC * (settings.AZ_PULSE_MS / 1000.0)

            if az_dir == "RIGHT":
                self.azimuth_state = "RIGHT"
                self.azimuth_command = settings.AZ_NEUTRAL + settings.AZ_SPEED
                self._record_azimuth_pulse(est_step)
            elif az_dir == "LEFT":
                self.azimuth_state = "LEFT"
                self.azimuth_command = settings.AZ_NEUTRAL - settings.AZ_SPEED
                self._record_azimuth_pulse(-est_step)
            else:
                self.azimuth_state = "STOP"
                self.azimuth_command = settings.AZ_NEUTRAL
                self.last_azimuth_step_deg = 0.0

            if el_dir == "UP":
                self.elevation_state = "UP"
                new_el = min(settings.ELEVATION_MAX, self.panel_elevation + settings.ELEVATION_STEP_DEG)
                self.panel_elevation = new_el
                self._record_elevation_change(new_el)
            elif el_dir == "DOWN":
                self.elevation_state = "DOWN"
                new_el = max(settings.ELEVATION_MIN, self.panel_elevation - settings.ELEVATION_STEP_DEG)
                self.panel_elevation = new_el
                self._record_elevation_change(new_el)
            else:
                self.elevation_state = "HOLD"
                self.last_elevation_step_deg = 0.0

            self.elevation_angle = self.panel_elevation
            serial_cmd = f"CMD,MOVE,{az_dir},{el_dir}"
            decision_msg = (
                f"Tracking Active – LDR-Based Correction "
                f"(Az: {az_dir} {self.last_azimuth_step_deg:+.1f}°, "
                f"El: {el_dir} {self.last_elevation_step_deg:+.1f}°) | {self._format_rotation_summary()}"
            )
        else:
            self.was_moving = False
            self.azimuth_command = settings.AZ_NEUTRAL
            self.last_azimuth_step_deg = 0.0
            self.last_elevation_step_deg = 0.0
            self.azimuth_state = "STOP" if az_dir == "STOP" else f"WOULD MOVE {az_dir}"
            self.elevation_state = "HOLD" if el_dir == "HOLD" else f"WOULD MOVE {el_dir}"
            serial_cmd = None
            decision_msg = (
                f"Tracking Active – LDR-Based Correction [SAFETY TEST MODE: MOTOR_ENABLED=false] "
                f"(H_err: {h_err:+d} -> {self.azimuth_state} | V_err: {v_err:+d} -> {self.elevation_state})"
            )

        return (
            self.get_state(),
            self.get_panel_data(),
            "TRACKING_ACTIVE",
            decision_msg,
            serial_cmd,
        )

    def manual_jog(
        self,
        axis: str,
        direction: int,
        step: float = 1.0,
        esp32_connected: bool = False,
        emergency_stop_active: bool = False,
        duration_ms: Optional[int] = None,
    ) -> Tuple[MotorState, PanelData, Optional[str], Optional[str]]:
        """
        Applies safety-checked manual motor control in MANUAL mode.
        Returns (MotorState, PanelData, serial_cmd, error_or_none).
        """
        if emergency_stop_active:
            self.stop_all()
            return self.get_state(), self.get_panel_data(), None, "Emergency Stop is active. Reset E-Stop first."

        if not esp32_connected:
            self.stop_all()
            return self.get_state(), self.get_panel_data(), None, "ESP32 disconnected. Manual motor command blocked."

        serial_cmd: Optional[str] = None
        if axis == "azimuth":
            pulse_ms = duration_ms if duration_ms is not None else settings.AZ_PULSE_MS
            est_step = settings.AZ_ESTIMATED_DEG_PER_SEC * (pulse_ms / 1000.0)
            if direction > 0:
                raw_dir = "LEFT" if settings.AZIMUTH_REVERSE else "RIGHT"
                if settings.MOTOR_ENABLED:
                    self.azimuth_command = (
                        settings.AZ_NEUTRAL + settings.AZ_SPEED
                        if raw_dir == "RIGHT"
                        else settings.AZ_NEUTRAL - settings.AZ_SPEED
                    )
                    self._record_azimuth_pulse(est_step if raw_dir == "RIGHT" else -est_step)
                    self.azimuth_state = raw_dir
                    serial_cmd = f"CMD,AZ,{raw_dir},{pulse_ms}" if duration_ms is not None else f"CMD,AZ,{raw_dir}"
                else:
                    self.azimuth_command = settings.AZ_NEUTRAL
                    self.azimuth_state = f"WOULD MOVE {raw_dir}"
            elif direction < 0:
                raw_dir = "RIGHT" if settings.AZIMUTH_REVERSE else "LEFT"
                if settings.MOTOR_ENABLED:
                    self.azimuth_command = (
                        settings.AZ_NEUTRAL - settings.AZ_SPEED
                        if raw_dir == "LEFT"
                        else settings.AZ_NEUTRAL + settings.AZ_SPEED
                    )
                    self._record_azimuth_pulse(-est_step if raw_dir == "LEFT" else est_step)
                    self.azimuth_state = raw_dir
                    serial_cmd = f"CMD,AZ,{raw_dir},{pulse_ms}" if duration_ms is not None else f"CMD,AZ,{raw_dir}"
                else:
                    self.azimuth_command = settings.AZ_NEUTRAL
                    self.azimuth_state = f"WOULD MOVE {raw_dir}"
            else:
                self.azimuth_command = settings.AZ_NEUTRAL
                self.azimuth_state = "STOP"
                self.last_azimuth_step_deg = 0.0
                if settings.MOTOR_ENABLED:
                    serial_cmd = "CMD,AZ,STOP"

        elif axis == "elevation":
            eff_dir = -direction if settings.ELEVATION_REVERSE else direction
            if eff_dir > 0:
                if self.panel_elevation >= settings.ELEVATION_MAX:
                    self.elevation_state = "HOLD"
                    return self.get_state(), self.get_panel_data(), None, f"At maximum elevation limit ({settings.ELEVATION_MAX}°)."
                if settings.MOTOR_ENABLED:
                    new_el = round(min(settings.ELEVATION_MAX, self.panel_elevation + step), 1)
                    self.panel_elevation = new_el
                    self.elevation_angle = new_el
                    self._record_elevation_change(new_el)
                    self.elevation_state = "UP"
                    serial_cmd = f"CMD,EL,ANGLE,{int(round(new_el))}"
                else:
                    self.elevation_state = "WOULD MOVE UP"
            elif eff_dir < 0:
                if self.panel_elevation <= settings.ELEVATION_MIN:
                    self.elevation_state = "HOLD"
                    return self.get_state(), self.get_panel_data(), None, f"At minimum elevation limit ({settings.ELEVATION_MIN}°)."
                if settings.MOTOR_ENABLED:
                    new_el = round(max(settings.ELEVATION_MIN, self.panel_elevation - step), 1)
                    self.panel_elevation = new_el
                    self.elevation_angle = new_el
                    self._record_elevation_change(new_el)
                    self.elevation_state = "DOWN"
                    serial_cmd = f"CMD,EL,ANGLE,{int(round(new_el))}"
                else:
                    self.elevation_state = "WOULD MOVE DOWN"
            else:
                self.elevation_state = "HOLD"
                self.last_elevation_step_deg = 0.0
                if settings.MOTOR_ENABLED:
                    serial_cmd = "CMD,EL,STOP"

        return self.get_state(), self.get_panel_data(), serial_cmd, None

    def stop_all(self) -> Tuple[MotorState, PanelData]:
        """Emergency and fail-safe full stop: stop azimuth, hold elevation."""
        self.azimuth_state = "STOP"
        self.elevation_state = "HOLD"
        self.azimuth_command = settings.AZ_NEUTRAL
        self.last_azimuth_step_deg = 0.0
        self.last_elevation_step_deg = 0.0
        self.was_moving = False
        return self.get_state(), self.get_panel_data()

    def get_state(self) -> MotorState:
        return MotorState(
            azimuth=self.azimuth_state,
            elevation=self.elevation_state,
            azimuth_command=self.azimuth_command,
            elevation_angle=round(self.elevation_angle, 1),
            motor_enabled=settings.MOTOR_ENABLED,
            watchdog_active=self.was_moving,
            azimuth_rotated_deg=self.azimuth_rotated_deg,
            azimuth_total_travel_deg=self.azimuth_total_travel_deg,
            azimuth_pulse_count=self.azimuth_pulse_count,
            last_azimuth_step_deg=self.last_azimuth_step_deg,
            elevation_rotated_deg=self.elevation_rotated_deg,
            elevation_total_travel_deg=self.elevation_total_travel_deg,
            elevation_step_count=self.elevation_step_count,
            last_elevation_step_deg=self.last_elevation_step_deg,
            rotation_summary=self._format_rotation_summary(),
        )

    def get_panel_data(self) -> PanelData:
        return PanelData(
            azimuth=round(self.estimated_panel_azimuth, 1),
            estimated_azimuth=round(self.estimated_panel_azimuth, 1),
            azimuth_is_measured=False,
            azimuth_estimation_method="Commanded-pulse dead-reckoning (no physical azimuth encoder)",
            azimuth_movement_state=self.azimuth_state,
            azimuth_rotated_deg=self.azimuth_rotated_deg,
            azimuth_total_travel_deg=self.azimuth_total_travel_deg,
            elevation=round(self.panel_elevation, 1),
            elevation_rotated_deg=self.elevation_rotated_deg,
            elevation_total_travel_deg=self.elevation_total_travel_deg,
            horizontal_ldr_error=self.horizontal_ldr_error,
            vertical_ldr_error=self.vertical_ldr_error,
            horizontal_normalized=self.horizontal_normalized,
            vertical_normalized=self.vertical_normalized,
            optical_azimuth=None,
            optical_elevation=None,
            azimuth_error=float(self.horizontal_ldr_error) if self.horizontal_ldr_error is not None else 0.0,
            elevation_error=float(self.vertical_ldr_error) if self.vertical_ldr_error is not None else 0.0,
            is_aligned=self.is_aligned,
        )


motor_controller = MotorController()
