"""
Pydantic Schemas for Live Solar Tracker System State and API Payloads
"""
from typing import Optional
from pydantic import BaseModel, Field


class SystemState(BaseModel):
    status: str = "STOPPED"
    status_message: str = "Tracker standby. Press Track Sun to begin."
    mode: str = "STOPPED"  # AUTO, MANUAL, STOPPED
    tracking_requested: bool = False
    emergency_stop_active: bool = False
    esp32_connected: bool = False
    telemetry_fresh: bool = False
    model_loaded: bool = False
    motor_enabled: bool = False
    last_update: str = ""


class SunData(BaseModel):
    azimuth: Optional[float] = None
    elevation: Optional[float] = None
    tracking_eligible: bool = False
    min_tracking_elevation_deg: float = 30.0
    status: str = "CALCULATING"
    is_valid: bool = False
    error: Optional[str] = None
    latitude: float = 23.25
    longitude: float = 77.50
    timezone: str = "Asia/Kolkata"


class PanelData(BaseModel):
    azimuth: Optional[float] = 180.0
    estimated_azimuth: Optional[float] = 180.0
    azimuth_is_measured: bool = False
    azimuth_estimation_method: str = "Commanded-pulse dead-reckoning (no physical azimuth encoder)"
    azimuth_movement_state: str = "STOP"
    azimuth_rotated_deg: float = 0.0
    azimuth_total_travel_deg: float = 0.0
    elevation: float = 90.0  # Known commanded positional servo angle (10-170 deg)
    elevation_rotated_deg: float = 0.0
    elevation_total_travel_deg: float = 0.0
    horizontal_ldr_error: Optional[int] = None
    vertical_ldr_error: Optional[int] = None
    horizontal_normalized: Optional[float] = None
    vertical_normalized: Optional[float] = None
    optical_azimuth: Optional[float] = None
    optical_elevation: Optional[float] = None
    azimuth_error: float = 0.0
    elevation_error: float = 0.0
    is_aligned: bool = False


class TargetData(BaseModel):
    azimuth: Optional[float] = None
    elevation: Optional[float] = None


class SolarData(BaseModel):
    azimuth: Optional[float] = None
    elevation: Optional[float] = None
    baseline_azimuth: Optional[float] = None
    baseline_elevation: Optional[float] = None
    tracking_eligible: bool = False
    min_tracking_elevation_deg: float = 30.0
    status: str = "CALCULATING"
    is_valid: bool = False
    error: Optional[str] = None


class LDRData(BaseModel):
    top: Optional[int] = None
    bottom: Optional[int] = None
    left: Optional[int] = None
    right: Optional[int] = None
    horizontal_error: Optional[int] = None
    vertical_error: Optional[int] = None
    horizontal_normalized: Optional[float] = None
    vertical_normalized: Optional[float] = None
    is_valid: bool = False
    error: Optional[str] = None


class SensorStatusData(BaseModel):
    ldr: str = "DISCONNECTED"             # OK, INVALID, DISCONNECTED
    bh1750: str = "DISCONNECTED"          # OK, UNAVAILABLE, DISCONNECTED
    power_estimate: str = "DISCONNECTED"  # OK (LUX_ESTIMATE), UNAVAILABLE, DISCONNECTED
    ina260: str = "NOT_EQUIPPED"          # NOT_EQUIPPED (firmware uses Lux-based estimate)
    dht22: str = "DISCONNECTED"           # OK, UNAVAILABLE, DISCONNECTED


class EnvironmentData(BaseModel):
    lux: Optional[float] = None
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    light_status: str = "DISCONNECTED"


class ElectricalData(BaseModel):
    voltage: Optional[float] = None
    current: Optional[float] = None
    power: Optional[float] = None
    power_source: str = "UNAVAILABLE"  # LUX_ESTIMATE or UNAVAILABLE
    energy_today: float = 0.0


class MLData(BaseModel):
    azimuth_correction: Optional[float] = None
    elevation_correction: Optional[float] = None
    target_azimuth: Optional[float] = None
    target_elevation: Optional[float] = None
    is_valid: bool = False
    status: str = "WAITING FOR TELEMETRY"
    decision: str = "WAITING FOR TELEMETRY"


class MotorState(BaseModel):
    azimuth: str = "STOP"          # LEFT, RIGHT, STOP, WOULD MOVE LEFT, WOULD MOVE RIGHT
    elevation: str = "HOLD"        # UP, DOWN, HOLD, WOULD MOVE UP, WOULD MOVE DOWN
    azimuth_command: int = 1500    # PWM us
    elevation_angle: float = 90.0  # Degrees: 10 - 170
    motor_enabled: bool = False
    watchdog_active: bool = False
    azimuth_rotated_deg: float = 0.0
    azimuth_total_travel_deg: float = 0.0
    azimuth_pulse_count: int = 0
    last_azimuth_step_deg: float = 0.0
    elevation_rotated_deg: float = 0.0
    elevation_total_travel_deg: float = 0.0
    elevation_step_count: int = 0
    last_elevation_step_deg: float = 0.0
    rotation_summary: str = "Az: 0.0° (Est.) | El: 0.0° (from 90.0°)"


class StopState(BaseModel):
    is_stopped: bool = True
    reason: Optional[str] = "Initial system startup"


class ConfigData(BaseModel):
    motor_enabled: bool = False
    min_sun_elevation_deg: float = 30.0
    az_deadzone: int = 50
    el_deadzone: int = 50
    az_neutral: int = 1500
    az_speed: int = 40
    az_pulse_ms: int = 250
    azimuth_reverse: bool = False
    elevation_reverse: bool = False
    elevation_min: float = 10.0
    elevation_max: float = 170.0
    elevation_step_deg: float = 1.0
    ldr_top_offset: int = 0
    ldr_bottom_offset: int = 0
    ldr_left_offset: int = 0
    ldr_right_offset: int = 0
    serial_port: str = "/dev/cu.usbserial-0001"


class SerialEvent(BaseModel):
    id: str
    timestamp: str
    direction: str  # RX, TX, ACK, WARN, ERR, SYS
    text: str


class TrackerState(BaseModel):
    timestamp: str = ""
    system: SystemState = Field(default_factory=SystemState)
    sun: SunData = Field(default_factory=SunData)
    panel: PanelData = Field(default_factory=PanelData)
    target: TargetData = Field(default_factory=TargetData)
    solar: SolarData = Field(default_factory=SolarData)
    ldr: LDRData = Field(default_factory=LDRData)
    sensors: SensorStatusData = Field(default_factory=SensorStatusData)
    environment: EnvironmentData = Field(default_factory=EnvironmentData)
    electrical: ElectricalData = Field(default_factory=ElectricalData)
    ml: MLData = Field(default_factory=MLData)
    motors: MotorState = Field(default_factory=MotorState)
    stop: StopState = Field(default_factory=StopState)
    config: ConfigData = Field(default_factory=ConfigData)
    serial_events: list[SerialEvent] = Field(default_factory=list)


class ModeRequest(BaseModel):
    mode: str  # AUTO, MANUAL, STOPPED


class JogRequest(BaseModel):
    axis: str  # azimuth, elevation
    direction: int = 1
    step: float = 1.0


class ConfigUpdateRequest(BaseModel):
    motor_enabled: Optional[bool] = None
    min_sun_elevation_deg: Optional[float] = None
    az_deadzone: Optional[int] = None
    el_deadzone: Optional[int] = None
    az_neutral: Optional[int] = None
    az_speed: Optional[int] = None
    az_pulse_ms: Optional[int] = None
    azimuth_reverse: Optional[bool] = None
    elevation_reverse: Optional[bool] = None
    elevation_min: Optional[float] = None
    elevation_max: Optional[float] = None
    elevation_step_deg: Optional[float] = None
    ldr_top_offset: Optional[int] = None
    ldr_bottom_offset: Optional[int] = None
    ldr_left_offset: Optional[int] = None
    ldr_right_offset: Optional[int] = None


class SerialPortRequest(BaseModel):
    port: str
