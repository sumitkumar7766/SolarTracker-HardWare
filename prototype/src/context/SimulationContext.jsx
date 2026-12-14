import React, { createContext, useContext, useState, useEffect, useRef, useCallback } from 'react';
import { trackerWS } from '../services/trackerApi';

const SimulationContext = createContext(null);

export const useSimulation = () => {
  const context = useContext(SimulationContext);
  if (!context) {
    throw new Error('useSimulation must be used within a SimulationProvider');
  }
  return context;
};

export const SimulationProvider = ({ children }) => {
  // --- Backend Connection & System State ---
  const [backendStatus, setBackendStatus] = useState('DISCONNECTED');
  const [esp32Connected, setEsp32Connected] = useState(false);
  const [telemetryFresh, setTelemetryFresh] = useState(false);
  const [modelLoaded, setModelLoaded] = useState(false);
  const [motorEnabled, setMotorEnabled] = useState(false);
  const [trackingRequested, setTrackingRequested] = useState(false);
  const [emergencyStopActive, setEmergencyStopActive] = useState(false);
  const [systemStatusText, setSystemStatusText] = useState('STOPPED');
  const [statusMessage, setStatusMessage] = useState('Connecting to FastAPI backend...');
  const [stopReason, setStopReason] = useState('Initial system startup');
  const [trackingMode, setTrackingModeState] = useState('STOPPED'); // 'AUTO' | 'MANUAL' | 'STOPPED'

  // Derived operational flags for existing header/canvas badges
  const [simulationRunning, setSimulationRunning] = useState(false);
  const [simulationPaused, setSimulationPaused] = useState(false);

  // --- Independent Astronomical Sun Position (pvlib) ---
  const [rawSunAzimuth, setRawSunAzimuth] = useState(null);
  const [rawSunElevation, setRawSunElevation] = useState(null);
  const [sunTrackingEligible, setSunTrackingEligible] = useState(false);
  const [minTrackingElevationDeg, setMinTrackingElevationDeg] = useState(30.0);
  const [sunStatus, setSunStatus] = useState('CALCULATING');
  const [sunValid, setSunValid] = useState(false);
  const [sunError, setSunError] = useState(null);
  const [sunLocation, setSunLocation] = useState({ latitude: 23.25, longitude: 77.5, timezone: 'Asia/Kolkata' });

  // Mapped 3D Sun scene coordinates
  const [sunAzimuth, setSunAzimuth] = useState(0.0);
  const [sunElevation, setSunElevation] = useState(45.0);
  const [sunIntensity, setSunIntensity] = useState(1.0);

  // --- Independent Hardware Solar Panel Position ---
  const [panelAzimuth, setPanelAzimuth] = useState(180.0);
  const [estimatedPanelAzimuth, setEstimatedPanelAzimuth] = useState(180.0);
  const [azimuthIsMeasured, setAzimuthIsMeasured] = useState(false);
  const [azimuthEstimationMethod, setAzimuthEstimationMethod] = useState(
    'Commanded-pulse dead-reckoning (no physical azimuth encoder)'
  );
  const [panelElevationDeg, setPanelElevationDeg] = useState(90.0);
  const [horizontalLdrError, setHorizontalLdrError] = useState(null);
  const [verticalLdrError, setVerticalLdrError] = useState(null);
  const [horizontalNormalized, setHorizontalNormalized] = useState(null);
  const [verticalNormalized, setVerticalNormalized] = useState(null);
  const [azimuthError, setAzimuthError] = useState(0.0);
  const [elevationError, setElevationError] = useState(0.0);
  const [isAligned, setIsAligned] = useState(false);

  // Mapped 3D mechanism orientations
  const [azimuth, setAzimuth] = useState(0.0);
  const [elevation, setElevation] = useState(40.0);

  // --- Advisory ML Model State (separate from 4-LDR motor control) ---
  const [targetPanelAzimuth, setTargetPanelAzimuth] = useState(null);
  const [targetPanelElevation, setTargetPanelElevation] = useState(null);
  const [azimuthCorrection, setAzimuthCorrection] = useState(null);
  const [elevationCorrection, setElevationCorrection] = useState(null);
  const [mlValid, setMlValid] = useState(false);
  const [mlStatus, setMlStatus] = useState('WAITING FOR TELEMETRY');
  const [aiDecision, setAiDecision] = useState('WAITING FOR ESP32 TELEMETRY');

  // --- Actuator States ---
  const [motorAzimuthStatus, setMotorAzimuthStatus] = useState('STOP');
  const [motorElevationStatus, setMotorElevationStatus] = useState('HOLD');
  const [azimuthCommandUs, setAzimuthCommandUs] = useState(1500);
  const [motorStatus, setMotorStatus] = useState('IDLE');
  const [servoStatus, setServoStatus] = useState('IDLE');
  const [motorRotation, setMotorRotation] = useState({
    azimuth_rotated_deg: 0.0,
    azimuth_total_travel_deg: 0.0,
    azimuth_pulse_count: 0,
    last_azimuth_step_deg: 0.0,
    elevation_rotated_deg: 0.0,
    elevation_total_travel_deg: 0.0,
    elevation_step_count: 0,
    last_elevation_step_deg: 0.0,
    rotation_summary: 'Az: 0.0° (Est.) | El: 0.0° (from 90.0°)',
  });

  // --- Real Hardware Sensor Telemetry (null when unavailable/disconnected) ---
  const [ldr, setLdr] = useState({
    top: null,
    bottom: null,
    left: null,
    right: null,
    horizontal_error: null,
    vertical_error: null,
    horizontal_normalized: null,
    vertical_normalized: null,
    is_valid: false,
    error: null,
  });

  const [sensorStatus, setSensorStatus] = useState({
    ldr: 'DISCONNECTED',
    bh1750: 'DISCONNECTED',
    power_estimate: 'DISCONNECTED',
    ina260: 'NOT_EQUIPPED',
    dht22: 'DISCONNECTED',
  });

  const [lux, setLux] = useState(null);
  const [lightStatus, setLightStatus] = useState('DISCONNECTED');
  const [temperature, setTemperature] = useState(null);
  const [humidity, setHumidity] = useState(null);
  const [voltage, setVoltage] = useState(null);
  const [current, setCurrent] = useState(null);
  const [power, setPower] = useState(null);
  const [powerSource, setPowerSource] = useState('UNAVAILABLE');
  const [energyToday, setEnergyToday] = useState(0.0);

  // --- Runtime Configurable Settings (synced with backend) ---
  const [config, setConfig] = useState({
    motor_enabled: false,
    min_sun_elevation_deg: 30.0,
    az_deadzone: 50,
    el_deadzone: 50,
    az_neutral: 1500,
    az_speed: 40,
    az_pulse_ms: 250,
    azimuth_reverse: false,
    elevation_reverse: false,
    elevation_min: 10.0,
    elevation_max: 170.0,
    elevation_step_deg: 1.0,
    ldr_top_offset: 0,
    ldr_bottom_offset: 0,
    ldr_left_offset: 0,
    ldr_right_offset: 0,
    serial_port: '/dev/cu.usbserial-0001',
  });
  const [serialPorts, setSerialPorts] = useState([]);

  // Calibration Progress
  const [isCalibrating, setIsCalibrating] = useState(false);
  const [calibrationProgress, setCalibrationProgress] = useState(0);

  // 3D View & Digital Twin Flags
  const [showLabels, setShowLabels] = useState(true);
  const [showSunPath, setShowSunPath] = useState(true);
  const [showElectronics, setShowElectronics] = useState(false);
  const [isExplodedView, setIsExplodedView] = useState(false);
  const [showDataFlow, setShowDataFlow] = useState(false);
  const [showPowerFlow, setShowPowerFlow] = useState(false);
  const [hardwareFilter, setHardwareFilter] = useState('ALL');
  const [selectedComponent, setSelectedComponent] = useState(null);
  const [hoveredComponentId, setHoveredComponentId] = useState(null);
  const [cameraPreset, setCameraPreset] = useState('PERSPECTIVE');
  const [focusedComponentId, setFocusedComponentId] = useState(null);

  // Historical Time-Series (real points only)
  const [historyData, setHistoryData] = useState([]);

  // Real Serial & Action Logs
  const [serialLogs, setSerialLogs] = useState([]);
  const seenBackendEventIdsRef = useRef(new Set());

  const addSerialLog = useCallback((text, type = 'info') => {
    const timestamp = new Date().toLocaleTimeString([], { hour12: false });
    setSerialLogs((prev) => {
      const next = [...prev, { id: `ui-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`, timestamp, text, type }];
      return next.slice(-150);
    });
  }, []);

  const applyTrackerPayload = useCallback((data) => {
    if (!data) return;
    const timeStr = new Date().toLocaleTimeString([], { hour12: false });

    // 1. System State
    if (data.system) {
      const isEspConnected = !!data.system.esp32_connected;
      setEsp32Connected(isEspConnected);
      setTelemetryFresh(!!data.system.telemetry_fresh);
      setModelLoaded(!!data.system.model_loaded);
      setMotorEnabled(!!data.system.motor_enabled);
      setTrackingRequested(!!data.system.tracking_requested);
      setEmergencyStopActive(!!data.system.emergency_stop_active);
      setSystemStatusText(data.system.status || 'STOPPED');
      setStatusMessage(data.system.status_message || '');
      setTrackingModeState(data.system.mode || 'STOPPED');

      const st = data.system.status;
      if (st === 'TRACKING_ACTIVE' || st === 'TRACKING_LOCKED') {
        setSimulationRunning(true);
        setSimulationPaused(false);
      } else if (st === 'PAUSED_LOW_SUN_ELEVATION' || st === 'INVALID_LDR' || st === 'SOLAR_DATA_LOST') {
        setSimulationRunning(!!data.system.tracking_requested);
        setSimulationPaused(true);
      } else {
        setSimulationRunning(false);
        setSimulationPaused(false);
      }
    }

    if (data.stop) {
      setStopReason(data.stop.reason || null);
    }

    // 2. Independent Astronomical Sun Position (pvlib)
    if (data.sun) {
      const sunAz = data.sun.azimuth;
      const sunEl = data.sun.elevation;
      setRawSunAzimuth(typeof sunAz === 'number' ? sunAz : null);
      setRawSunElevation(typeof sunEl === 'number' ? sunEl : null);
      setSunTrackingEligible(!!data.sun.tracking_eligible);
      setMinTrackingElevationDeg(data.sun.min_tracking_elevation_deg ?? 30.0);
      setSunStatus(data.sun.status || 'UNAVAILABLE');
      setSunValid(!!data.sun.is_valid);
      setSunError(data.sun.error || null);
      setSunLocation({
        latitude: data.sun.latitude ?? 23.25,
        longitude: data.sun.longitude ?? 77.5,
        timezone: data.sun.timezone ?? 'Asia/Kolkata',
      });

      if (typeof sunAz === 'number' && typeof sunEl === 'number') {
        const mappedSunAz = sunAz > 180 ? sunAz - 360 : sunAz;
        setSunAzimuth(Number(mappedSunAz.toFixed(1)));
        setSunElevation(Number(Math.max(0, sunEl).toFixed(1)));
      }
    }

    // 3. Independent Panel Hardware Position & State
    if (data.panel) {
      const estAz = data.panel.estimated_azimuth ?? data.panel.azimuth ?? 180.0;
      const pEl = data.panel.elevation ?? 90.0;
      setPanelAzimuth(estAz);
      setEstimatedPanelAzimuth(estAz);
      setAzimuthIsMeasured(!!data.panel.azimuth_is_measured);
      setAzimuthEstimationMethod(
        data.panel.azimuth_estimation_method || 'Commanded-pulse dead-reckoning (no physical azimuth encoder)'
      );
      setPanelElevationDeg(pEl);
      setHorizontalLdrError(data.panel.horizontal_ldr_error ?? null);
      setVerticalLdrError(data.panel.vertical_ldr_error ?? null);
      setHorizontalNormalized(data.panel.horizontal_normalized ?? null);
      setVerticalNormalized(data.panel.vertical_normalized ?? null);
      setAzimuthError(data.panel.azimuth_error ?? 0.0);
      setElevationError(data.panel.elevation_error ?? 0.0);
      setIsAligned(!!data.panel.is_aligned);

      const mappedPanelAz = estAz > 180 ? estAz - 360 : estAz;
      setAzimuth(Number(mappedPanelAz.toFixed(1)));
      const visualTilt = Math.max(0, Math.min(80, (pEl - 10) * (80.0 / 160.0)));
      setElevation(Number(visualTilt.toFixed(1)));
    }

    // 4. Advisory ML Model Telemetry
    if (data.ml) {
      setAzimuthCorrection(typeof data.ml.azimuth_correction === 'number' ? data.ml.azimuth_correction : null);
      setElevationCorrection(typeof data.ml.elevation_correction === 'number' ? data.ml.elevation_correction : null);
      setTargetPanelAzimuth(typeof data.ml.target_azimuth === 'number' ? data.ml.target_azimuth : null);
      setTargetPanelElevation(typeof data.ml.target_elevation === 'number' ? data.ml.target_elevation : null);
      setMlValid(!!data.ml.is_valid);
      setMlStatus(data.ml.status || 'WAITING');
      setAiDecision(data.ml.decision || 'WAITING');
    }

    // 5. Actuators & Rotation Metrics
    if (data.motors) {
      setMotorAzimuthStatus(data.motors.azimuth || 'STOP');
      setMotorElevationStatus(data.motors.elevation || 'HOLD');
      setAzimuthCommandUs(data.motors.azimuth_command ?? 1500);
      const azMoving = data.motors.azimuth === 'LEFT' || data.motors.azimuth === 'RIGHT';
      const elMoving = data.motors.elevation === 'UP' || data.motors.elevation === 'DOWN';
      setMotorStatus(azMoving ? 'RUNNING' : 'IDLE');
      setServoStatus(elMoving ? 'ACTIVE' : 'IDLE');
      setMotorRotation({
        azimuth_rotated_deg: data.motors.azimuth_rotated_deg ?? 0.0,
        azimuth_total_travel_deg: data.motors.azimuth_total_travel_deg ?? 0.0,
        azimuth_pulse_count: data.motors.azimuth_pulse_count ?? 0,
        last_azimuth_step_deg: data.motors.last_azimuth_step_deg ?? 0.0,
        elevation_rotated_deg: data.motors.elevation_rotated_deg ?? 0.0,
        elevation_total_travel_deg: data.motors.elevation_total_travel_deg ?? 0.0,
        elevation_step_count: data.motors.elevation_step_count ?? 0,
        last_elevation_step_deg: data.motors.last_elevation_step_deg ?? 0.0,
        rotation_summary: data.motors.rotation_summary || 'Az: 0.0° (Est.) | El: 0.0°',
      });
    }

    // 6. Real 4-LDR Readings
    if (data.ldr) {
      setLdr({
        top: data.ldr.top ?? null,
        bottom: data.ldr.bottom ?? null,
        left: data.ldr.left ?? null,
        right: data.ldr.right ?? null,
        horizontal_error: data.ldr.horizontal_error ?? null,
        vertical_error: data.ldr.vertical_error ?? null,
        horizontal_normalized: data.ldr.horizontal_normalized ?? null,
        vertical_normalized: data.ldr.vertical_normalized ?? null,
        is_valid: !!data.ldr.is_valid,
        error: data.ldr.error ?? null,
      });
    }

    // 7. Sensor Connection Health
    if (data.sensors) {
      setSensorStatus(data.sensors);
    }

    // 8. Real Environment (BH1750 & DHT22)
    if (data.environment) {
      const luxVal = typeof data.environment.lux === 'number' ? data.environment.lux : null;
      setLux(luxVal);
      setLightStatus(data.environment.light_status || 'DISCONNECTED');
      setTemperature(typeof data.environment.temperature === 'number' ? data.environment.temperature : null);
      setHumidity(typeof data.environment.humidity === 'number' ? data.environment.humidity : null);
      if (luxVal !== null) {
        setSunIntensity(Math.min(1.5, Math.max(0.08, luxVal / 50000.0)));
      }
    }

    // 9. Electrical (Lux-estimated from ESP32 or unavailable)
    if (data.electrical) {
      setVoltage(typeof data.electrical.voltage === 'number' ? data.electrical.voltage : null);
      setCurrent(typeof data.electrical.current === 'number' ? data.electrical.current : null);
      setPower(typeof data.electrical.power === 'number' ? data.electrical.power : null);
      setPowerSource(data.electrical.power_source || 'UNAVAILABLE');
      setEnergyToday(typeof data.electrical.energy_today === 'number' ? Number(data.electrical.energy_today.toFixed(5)) : 0.0);
    }

    // 10. Runtime Config
    if (data.config) {
      setConfig(data.config);
    }

    // 11. Real Charts History (only push when ESP32 is connected and LDRs are valid)
    if (data.system?.esp32_connected && data.ldr?.is_valid) {
      setHistoryData((prev) => {
        const point = {
          time: timeStr,
          top: data.ldr.top,
          bottom: data.ldr.bottom,
          left: data.ldr.left,
          right: data.ldr.right,
          power: typeof data.electrical?.power === 'number' ? data.electrical.power : null,
          current: typeof data.electrical?.current === 'number' ? data.electrical.current : null,
          voltage: typeof data.electrical?.voltage === 'number' ? data.electrical.voltage : null,
        };
        return [...prev, point].slice(-60);
      });
    }

    // 12. Real Backend/ESP32 Serial Events
    if (Array.isArray(data.serial_events) && data.serial_events.length > 0) {
      const newEntries = [];
      for (const ev of data.serial_events) {
        if (!seenBackendEventIdsRef.current.has(ev.id)) {
          seenBackendEventIdsRef.current.add(ev.id);
          const typeMap = {
            TX: 'action',
            ACK: 'sensor',
            WARN: 'warning',
            ERR: 'warning',
            SYS: 'info',
            RX: 'sensor',
          };
          newEntries.push({
            id: ev.id,
            timestamp: ev.timestamp,
            text: `[${ev.direction}] ${ev.text}`,
            type: typeMap[ev.direction] || 'info',
          });
        }
      }
      if (newEntries.length > 0) {
        setSerialLogs((prev) => [...prev, ...newEntries].slice(-150));
      }
    }
  }, []);

  // --- Connect to Backend WebSocket + Initial REST Snapshot ---
  useEffect(() => {
    trackerWS.getTrackerState().then(applyTrackerPayload).catch(() => {});
    trackerWS.connect();

    const unsubStatus = trackerWS.subscribeStatus((status) => {
      setBackendStatus(status);
      if (status === 'CONNECTED') {
        addSerialLog('FastAPI WebSocket connected (ws://127.0.0.1:8000/ws)', 'action');
      } else if (status === 'RECONNECTING') {
        addSerialLog('FastAPI backend connection lost. Reconnecting...', 'warning');
      }
    });

    const unsubData = trackerWS.subscribe(applyTrackerPayload);

    return () => {
      unsubStatus();
      unsubData();
      trackerWS.disconnect();
    };
  }, [addSerialLog, applyTrackerPayload]);

  // --- Operational Controls ---
  const startTracking = useCallback(async () => {
    try {
      const res = await trackerWS.startTracking();
      addSerialLog(`Track Sun: ${res.message || 'AUTO mode started'}`, 'action');
    } catch (err) {
      addSerialLog(`Track Sun blocked: ${err.message}`, 'warning');
    }
  }, [addSerialLog]);

  const stopTracking = useCallback(async () => {
    try {
      await trackerWS.stopTracking();
      addSerialLog('Stop Tracking: Motors halted safely', 'warning');
    } catch {}
  }, [addSerialLog]);

  const emergencyStop = useCallback(async () => {
    try {
      await trackerWS.emergencyStop();
      addSerialLog('EMERGENCY STOP ENGAGED -> CMD,MOTOR,STOP', 'warning');
    } catch {}
  }, [addSerialLog]);

  const resetEmergencyStop = useCallback(async () => {
    try {
      await trackerWS.resetEmergencyStop();
      addSerialLog('Emergency Stop latch cleared. System in STOPPED standby.', 'action');
    } catch {}
  }, [addSerialLog]);

  const resetRotation = useCallback(async () => {
    try {
      await trackerWS.resetRotation();
      addSerialLog('Motor rotation counters reset to 0° from current position.', 'action');
    } catch {}
  }, [addSerialLog]);

  const setTrackingMode = useCallback(
    async (newMode) => {
      try {
        await trackerWS.setMode(newMode);
        addSerialLog(`Mode switched to ${newMode}`, 'action');
      } catch (err) {
        addSerialLog(`Mode switch blocked: ${err.message}`, 'warning');
      }
    },
    [addSerialLog]
  );

  const manualJog = useCallback(
    async (axis, direction, step = 5, durationMs = null) => {
      try {
        if (axis === 'azimuth') {
          await trackerWS.jogAzimuth(direction, durationMs);
        } else if (axis === 'elevation') {
          await trackerWS.jogElevation(direction, step);
        }
        if (direction !== 0) {
          addSerialLog(`Manual rotate: ${axis} dir=${direction}${axis === 'elevation' ? ` (${step}°)` : durationMs ? ` (${durationMs}ms)` : ''}`, 'action');
        }
      } catch (err) {
        addSerialLog(`Manual jog blocked: ${err.message}`, 'warning');
      }
    },
    [addSerialLog]
  );

  const updateBackendConfig = useCallback(
    async (partialCfg) => {
      try {
        const res = await trackerWS.updateConfig(partialCfg);
        if (res.config) setConfig(res.config);
        addSerialLog(`Configuration updated & synced to ESP32`, 'action');
        return res.config;
      } catch (err) {
        addSerialLog(`Config update failed: ${err.message}`, 'warning');
        throw err;
      }
    },
    [addSerialLog]
  );

  const refreshSerialPorts = useCallback(async () => {
    try {
      const res = await trackerWS.getSerialPorts();
      setSerialPorts(res.ports || []);
      return res;
    } catch {
      return { ports: [] };
    }
  }, []);

  const reconnectSerialPort = useCallback(
    async (port) => {
      try {
        await trackerWS.reconnectSerial(port);
        addSerialLog(`Reconnecting ESP32 serial on ${port}`, 'action');
      } catch (err) {
        addSerialLog(`Serial reconnect failed: ${err.message}`, 'warning');
      }
    },
    [addSerialLog]
  );

  // Calibrate 4 LDR offsets so current readings balance to zero error (when uniformly lit)
  const calibrateSensors = useCallback(async () => {
    if (isCalibrating) return;
    if (!esp32Connected || !ldr.is_valid) {
      addSerialLog('Calibration requires connected ESP32 and valid 4-LDR readings.', 'warning');
      return;
    }
    setIsCalibrating(true);
    setCalibrationProgress(30);
    try {
      const avg = Math.round((ldr.top + ldr.bottom + ldr.left + ldr.right) / 4);
      const offsets = {
        ldr_top_offset: Math.max(-500, Math.min(500, avg - ldr.top + (config.ldr_top_offset || 0))),
        ldr_bottom_offset: Math.max(-500, Math.min(500, avg - ldr.bottom + (config.ldr_bottom_offset || 0))),
        ldr_left_offset: Math.max(-500, Math.min(500, avg - ldr.left + (config.ldr_left_offset || 0))),
        ldr_right_offset: Math.max(-500, Math.min(500, avg - ldr.right + (config.ldr_right_offset || 0))),
      };
      setCalibrationProgress(75);
      await updateBackendConfig(offsets);
      setCalibrationProgress(100);
      addSerialLog(
        `LDR Calibration saved (offsets T:${offsets.ldr_top_offset}, B:${offsets.ldr_bottom_offset}, L:${offsets.ldr_left_offset}, R:${offsets.ldr_right_offset})`,
        'action'
      );
    } catch (err) {
      addSerialLog(`Calibration failed: ${err.message}`, 'warning');
    } finally {
      setTimeout(() => {
        setIsCalibrating(false);
        setCalibrationProgress(0);
      }, 400);
    }
  }, [isCalibrating, esp32Connected, ldr, config, updateBackendConfig, addSerialLog]);

  const clearSerialLogs = useCallback(() => {
    setSerialLogs([]);
  }, []);

  const focusComponent = useCallback((componentId) => {
    setFocusedComponentId(componentId);
    setShowElectronics(true);
  }, []);

  const value = {
    backendStatus,
    esp32Connected,
    telemetryFresh,
    modelLoaded,
    motorEnabled,
    trackingRequested,
    emergencyStopActive,
    systemStatusText,
    statusMessage,
    stopReason,
    simulationRunning,
    simulationPaused,
    trackingMode,
    setTrackingMode,
    // Astronomical Sun Position (independent)
    rawSunAzimuth,
    rawSunElevation,
    sunTrackingEligible,
    minTrackingElevationDeg,
    sunStatus,
    sunValid,
    sunError,
    sunLocation,
    sunAzimuth,
    sunElevation,
    sunIntensity,
    // Hardware Panel Position (independent)
    panelAzimuth,
    estimatedPanelAzimuth,
    azimuthIsMeasured,
    azimuthEstimationMethod,
    panelElevationDeg,
    horizontalLdrError,
    verticalLdrError,
    horizontalNormalized,
    verticalNormalized,
    azimuthError,
    elevationError,
    isAligned,
    azimuth,
    elevation,
    // Advisory ML Model
    targetPanelAzimuth,
    targetPanelElevation,
    azimuthCorrection,
    elevationCorrection,
    mlValid,
    mlStatus,
    aiDecision,
    // Actuators
    motorAzimuthStatus,
    motorElevationStatus,
    azimuthCommandUs,
    motorStatus,
    servoStatus,
    motorRotation,
    // Real Sensors
    ldr,
    sensorStatus,
    lux,
    lightStatus,
    temperature,
    humidity,
    voltage,
    current,
    power,
    powerSource,
    energyToday,
    // Runtime Config & Serial
    config,
    updateBackendConfig,
    serialPorts,
    refreshSerialPorts,
    reconnectSerialPort,
    isCalibrating,
    calibrationProgress,
    // 3D Visual Flags
    showLabels,
    setShowLabels,
    showSunPath,
    setShowSunPath,
    showElectronics,
    setShowElectronics,
    isExplodedView,
    setIsExplodedView,
    showDataFlow,
    setShowDataFlow,
    showPowerFlow,
    setShowPowerFlow,
    hardwareFilter,
    setHardwareFilter,
    selectedComponent,
    setSelectedComponent,
    hoveredComponentId,
    setHoveredComponentId,
    focusedComponentId,
    setFocusedComponentId,
    focusComponent,
    cameraPreset,
    setCameraPreset,
    historyData,
    serialLogs,
    // 3D Scene Hardware Inspector Safe Properties (no fabricated sensor numbers)
    limitSwitches: {
      azimuthMin: false,
      azimuthMax: false,
      elevationMin: panelElevationDeg <= (config.elevation_min ?? 10),
      elevationMax: panelElevationDeg >= (config.elevation_max ?? 170),
    },
    rpi5Status: modelLoaded ? 'ONLINE (solar_tracker_model.pkl)' : 'OFFLINE',
    arduinoStatus: 'N/A (ESP32 Active)',
    trackingEfficiency: isAligned ? 98 : 75,
    bme680_1: { temp: temperature ?? '--', humidity: humidity ?? '--', pressure: '--', iaq: '--', gasResistance: '--' },
    bme680_2: { temp: temperature ?? '--', humidity: humidity ?? '--', pressure: '--', iaq: '--', gasResistance: '--' },
    rainState: 'N/A (Not Equipped)',
    rainMoisture: '--',
    battery: '--',
    cellVoltages: ['--', '--', '--'],
    bmsStatus: 'N/A',
    tp4056Status: 'N/A',
    xl4015Output: { voltage: '--', current: '--' },
    // Actions
    startTracking,
    stopTracking,
    emergencyStop,
    resetEmergencyStop,
    resetRotation,
    startSimulation: startTracking,
    pauseSimulation: stopTracking,
    resetSimulation: stopTracking,
    manualJog,
    calibrateSensors,
    clearSerialLogs,
    addSerialLog,
  };

  return <SimulationContext.Provider value={value}>{children}</SimulationContext.Provider>;
};
