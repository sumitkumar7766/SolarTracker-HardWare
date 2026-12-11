"""
Motor Controller and Tracking Decision Logic
Manages MG995 continuous azimuth servo and positional elevation servo decisions.
Calculates independent panel position from real LDR sensors and motor state.
Decides motor movements by comparing Target Position with Current Panel Position.
"""
from typing import Tuple, Optional
from .config import settings
from .schemas import MotorState, PanelData

class MotorController:
    def __init__(self):
        # Current motor control status
        self.azimuth_state: str = "STOP"
        self.elevation_state: str = "HOLD"
        self.azimuth_command: int = settings.AZ_STOP  # 1500 us
        self.elevation_angle: float = settings.ELEVATION_INITIAL  # 90.0 deg

        # Independent Panel Position State (Section 6 & 7)
        # Never assumed to be pointing at the Sun; reflects actual current physical orientation
        self.panel_elevation: float = settings.ELEVATION_INITIAL  # 90.0 deg (10 - 170)
        self.estimated_panel_azimuth: float = 180.0  # 180.0 deg (0 - 360)

        # LDR Optical Orientation
        self.optical_panel_azimuth: Optional[float] = None
        self.optical_panel_elevation: Optional[float] = None
        self.last_az_err: float = 0.0
        self.last_el_err: float = 0.0
        self.is_aligned: bool = False

        # Slew rates: AZ_SPEED=40 gives ~4.0 deg/sec on MG995 continuous rotation servo
        # At 500ms cycle interval, approx 2.0 degrees per tick
        self.azimuth_slew_step_deg: float = 2.0
        self.elevation_step_deg: float = 1.0

    def update_panel_telemetry(
        self,
        target_azimuth: float,
        target_elevation: float,
        sun_azimuth: float,
        sun_elevation: float,
        lux: float,
        ldr_horizontal_error: Optional[int] = None,
        ldr_vertical_error: Optional[int] = None,
        horizontal_normalized: Optional[float] = None,
        vertical_normalized: Optional[float] = None,
        esp32_elevation_angle: Optional[float] = None,
        **kwargs
    ) -> PanelData:
        """
        Updates the solar panel's current physical position independently based strictly on
        real LDR sensor readings and motor state. Never assumes the panel is pointing at the Sun.
        """
        # 1. Update physical elevation servo angle if reported by ESP32 (GPIO 26)
        if esp32_elevation_angle is not None and settings.ELEVATION_MIN <= esp32_elevation_angle <= settings.ELEVATION_MAX:
            self.panel_elevation = float(esp32_elevation_angle)
            self.elevation_angle = self.panel_elevation

        # 2. Derive optical panel orientation independently from real 4-LDR differential readings
        if (
            lux >= settings.LOW_LIGHT_LUX
            and horizontal_normalized is not None
            and vertical_normalized is not None
        ):
            # Clamp normalized range to [-0.95, +0.95] for numerical stability
            h_norm = max(-0.95, min(0.95, horizontal_normalized))
            v_norm = max(-0.95, min(0.95, vertical_normalized))
            # Optical offset between panel face normal and incident light ray (FOV half-angle ~45 deg)
            optical_az_offset = h_norm * 45.0
            optical_el_offset = v_norm * 45.0
            self.optical_panel_azimuth = round((sun_azimuth - optical_az_offset) % 360.0, 1)
            self.optical_panel_elevation = round(
                max(settings.ELEVATION_MIN, min(settings.ELEVATION_MAX, sun_elevation - optical_el_offset)), 1
            )
        else:
            self.optical_panel_azimuth = None
            self.optical_panel_elevation = None

        # 3. Determine active current panel azimuth:
        # If optical sensor readings are available from LDR array, they directly reveal physical orientation!
        # Otherwise, use motor dead-reckoning (estimated_panel_azimuth).
        active_azimuth = self.optical_panel_azimuth if self.optical_panel_azimuth is not None else self.estimated_panel_azimuth

        # 4. Calculate true angular errors between Target and Current Panel orientation
        # Circular azimuth difference (-180 to +180)
        self.last_az_err = round((target_azimuth - active_azimuth + 180.0) % 360.0 - 180.0, 1)
        self.last_el_err = round(target_elevation - self.panel_elevation, 1)

        # 5. Deadband & Optical Balance Check
        az_in_deadband = abs(self.last_az_err) <= settings.AZIMUTH_DEADBAND
        el_in_deadband = abs(self.last_el_err) <= settings.ELEVATION_DEADBAND
        ldr_balanced = True
        if ldr_horizontal_error is not None and ldr_vertical_error is not None:
            ldr_balanced = (abs(ldr_horizontal_error) < 150) and (abs(ldr_vertical_error) < 150)

        self.is_aligned = az_in_deadband and el_in_deadband and ldr_balanced

        return self.get_panel_data()

    def compute_auto_decision(
        self,
        lux: float,
        ldr_horizontal_error: Optional[int] = None,
        ldr_vertical_error: Optional[int] = None,
        target_azimuth: Optional[float] = None,
        target_elevation: Optional[float] = None,
        sun_azimuth: Optional[float] = None,
        sun_elevation: Optional[float] = None,
        horizontal_normalized: Optional[float] = None,
        vertical_normalized: Optional[float] = None,
        esp32_elevation_angle: Optional[float] = None,
        **kwargs
    ) -> Tuple[MotorState, PanelData, str, bool, Optional[str]]:
        """
        Computes tracking decisions under AUTO mode based on difference between
        ML Target Position and Current Panel Position (never assuming panel is at Sun).
        Returns:
            (MotorState, PanelData, decision_reason, is_locked, serial_command_or_none)
        """
        # If full telemetry arguments are supplied, update telemetry first
        if target_azimuth is not None and sun_azimuth is not None:
            self.update_panel_telemetry(
                target_azimuth=target_azimuth,
                target_elevation=target_elevation or 0.0,
                sun_azimuth=sun_azimuth,
                sun_elevation=sun_elevation or 0.0,
                lux=lux,
                ldr_horizontal_error=ldr_horizontal_error,
                ldr_vertical_error=ldr_vertical_error,
                horizontal_normalized=horizontal_normalized,
                vertical_normalized=vertical_normalized,
                esp32_elevation_angle=esp32_elevation_angle,
                **kwargs
            )

        # Low light safety condition (Section 17)
        if lux < settings.LOW_LIGHT_LUX:
            self.stop_all()
            return (
                self.get_state(),
                self.get_panel_data(),
                f"NO SUN: Ambient Lux ({lux:.1f}) below threshold (<150 Lux)",
                False,
                "CMD,MOTOR,STOP"
            )

        # Deadband & Alignment Check (Comparing Panel Position vs Target Position)
        az_in_deadband = abs(self.last_az_err) <= settings.AZIMUTH_DEADBAND
        el_in_deadband = abs(self.last_el_err) <= settings.ELEVATION_DEADBAND

        if self.is_aligned:
            self.azimuth_state = "STOP"
            self.azimuth_command = settings.AZ_STOP
            self.elevation_state = "HOLD"
            decision = (
                f"TRACKING LOCKED: Sun aligned with panel within tolerance "
                f"(ΔAz: {self.last_az_err:+.1f}°, ΔEl: {self.last_el_err:+.1f}°)"
            )
            cmd = "CMD,MOTOR,STOP" if settings.MOTOR_ENABLED else None
            return self.get_state(), self.get_panel_data(), decision, True, cmd

        # Azimuth Motor Decision (Turning Panel towards Target Azimuth)
        serial_cmd: Optional[str] = None
        az_cmd_str: Optional[str] = None

        if az_in_deadband:
            self.azimuth_state = "STOP"
            self.azimuth_command = settings.AZ_STOP
            az_cmd_str = "CMD,AZ,STOP"
        else:
            # Positive error means target is to the RIGHT (clockwise) of panel
            turn_right = (self.last_az_err > 0)
            if settings.AZIMUTH_REVERSE:
                turn_right = not turn_right

            if turn_right:
                raw_az = "RIGHT"
                self.azimuth_command = settings.AZ_STOP + settings.AZ_SPEED  # 1540 us
                az_cmd_str = "CMD,AZ,RIGHT"
                self.estimated_panel_azimuth = (self.estimated_panel_azimuth + self.azimuth_slew_step_deg) % 360.0
            else:
                raw_az = "LEFT"
                self.azimuth_command = settings.AZ_STOP - settings.AZ_SPEED  # 1460 us
                az_cmd_str = "CMD,AZ,LEFT"
                self.estimated_panel_azimuth = (self.estimated_panel_azimuth - self.azimuth_slew_step_deg) % 360.0

            self.azimuth_state = raw_az if settings.MOTOR_ENABLED else f"WOULD MOVE {raw_az}"

        # Elevation Motor Decision (Tilting Panel towards Target Elevation)
        el_cmd_str: Optional[str] = None

        if el_in_deadband:
            self.elevation_state = "HOLD"
            el_cmd_str = "CMD,EL,STOP"
        else:
            # Positive error means target is HIGHER than panel -> tilt UP
            tilt_up = (self.last_el_err > 0)
            if settings.ELEVATION_REVERSE:
                tilt_up = not tilt_up

            if tilt_up:
                raw_el = "UP"
                el_cmd_str = "CMD,EL,UP"
                self.panel_elevation = min(settings.ELEVATION_MAX, self.panel_elevation + self.elevation_step_deg)
            else:
                raw_el = "DOWN"
                el_cmd_str = "CMD,EL,DOWN"
                self.panel_elevation = max(settings.ELEVATION_MIN, self.panel_elevation - self.elevation_step_deg)

            self.elevation_angle = self.panel_elevation
            self.elevation_state = raw_el if settings.MOTOR_ENABLED else f"WOULD MOVE {raw_el}"

        # Determine serial command to dispatch if MOTOR_ENABLED is True
        if settings.MOTOR_ENABLED:
            if not az_in_deadband:
                serial_cmd = az_cmd_str
            elif not el_in_deadband:
                serial_cmd = el_cmd_str
            else:
                serial_cmd = "CMD,MOTOR,STOP"
        else:
            serial_cmd = None

        decision_str = (
            f"Tracking Error -> Azimuth: {self.last_az_err:+.1f}° ({self.azimuth_state}) | "
            f"Elevation: {self.last_el_err:+.1f}° ({self.elevation_state})"
        )
        if not settings.MOTOR_ENABLED:
            decision_str += " [SAFETY TEST MODE]"

        return self.get_state(), self.get_panel_data(), decision_str, False, serial_cmd

    def manual_jog(self, axis: str, direction: int, step: float = 1.0) -> Tuple[MotorState, PanelData, Optional[str]]:
        """Applies manual jog step to specified axis in MANUAL mode."""
        serial_cmd: Optional[str] = None
        if axis == "azimuth":
            if direction > 0:
                raw_dir = "RIGHT"
                self.azimuth_command = settings.AZ_STOP + settings.AZ_SPEED
                self.estimated_panel_azimuth = (self.estimated_panel_azimuth + step) % 360.0
                cmd = "CMD,AZ,RIGHT"
            elif direction < 0:
                raw_dir = "LEFT"
                self.azimuth_command = settings.AZ_STOP - settings.AZ_SPEED
                self.estimated_panel_azimuth = (self.estimated_panel_azimuth - step) % 360.0
                cmd = "CMD,AZ,LEFT"
            else:
                raw_dir = "STOP"
                self.azimuth_command = settings.AZ_STOP
                cmd = "CMD,AZ,STOP"

            self.azimuth_state = raw_dir if settings.MOTOR_ENABLED else f"WOULD MOVE {raw_dir}"
            if settings.MOTOR_ENABLED:
                serial_cmd = cmd

        elif axis == "elevation":
            if direction > 0:
                raw_dir = "UP"
                self.panel_elevation = min(settings.ELEVATION_MAX, self.panel_elevation + step)
                self.elevation_angle = self.panel_elevation
                cmd = "CMD,EL,UP"
            elif direction < 0:
                raw_dir = "DOWN"
                self.panel_elevation = max(settings.ELEVATION_MIN, self.panel_elevation - step)
                self.elevation_angle = self.panel_elevation
                cmd = "CMD,EL,DOWN"
            else:
                raw_dir = "HOLD"
                cmd = "CMD,EL,STOP"

            self.elevation_state = raw_dir if settings.MOTOR_ENABLED else f"WOULD MOVE {raw_dir}"
            if settings.MOTOR_ENABLED:
                serial_cmd = cmd

        return self.get_state(), self.get_panel_data(), serial_cmd

    def stop_all(self) -> Tuple[MotorState, PanelData]:
        """Emergency and fail-safe full stop for both motors."""
        self.azimuth_state = "STOP"
        self.elevation_state = "HOLD"
        self.azimuth_command = settings.AZ_STOP
        return self.get_state(), self.get_panel_data()

    def get_state(self) -> MotorState:
        return MotorState(
            azimuth=self.azimuth_state,
            elevation=self.elevation_state,
            azimuth_command=self.azimuth_command,
            elevation_angle=round(self.elevation_angle, 1)
        )

    def get_panel_data(self) -> PanelData:
        active_az = self.optical_panel_azimuth if self.optical_panel_azimuth is not None else self.estimated_panel_azimuth
        return PanelData(
            azimuth=round(active_az, 1),
            estimated_azimuth=round(self.estimated_panel_azimuth, 1),
            elevation=round(self.panel_elevation, 1),
            optical_azimuth=self.optical_panel_azimuth,
            optical_elevation=self.optical_panel_elevation,
            azimuth_error=round(self.last_az_err, 1),
            elevation_error=round(self.last_el_err, 1),
            is_aligned=self.is_aligned
        )

motor_controller = MotorController()
