"""
Central Solar Tracker State Coordinator
Coordinates:
  - Real USB Serial Ingestion (ESP32 @ 115200 baud)
  - pvlib Astronomical Ephemeris (Sun Azimuth, Elevation, >=30° Gate)
  - Mandatory 4-LDR Primary Closed-Loop Tracking
  - Independent Sun Position vs Hardware Panel State
  - Advisory Pre-trained ML Model (solar_tracker_model.pkl, 20 validated features)
  - Fail-Safe Watchdogs & WebSocket Live Telemetry Broadcast
"""
import asyncio
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import settings
from .schemas import (
    TrackerState, SystemState, SunData, PanelData, TargetData, SolarData,
    LDRData, SensorStatusData, EnvironmentData, ElectricalData, MLData,
    MotorState, StopState, ConfigData, SerialEvent, ConfigUpdateRequest
)
from .solar_position import solar_engine
from .ml_model import ml_engine
from .sensor_processor import parse_esp32_packet
from .motor_controller import motor_controller
from .websocket_manager import ws_manager
from .energy_tracker import energy_tracker
from .telemetry_logger import telemetry_logger


class SolarTrackerCoordinator:
    def __init__(self):
        self.state = TrackerState()
        self.loop: asyncio.AbstractEventLoop = None
        self.serial_manager = None
        self.last_broadcast_time = 0.0
        self.last_packet_epoch = 0.0
        self.last_valid_solar_epoch = 0.0
        self._heartbeat_task = None

        self._init_defaults()

    def _build_config_data(self) -> ConfigData:
        return ConfigData(
            motor_enabled=settings.MOTOR_ENABLED,
            min_sun_elevation_deg=settings.MIN_SUN_ELEVATION_DEG,
            az_deadzone=settings.AZ_DEADZONE,
            el_deadzone=settings.EL_DEADZONE,
            az_neutral=settings.AZ_NEUTRAL,
            az_speed=settings.AZ_SPEED,
            az_pulse_ms=settings.AZ_PULSE_MS,
            azimuth_reverse=settings.AZIMUTH_REVERSE,
            elevation_reverse=settings.ELEVATION_REVERSE,
            elevation_min=settings.ELEVATION_MIN,
            elevation_max=settings.ELEVATION_MAX,
            elevation_step_deg=settings.ELEVATION_STEP_DEG,
            ldr_top_offset=settings.LDR_TOP_OFFSET,
            ldr_bottom_offset=settings.LDR_BOTTOM_OFFSET,
            ldr_left_offset=settings.LDR_LEFT_OFFSET,
            ldr_right_offset=settings.LDR_RIGHT_OFFSET,
            serial_port=settings.SERIAL_PORT,
        )

    def _apply_solar_ephem(self, ephem: dict):
        if ephem["is_valid"]:
            self.last_valid_solar_epoch = time.time()

        self.state.sun = SunData(
            azimuth=ephem["Solar_Azimuth_deg"],
            elevation=ephem["Solar_Elevation_deg"],
            tracking_eligible=ephem["tracking_eligible"],
            min_tracking_elevation_deg=ephem["min_tracking_elevation_deg"],
            status=ephem["status"],
            is_valid=ephem["is_valid"],
            error=ephem["error"],
            latitude=ephem["latitude"],
            longitude=ephem["longitude"],
            timezone=ephem["timezone"],
        )
        self.state.solar = SolarData(
            azimuth=ephem["Solar_Azimuth_deg"],
            elevation=ephem["Solar_Elevation_deg"],
            baseline_azimuth=ephem["Baseline_Azimuth_deg"],
            baseline_elevation=ephem["Baseline_Elevation_deg"],
            tracking_eligible=ephem["tracking_eligible"],
            min_tracking_elevation_deg=ephem["min_tracking_elevation_deg"],
            status=ephem["status"],
            is_valid=ephem["is_valid"],
            error=ephem["error"],
        )

    def _clear_live_sensors(self, sensor_state: str = "DISCONNECTED"):
        self.state.ldr = LDRData(is_valid=False, error="No live telemetry from ESP32")
        self.state.sensors = SensorStatusData(
            ldr=sensor_state,
            bh1750=sensor_state,
            power_estimate=sensor_state,
            ina260="NOT_EQUIPPED",
            dht22=sensor_state,
        )
        self.state.environment = EnvironmentData(
            lux=None,
            temperature=None,
            humidity=None,
            light_status=sensor_state,
        )
        self.state.electrical = ElectricalData(
            voltage=None,
            current=None,
            power=None,
            power_source="UNAVAILABLE",
            energy_today=energy_tracker.get_energy_today(),
        )
        self.state.ml = MLData(
            azimuth_correction=None,
            elevation_correction=None,
            target_azimuth=None,
            target_elevation=None,
            is_valid=False,
            status="WAITING FOR ESP32 TELEMETRY",
            decision="WAITING FOR ESP32 TELEMETRY",
        )
        self.state.target = TargetData(azimuth=None, elevation=None)

    def _init_defaults(self):
        now_dt = datetime.now(ZoneInfo(settings.TIMEZONE))
        now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
        ephem = solar_engine.calculate(now_dt)

        self.state.timestamp = now_str
        self.state.system = SystemState(
            status="STOPPED",
            status_message="System initialized. Press Track Sun to begin tracking.",
            mode="STOPPED",
            tracking_requested=False,
            emergency_stop_active=False,
            esp32_connected=False,
            telemetry_fresh=False,
            model_loaded=ml_engine.is_loaded,
            motor_enabled=settings.MOTOR_ENABLED,
            last_update=now_str,
        )
        self._apply_solar_ephem(ephem)
        self.state.panel = motor_controller.get_panel_data()
        self.state.motors = motor_controller.get_state()
        self.state.stop = StopState(
            is_stopped=True,
            reason="Initial system startup in STOPPED state (motors disabled until Track Sun)",
        )
        self.state.config = self._build_config_data()
        self._clear_live_sensors("DISCONNECTED")

    def set_event_loop(self, loop: asyncio.AbstractEventLoop):
        self.loop = loop
        if self._heartbeat_task is None and self.loop and not self.loop.is_closed():
            self._heartbeat_task = self.loop.create_task(self._standalone_heartbeat_loop())

    def set_serial_manager(self, serial_mgr):
        self.serial_manager = serial_mgr
        self.state.config = self._build_config_data()

    def _sync_serial_events(self):
        if self.serial_manager:
            raw_events = self.serial_manager.get_recent_events(limit=60)
            self.state.serial_events = [SerialEvent(**ev) for ev in raw_events]

    def on_esp32_notification(self, level: str, line: str):
        """Handles ACK/WARN/ERR messages from ESP32."""
        if line == "WARN,WATCHDOG_TIMEOUT_MOTORS_STOPPED":
            motor_controller.stop_all()
            self.state.motors = motor_controller.get_state()
            self.state.panel = motor_controller.get_panel_data()
            self.state.system.status = "STOPPED"
            self.state.system.status_message = "ESP32 Watchdog Timeout – Motors Stopped"
            self.state.stop = StopState(is_stopped=True, reason="ESP32 3s communication watchdog triggered")
            self._sync_serial_events()
            self._schedule_broadcast()

    async def _standalone_heartbeat_loop(self):
        """
        Runs every 500 ms:
        - Updates real astronomical Sun position via pvlib
        - Enforces telemetry freshness, solar validity, and <30° safety gates
        - Broadcasts live state via WebSocket
        """
        while True:
            try:
                await asyncio.sleep(0.5)
                now_dt = datetime.now(ZoneInfo(settings.TIMEZONE))
                now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
                self.state.timestamp = now_str
                self.state.system.last_update = now_str
                self.state.system.motor_enabled = settings.MOTOR_ENABLED
                self.state.system.model_loaded = ml_engine.is_loaded
                self.state.config = self._build_config_data()
                self._sync_serial_events()

                # 1. Always recalculate real pvlib astronomical ephemeris
                ephem = solar_engine.calculate(now_dt)
                self._apply_solar_ephem(ephem)

                # 2. Check telemetry staleness when ESP32 is connected
                if self.state.system.esp32_connected and self.last_packet_epoch > 0:
                    age_sec = time.time() - self.last_packet_epoch
                    if age_sec > (settings.TELEMETRY_TIMEOUT_MS / 1000.0):
                        self.state.system.telemetry_fresh = False
                        motor_controller.stop_all()
                        if self.serial_manager:
                            self.serial_manager.send_command("CMD,MOTOR,STOP")
                        self.state.motors = motor_controller.get_state()
                        self.state.panel = motor_controller.get_panel_data()
                        self._clear_live_sensors("STALE")
                        self.state.system.status = "ESP32_DISCONNECTED"
                        self.state.system.status_message = "Telemetry timeout (>3s) – Motors safely stopped"
                        self.state.stop = StopState(is_stopped=True, reason="ESP32 telemetry timeout (>3s)")

                # 3. Check solar position loss
                solar_age = time.time() - self.last_valid_solar_epoch if self.last_valid_solar_epoch > 0 else 0.0
                if not ephem["is_valid"] or solar_age > settings.SOLAR_DATA_MAX_AGE_SEC:
                    if self.state.system.tracking_requested:
                        motor_controller.stop_all()
                        if self.serial_manager:
                            self.serial_manager.send_command("CMD,MOTOR,STOP")
                        self.state.motors = motor_controller.get_state()
                        self.state.system.status = "SOLAR_DATA_LOST"
                        self.state.system.status_message = "Solar position data unavailable – Motors safely stopped"
                        self.state.stop = StopState(is_stopped=True, reason="Solar position data lost/invalid")

                # 4. Enforce disconnected state cleanly
                if not self.state.system.esp32_connected:
                    motor_controller.stop_all()
                    self.state.system.telemetry_fresh = False
                    self.state.system.status = (
                        "EMERGENCY_STOP" if self.state.system.emergency_stop_active else "ESP32_DISCONNECTED"
                    )
                    self.state.system.status_message = (
                        "Emergency Stop Engaged – All Motors Halted"
                        if self.state.system.emergency_stop_active
                        else "ESP32 Disconnected – Waiting for USB Serial"
                    )
                    self.state.stop = StopState(
                        is_stopped=True,
                        reason=self.state.system.status_message,
                    )
                    self._clear_live_sensors("DISCONNECTED")
                    self.state.motors = motor_controller.get_state()
                    self.state.panel = motor_controller.get_panel_data()

                await ws_manager.broadcast(self.state.model_dump())
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"[COORDINATOR HEARTBEAT ERROR] {e}")

    def on_serial_status_changed(self, connected: bool):
        """Callback invoked when ESP32 USB serial connects or disconnects."""
        self.state.system.esp32_connected = connected
        now_dt = datetime.now(ZoneInfo(settings.TIMEZONE))
        self.state.system.last_update = now_dt.strftime("%Y-%m-%d %H:%M:%S")

        if not connected:
            self.state.system.telemetry_fresh = False
            motor_controller.stop_all()
            self.state.motors = motor_controller.get_state()
            self.state.panel = motor_controller.get_panel_data()
            self._clear_live_sensors("DISCONNECTED")
            self.state.system.status = (
                "EMERGENCY_STOP" if self.state.system.emergency_stop_active else "ESP32_DISCONNECTED"
            )
            self.state.system.status_message = "ESP32 Disconnected – Motors Safely Stopped"
            self.state.stop = StopState(is_stopped=True, reason="ESP32 disconnected")
            print("[COORDINATOR] ESP32 Disconnected -> Fail-Safe Motor Stop Triggered.")
        else:
            self.last_packet_epoch = time.time()
            if not self.state.system.emergency_stop_active:
                self.state.system.status = "STOPPED"
                self.state.system.status_message = "ESP32 Connected. Press Track Sun to start tracking."
                self.state.stop = StopState(is_stopped=True, reason="ESP32 connected. Standby until Track Sun.")
            print("[COORDINATOR] ESP32 Connected via USB Serial -> Ready for Telemetry.")

        self._sync_serial_events()
        self._schedule_broadcast()

    def on_esp32_packet(self, line: str):
        """Callback invoked when a telemetry CSV packet arrives from ESP32."""
        sensor_data = parse_esp32_packet(line)
        if not sensor_data:
            return

        now_dt = datetime.now(ZoneInfo(settings.TIMEZONE))
        now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
        self.last_packet_epoch = time.time()

        self.state.timestamp = now_str
        self.state.system.last_update = now_str
        self.state.system.esp32_connected = True
        self.state.system.telemetry_fresh = True
        self.state.system.motor_enabled = settings.MOTOR_ENABLED
        self.state.system.model_loaded = ml_engine.is_loaded
        self.state.config = self._build_config_data()

        # 1. Update REAL Astronomical Ephemeris via pvlib
        ephem = solar_engine.calculate(now_dt)
        self._apply_solar_ephem(ephem)

        # 2. Update Real 4-LDR Readings & Validity (NO simulated/fake values)
        ldr_valid = sensor_data["ldr_valid"]
        self.state.ldr = LDRData(
            top=sensor_data["Top_LDR"],
            bottom=sensor_data["Bottom_LDR"],
            left=sensor_data["Left_LDR"],
            right=sensor_data["Right_LDR"],
            horizontal_error=sensor_data["Horizontal_Error"],
            vertical_error=sensor_data["Vertical_Error"],
            horizontal_normalized=sensor_data["Horizontal_Normalized"],
            vertical_normalized=sensor_data["Vertical_Normalized"],
            is_valid=ldr_valid,
            error=sensor_data["ldr_error"],
        )

        # 3. Update Sensor Connection Health Statuses
        self.state.sensors = SensorStatusData(
            ldr="OK" if ldr_valid else "INVALID",
            bh1750="OK" if sensor_data["bh1750_ok"] else "UNAVAILABLE",
            power_estimate="LUX_ESTIMATE" if sensor_data["power_estimate_ok"] else "UNAVAILABLE",
            ina260="NOT_EQUIPPED",
            dht22="OK" if sensor_data["dht22_ok"] else "UNAVAILABLE",
        )

        # 4. Update Environment & Lux-Estimated Electrical Readings (None when unavailable)
        self.state.environment = EnvironmentData(
            lux=sensor_data["Lux"],
            temperature=sensor_data["Temperature_C"],
            humidity=sensor_data["Humidity_percent"],
            light_status=sensor_data["Light_Status"],
        )

        power_w = sensor_data["Power_W"]
        energy_today = (
            energy_tracker.accumulate(power_w, now_dt)
            if power_w is not None
            else energy_tracker.get_energy_today()
        )
        self.state.electrical = ElectricalData(
            voltage=sensor_data["Voltage_V"],
            current=sensor_data["Current_A"],
            power=power_w,
            power_source=sensor_data["power_source"],
            energy_today=energy_today,
        )

        # 5. Advisory ML Inference (strictly validated 20-feature vector; never overrides 4-LDR safety)
        input_feature_dict = {
            "time_sin": ephem["time_sin"],
            "time_cos": ephem["time_cos"],
            "Solar_Azimuth_deg": ephem["Solar_Azimuth_deg"],
            "Solar_Elevation_deg": ephem["Solar_Elevation_deg"],
            "Baseline_Azimuth_deg": ephem["Baseline_Azimuth_deg"],
            "Baseline_Elevation_deg": ephem["Baseline_Elevation_deg"],
            "Top_LDR": sensor_data["Top_LDR"],
            "Bottom_LDR": sensor_data["Bottom_LDR"],
            "Left_LDR": sensor_data["Left_LDR"],
            "Right_LDR": sensor_data["Right_LDR"],
            "Horizontal_Error": sensor_data["Horizontal_Error"],
            "Vertical_Error": sensor_data["Vertical_Error"],
            "Horizontal_Normalized": sensor_data["Horizontal_Normalized"],
            "Vertical_Normalized": sensor_data["Vertical_Normalized"],
            "Lux": sensor_data["Lux"],
            "Temperature_C": sensor_data["Temperature_C"],
            "Humidity_percent": sensor_data["Humidity_percent"],
            "Voltage_V": sensor_data["Voltage_V"],
            "Current_A": sensor_data["Current_A"],
            "Power_W": sensor_data["Power_W"],
        }

        missing_or_invalid = ml_engine.validate_features(input_feature_dict)
        if not ml_engine.is_loaded:
            self.state.ml.is_valid = False
            self.state.ml.azimuth_correction = None
            self.state.ml.elevation_correction = None
            self.state.ml.target_azimuth = None
            self.state.ml.target_elevation = None
            self.state.ml.status = "MODEL_NOT_LOADED"
            self.state.target = TargetData(azimuth=None, elevation=None)
        elif missing_or_invalid:
            self.state.ml.is_valid = False
            self.state.ml.azimuth_correction = None
            self.state.ml.elevation_correction = None
            self.state.ml.target_azimuth = None
            self.state.ml.target_elevation = None
            self.state.ml.status = f"SKIPPED (Missing/Invalid: {', '.join(missing_or_invalid[:4])})"
            self.state.target = TargetData(azimuth=None, elevation=None)
        else:
            try:
                az_corr, el_corr = ml_engine.predict(input_feature_dict)
                base_az = ephem["Baseline_Azimuth_deg"]
                base_el = ephem["Baseline_Elevation_deg"]
                t_az = round((base_az + az_corr) % 360.0, 2)
                t_el = round(max(settings.ELEVATION_MIN, min(settings.ELEVATION_MAX, base_el + el_corr)), 2)

                self.state.ml.azimuth_correction = az_corr
                self.state.ml.elevation_correction = el_corr
                self.state.ml.target_azimuth = t_az
                self.state.ml.target_elevation = t_el
                self.state.ml.is_valid = True
                self.state.ml.status = "PREDICTION_ACTIVE (ADVISORY)"
                self.state.target = TargetData(azimuth=t_az, elevation=t_el)
            except Exception as e:
                self.state.ml.is_valid = False
                self.state.ml.azimuth_correction = None
                self.state.ml.elevation_correction = None
                self.state.ml.target_azimuth = None
                self.state.ml.target_elevation = None
                self.state.ml.status = f"ML_ERROR ({e})"
                self.state.target = TargetData(azimuth=None, elevation=None)

        # 6. Execute Mandatory Tracking State Machine & Motor Dispatch
        if self.state.system.emergency_stop_active:
            motor_controller.stop_all()
            motor_controller.update_panel_telemetry(
                ldr_horizontal_error=sensor_data["Horizontal_Error"],
                ldr_vertical_error=sensor_data["Vertical_Error"],
                horizontal_normalized=sensor_data["Horizontal_Normalized"],
                vertical_normalized=sensor_data["Vertical_Normalized"],
                esp32_elevation_angle=sensor_data["Elevation_Servo_Angle"],
                ldr_valid=ldr_valid,
            )
            self.state.motors = motor_controller.get_state()
            self.state.panel = motor_controller.get_panel_data()
            self.state.system.status = "EMERGENCY_STOP"
            self.state.system.status_message = "Emergency Stop Engaged – All Motors Halted"
            self.state.ml.decision = "EMERGENCY STOP ACTIVE"
            self.state.stop = StopState(is_stopped=True, reason="Emergency Stop latched")
            if self.serial_manager:
                self.serial_manager.send_command("CMD,MOTOR,STOP")

        elif self.state.system.mode == "STOPPED" or (
            self.state.system.mode == "AUTO" and not self.state.system.tracking_requested
        ):
            was_moving = motor_controller.was_moving
            motor_controller.stop_all()
            motor_controller.update_panel_telemetry(
                ldr_horizontal_error=sensor_data["Horizontal_Error"],
                ldr_vertical_error=sensor_data["Vertical_Error"],
                horizontal_normalized=sensor_data["Horizontal_Normalized"],
                vertical_normalized=sensor_data["Vertical_Normalized"],
                esp32_elevation_angle=sensor_data["Elevation_Servo_Angle"],
                ldr_valid=ldr_valid,
            )
            self.state.motors = motor_controller.get_state()
            self.state.panel = motor_controller.get_panel_data()
            self.state.system.status = "STOPPED"
            self.state.system.status_message = "Tracker standby. Press Track Sun to begin automatic tracking."
            self.state.ml.decision = "STANDBY – PRESS TRACK SUN"
            self.state.stop = StopState(is_stopped=True, reason="Waiting for user to click Track Sun")
            if was_moving and self.serial_manager:
                self.serial_manager.send_command("CMD,MOTOR,STOP")

        elif self.state.system.mode == "MANUAL":
            motor_controller.update_panel_telemetry(
                ldr_horizontal_error=sensor_data["Horizontal_Error"],
                ldr_vertical_error=sensor_data["Vertical_Error"],
                horizontal_normalized=sensor_data["Horizontal_Normalized"],
                vertical_normalized=sensor_data["Vertical_Normalized"],
                esp32_elevation_angle=sensor_data["Elevation_Servo_Angle"],
                esp32_azimuth_command=sensor_data["Azimuth_Command"],
                ldr_valid=ldr_valid,
            )
            if abs(motor_controller.last_elevation_step_deg) < 0.01:
                motor_controller.elevation_state = "HOLD"
            self.state.motors = motor_controller.get_state()
            self.state.panel = motor_controller.get_panel_data()
            self.state.system.status = "MANUAL"
            self.state.system.status_message = "Manual Mode – Use D-Pad Controls"
            self.state.ml.decision = "MANUAL CONTROL MODE"
            self.state.stop = StopState(is_stopped=False, reason=None)

        elif self.state.system.mode == "AUTO" and self.state.system.tracking_requested:
            motor_state, panel_data, status_code, decision_msg, serial_cmd = motor_controller.compute_auto_decision(
                sun_elevation=ephem["Solar_Elevation_deg"],
                sun_valid=ephem["is_valid"],
                ldr_valid=ldr_valid,
                ldr_horizontal_error=sensor_data["Horizontal_Error"],
                ldr_vertical_error=sensor_data["Vertical_Error"],
                esp32_connected=self.state.system.esp32_connected,
                emergency_stop_active=self.state.system.emergency_stop_active,
                horizontal_normalized=sensor_data["Horizontal_Normalized"],
                vertical_normalized=sensor_data["Vertical_Normalized"],
                esp32_elevation_angle=sensor_data["Elevation_Servo_Angle"],
            )
            self.state.motors = motor_state
            self.state.panel = panel_data
            self.state.system.status = status_code
            self.state.system.status_message = decision_msg
            self.state.ml.decision = decision_msg

            if serial_cmd and self.serial_manager:
                self.serial_manager.send_command(serial_cmd)

            if status_code in ("PAUSED_LOW_SUN_ELEVATION", "INVALID_LDR", "SOLAR_DATA_LOST", "ESP32_DISCONNECTED", "EMERGENCY_STOP"):
                self.state.stop = StopState(is_stopped=True, reason=decision_msg)
            else:
                self.state.stop = StopState(is_stopped=False, reason=None)

        # 7. Log Telemetry & ML Dataset Record Locally into backend/data/
        try:
            log_payload = {
                **sensor_data,
                "time_sin": ephem.get("time_sin"),
                "time_cos": ephem.get("time_cos"),
                "sun_azimuth": self.state.sun.azimuth,
                "sun_elevation": self.state.sun.elevation,
                "baseline_azimuth": self.state.solar.baseline_azimuth,
                "baseline_elevation": self.state.solar.baseline_elevation,
                "panel_azimuth": self.state.panel.estimated_azimuth,
                "panel_elevation": self.state.panel.elevation,
                "azimuth_error": self.state.panel.horizontal_ldr_error,
                "elevation_error": self.state.panel.vertical_ldr_error,
                "is_aligned": self.state.panel.is_aligned,
                "mode": self.state.system.mode,
                "status": self.state.system.status,
            }
            telemetry_logger.log_record(log_payload)
        except Exception as e:
            print(f"[DATA LOGGER ERROR] {e}")

        self._sync_serial_events()
        self._schedule_broadcast()

    def start_tracking(self):
        """Starts automatic tracking state machine (called by Track Sun button)."""
        if self.state.system.emergency_stop_active:
            raise ValueError("Emergency Stop is latched. Reset Emergency Stop before starting tracking.")

        self.state.system.tracking_requested = True
        self.state.system.mode = "AUTO"

        # Immediately evaluate current solar & connection gates
        if not self.state.system.esp32_connected:
            motor_controller.stop_all()
            self.state.system.status = "ESP32_DISCONNECTED"
            self.state.system.status_message = "Track Sun armed – waiting for ESP32 USB Serial"
            self.state.stop = StopState(is_stopped=True, reason=self.state.system.status_message)
        elif not self.state.sun.is_valid or self.state.sun.elevation is None:
            motor_controller.stop_all()
            self.state.system.status = "SOLAR_DATA_LOST"
            self.state.system.status_message = "Solar position unavailable – motors safely stopped"
            self.state.stop = StopState(is_stopped=True, reason=self.state.system.status_message)
        elif self.state.sun.elevation < settings.MIN_SUN_ELEVATION_DEG:
            motor_controller.stop_all()
            self.state.system.status = "PAUSED_LOW_SUN_ELEVATION"
            self.state.system.status_message = f"Tracking Paused – Sun Elevation Below {settings.MIN_SUN_ELEVATION_DEG:.0f}°"
            self.state.stop = StopState(is_stopped=True, reason=self.state.system.status_message)
            if self.serial_manager and settings.MOTOR_ENABLED:
                self.serial_manager.send_command("CMD,MOTOR,STOP")
        else:
            self.state.system.status = "TRACKING_ACTIVE"
            self.state.system.status_message = "Tracking Active – LDR-Based Correction"
            self.state.stop = StopState(is_stopped=False, reason=None)

        self.state.motors = motor_controller.get_state()
        self.state.panel = motor_controller.get_panel_data()
        self._sync_serial_events()
        self._schedule_broadcast()

    def stop_tracking(self, reason: str = "Tracking stopped by user"):
        """Stops automatic/manual tracking cleanly without latching Emergency Stop."""
        self.state.system.tracking_requested = False
        self.state.system.mode = "STOPPED"
        if not self.state.system.emergency_stop_active:
            self.state.system.status = "STOPPED"
            self.state.system.status_message = reason
        motor_controller.stop_all()
        if self.serial_manager:
            self.serial_manager.send_command("CMD,MOTOR,STOP")
        self.state.motors = motor_controller.get_state()
        self.state.panel = motor_controller.get_panel_data()
        self.state.stop = StopState(is_stopped=True, reason=reason)
        self._sync_serial_events()
        self._schedule_broadcast()

    def set_mode(self, mode: str):
        """Switches tracking mode between AUTO, MANUAL, STOPPED."""
        mode_upper = mode.upper()
        if mode_upper not in ("AUTO", "MANUAL", "STOPPED"):
            raise ValueError("Invalid mode. Choose AUTO, MANUAL, or STOPPED.")

        if mode_upper == "STOPPED":
            self.stop_tracking(reason="Tracker stopped by user")
            return

        if self.state.system.emergency_stop_active:
            raise ValueError("Emergency Stop is latched. Reset Emergency Stop first.")

        if mode_upper == "AUTO":
            self.start_tracking()
            return

        # MANUAL mode
        self.state.system.tracking_requested = False
        self.state.system.mode = "MANUAL"
        motor_controller.stop_all()
        if self.serial_manager:
            self.serial_manager.send_command("CMD,MOTOR,STOP")
        self.state.system.status = "MANUAL"
        self.state.system.status_message = "Manual Mode – Safety-Limited D-Pad Control"
        self.state.stop = StopState(is_stopped=False, reason=None)
        self.state.motors = motor_controller.get_state()
        self.state.panel = motor_controller.get_panel_data()
        self._sync_serial_events()
        self._schedule_broadcast()

    def manual_jog(self, axis: str, direction: int, step: float = 5.0, duration_ms: int | None = None):
        """Commands a safety-checked manual jog. Auto-switches STOPPED -> MANUAL if safe."""
        if self.state.system.emergency_stop_active:
            raise ValueError("Emergency Stop is latched. Reset Emergency Stop first.")
        if self.state.system.mode == "AUTO":
            raise ValueError("Manual jog is locked in AUTO tracking mode. Stop or switch to MANUAL.")
        if self.state.system.mode == "STOPPED":
            self.state.system.mode = "MANUAL"
            self.state.system.status = "MANUAL"
            self.state.system.status_message = "Manual Mode – Safety-Limited D-Pad Control"
            self.state.stop = StopState(is_stopped=False, reason=None)

        motor_state, panel_data, serial_cmd, err = motor_controller.manual_jog(
            axis=axis,
            direction=direction,
            step=step,
            esp32_connected=self.state.system.esp32_connected,
            emergency_stop_active=self.state.system.emergency_stop_active,
            duration_ms=duration_ms,
        )
        self.state.motors = motor_state
        self.state.panel = panel_data
        if serial_cmd and self.serial_manager and settings.MOTOR_ENABLED:
            self.serial_manager.send_command(serial_cmd)
        self._sync_serial_events()
        self._schedule_broadcast()
        if err:
            raise ValueError(err)

    def stop_all(self, reason: str = "Emergency Stop Command"):
        """Engages configurable Emergency Stop latch and halts all motors immediately."""
        self.state.system.emergency_stop_active = True
        self.state.system.tracking_requested = False
        self.state.system.mode = "STOPPED"
        self.state.system.status = "EMERGENCY_STOP"
        self.state.system.status_message = f"Emergency Stop: {reason}"
        self.state.stop = StopState(is_stopped=True, reason=reason)
        motor_controller.stop_all()
        if self.serial_manager:
            self.serial_manager.send_command("CMD,MOTOR,STOP")
        self.state.motors = motor_controller.get_state()
        self.state.panel = motor_controller.get_panel_data()
        self._sync_serial_events()
        self._schedule_broadcast()

    def reset_emergency_stop(self):
        """Clears the Emergency Stop latch while keeping motors safely stopped."""
        self.state.system.emergency_stop_active = False
        self.state.system.tracking_requested = False
        self.state.system.mode = "STOPPED"
        self.state.system.status = "STOPPED" if self.state.system.esp32_connected else "ESP32_DISCONNECTED"
        self.state.system.status_message = "Emergency Stop cleared. Motors remain stopped until Track Sun."
        self.state.stop = StopState(is_stopped=True, reason="Emergency Stop cleared; standing by")
        motor_controller.stop_all()
        self.state.motors = motor_controller.get_state()
        self.state.panel = motor_controller.get_panel_data()
        self._sync_serial_events()
        self._schedule_broadcast()

    def update_config(self, req: ConfigUpdateRequest) -> ConfigData:
        """Updates runtime calibration and safety parameters and syncs with ESP32."""
        if req.motor_enabled is not None:
            settings.MOTOR_ENABLED = bool(req.motor_enabled)
            if not settings.MOTOR_ENABLED:
                motor_controller.stop_all()
                if self.serial_manager:
                    self.serial_manager.send_command("CMD,MOTOR,STOP")
        if req.min_sun_elevation_deg is not None:
            settings.MIN_SUN_ELEVATION_DEG = max(0.0, min(85.0, float(req.min_sun_elevation_deg)))
        if req.az_deadzone is not None:
            settings.AZ_DEADZONE = max(5, min(500, int(req.az_deadzone)))
        if req.el_deadzone is not None:
            settings.EL_DEADZONE = max(5, min(500, int(req.el_deadzone)))
        if req.az_neutral is not None:
            settings.AZ_NEUTRAL = max(1300, min(1700, int(req.az_neutral)))
            settings.AZ_STOP = settings.AZ_NEUTRAL
        if req.az_speed is not None:
            settings.AZ_SPEED = max(10, min(500, int(req.az_speed)))
        if req.az_pulse_ms is not None:
            settings.AZ_PULSE_MS = max(50, min(1500, int(req.az_pulse_ms)))
        if req.azimuth_reverse is not None:
            settings.AZIMUTH_REVERSE = bool(req.azimuth_reverse)
        if req.elevation_reverse is not None:
            settings.ELEVATION_REVERSE = bool(req.elevation_reverse)
        if req.elevation_min is not None:
            settings.ELEVATION_MIN = max(0.0, min(85.0, float(req.elevation_min)))
        if req.elevation_max is not None:
            settings.ELEVATION_MAX = max(95.0, min(180.0, float(req.elevation_max)))
        if req.elevation_step_deg is not None:
            settings.ELEVATION_STEP_DEG = max(1.0, min(10.0, float(req.elevation_step_deg)))
        if req.ldr_top_offset is not None:
            settings.LDR_TOP_OFFSET = max(-1000, min(1000, int(req.ldr_top_offset)))
        if req.ldr_bottom_offset is not None:
            settings.LDR_BOTTOM_OFFSET = max(-1000, min(1000, int(req.ldr_bottom_offset)))
        if req.ldr_left_offset is not None:
            settings.LDR_LEFT_OFFSET = max(-1000, min(1000, int(req.ldr_left_offset)))
        if req.ldr_right_offset is not None:
            settings.LDR_RIGHT_OFFSET = max(-1000, min(1000, int(req.ldr_right_offset)))

        self.state.system.motor_enabled = settings.MOTOR_ENABLED
        self.state.config = self._build_config_data()
        self.state.motors = motor_controller.get_state()

        if self.serial_manager and self.serial_manager.is_connected:
            self.serial_manager.sync_firmware_config()

        self._sync_serial_events()
        self._schedule_broadcast()
        return self.state.config

    def reset_rotation_metrics(self):
        """Resets motor rotation counters to 0° from current position."""
        motor_controller.reset_rotation_metrics()
        self.state.motors = motor_controller.get_state()
        self.state.panel = motor_controller.get_panel_data()
        self._schedule_broadcast()

    def _schedule_broadcast(self):
        """Throttles and broadcasts state to all connected WebSockets (~2Hz)."""
        now = datetime.now().timestamp()
        if now - self.last_broadcast_time > 0.35:
            self.last_broadcast_time = now
            if self.loop and not self.loop.is_closed():
                asyncio.run_coroutine_threadsafe(
                    ws_manager.broadcast(self.state.model_dump()),
                    self.loop,
                )


tracker_coordinator = SolarTrackerCoordinator()
