import React, { useState, useRef, useEffect, useCallback } from 'react';
import {
  Play,
  Pause,
  RotateCcw,
  Sliders,
  Compass,
  ArrowUp,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  Sun,
  Cpu,
  CheckCircle2,
  Sparkles,
  Shield,
  ShieldAlert,
  AlertTriangle,
} from 'lucide-react';
import { useSimulation } from '../../context/SimulationContext';

export const ControlPanel = () => {
  const {
    trackingRequested,
    emergencyStopActive,
    startTracking,
    stopTracking,
    emergencyStop,
    resetEmergencyStop,
    trackingMode,
    setTrackingMode,
    manualJog,
    isCalibrating,
    calibrationProgress,
    calibrateSensors,
    rawSunAzimuth,
    rawSunElevation,
    sunTrackingEligible,
    minTrackingElevationDeg,
    sunStatus,
    sunValid,
    sunError,
    sunLocation,
    esp32Connected,
    motorEnabled,
    modelLoaded,
    ldr,
    systemStatusText,
    statusMessage,
    stopReason,
    motorAzimuthStatus,
    motorElevationStatus,
    motorRotation,
    config,
  } = useSimulation();

  const [manualStepDeg, setManualStepDeg] = useState(5);
  const canManualControl = trackingMode !== 'AUTO' && !emergencyStopActive && esp32Connected;
  const holdTimeoutRef = useRef(null);
  const holdIntervalRef = useRef(null);
  const activeHoldAxisRef = useRef(null);

  const stopContinuousHold = useCallback(() => {
    if (holdTimeoutRef.current) {
      clearTimeout(holdTimeoutRef.current);
      holdTimeoutRef.current = null;
    }
    if (holdIntervalRef.current) {
      clearInterval(holdIntervalRef.current);
      holdIntervalRef.current = null;
    }
    if (activeHoldAxisRef.current === 'azimuth') {
      manualJog('azimuth', 0);
    }
    activeHoldAxisRef.current = null;
  }, [manualJog]);

  useEffect(() => {
    return () => stopContinuousHold();
  }, [stopContinuousHold]);

  const startContinuousHold = useCallback(
    (axis, direction) => {
      if (!canManualControl) return;
      stopContinuousHold();
      activeHoldAxisRef.current = axis;

      // Immediate single-step / pulse on press
      manualJog(axis, direction, manualStepDeg);

      // After 250ms hold, continuously rotate fast until released
      holdTimeoutRef.current = setTimeout(() => {
        if (axis === 'azimuth') {
          // 0ms = continuous full-torque rotation until pointer release sends STOP
          manualJog(axis, direction, manualStepDeg, 0);
          // Keepalive every 1500ms so ESP32 3s watchdog stays armed while holding
          holdIntervalRef.current = setInterval(() => {
            manualJog(axis, direction, manualStepDeg, 0);
          }, 1500);
        } else {
          holdIntervalRef.current = setInterval(() => {
            manualJog(axis, direction, manualStepDeg, null);
          }, 120);
        }
      }, 250);
    },
    [canManualControl, manualJog, manualStepDeg, stopContinuousHold]
  );

  const isAutoTrackingRunning =
    trackingRequested &&
    trackingMode === 'AUTO' &&
    !emergencyStopActive &&
    esp32Connected &&
    sunValid &&
    sunTrackingEligible &&
    ldr.is_valid;

  const isLowSunPaused = sunValid && rawSunElevation !== null && rawSunElevation < minTrackingElevationDeg;

  const safetyChecks = [
    { label: `Sun Elevation ≥ ${minTrackingElevationDeg}°`, ok: sunValid && sunTrackingEligible },
    { label: 'ESP32 Serial (115200)', ok: esp32Connected },
    { label: '4-LDR Array Valid', ok: esp32Connected && ldr.is_valid },
    { label: 'pvlib Ephemeris Valid', ok: sunValid },
    { label: 'Emergency Stop Clear', ok: !emergencyStopActive },
  ];

  return (
    <div className="space-y-4">
      {/* 1. Main Tracking Controls Card */}
      <div className="glass-card rounded-2xl p-4 sm:p-5">
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-2">
            <Sliders className="w-4 h-4 text-indigo-600" />
            <h2 className="text-sm font-bold text-slate-800 uppercase tracking-wider">
              Tracking Controller
            </h2>
          </div>
          <span
            className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold ${
              systemStatusText === 'TRACKING_ACTIVE'
                ? 'bg-emerald-100 text-emerald-800'
                : systemStatusText === 'TRACKING_LOCKED'
                ? 'bg-indigo-100 text-indigo-800'
                : systemStatusText === 'PAUSED_LOW_SUN_ELEVATION'
                ? 'bg-amber-100 text-amber-800'
                : systemStatusText === 'EMERGENCY_STOP'
                ? 'bg-red-100 text-red-800 font-extrabold'
                : systemStatusText === 'ESP32_DISCONNECTED' || systemStatusText === 'INVALID_LDR' || systemStatusText === 'SOLAR_DATA_LOST'
                ? 'bg-rose-100 text-rose-800'
                : 'bg-slate-100 text-slate-700'
            }`}
          >
            {systemStatusText || 'STOPPED'}
          </span>
        </div>

        {/* Mandatory Clear Tracking State Banners */}
        {isLowSunPaused && (
          <div className="mb-3 px-2.5 py-2 rounded-lg bg-amber-50 border border-amber-300 text-[11px] font-bold text-amber-900 flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4 text-amber-600 flex-shrink-0" />
            <span>Tracking Paused – Sun Elevation Below 30°</span>
          </div>
        )}

        {isAutoTrackingRunning && (
          <div className="mb-3 px-2.5 py-2 rounded-lg bg-emerald-50 border border-emerald-300 text-[11px] font-bold text-emerald-900 flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
            <span>Tracking Active – LDR-Based Correction</span>
          </div>
        )}

        {emergencyStopActive && (
          <div className="mb-3 p-2.5 rounded-xl bg-red-50 border border-red-300 space-y-2">
            <div className="text-[11px] font-bold text-red-800 flex items-center gap-1.5">
              <ShieldAlert className="w-4 h-4 text-red-600 flex-shrink-0" />
              <span>Emergency Stop Latched – Motors Halted</span>
            </div>
            <button
              onClick={resetEmergencyStop}
              className="w-full py-1.5 px-3 rounded-lg bg-red-600 hover:bg-red-700 text-white text-[11px] font-bold flex items-center justify-center gap-1.5 cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Reset Emergency Stop</span>
            </button>
          </div>
        )}

        {(statusMessage || stopReason) && !isLowSunPaused && !isAutoTrackingRunning && !emergencyStopActive && (
          <div className="mb-3 px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-200 text-[10px] font-mono text-slate-700">
            {statusMessage || stopReason}
          </div>
        )}

        {/* Safety Mode Banner */}
        {!motorEnabled && (
          <div className="mb-3 px-2.5 py-1.5 rounded-lg bg-blue-50 border border-blue-200 text-[10px] font-semibold text-blue-800 flex items-center gap-1.5">
            <Shield className="w-3.5 h-3.5 text-blue-600 flex-shrink-0" />
            <span>Safety Test Mode (MOTOR_ENABLED=false) – Dry Run</span>
          </div>
        )}

        {/* Primary Action Buttons: TRACK SUN, STOP TRACKING, EMERGENCY STOP */}
        <div className="grid grid-cols-2 gap-2">
          {!trackingRequested ? (
            <button
              onClick={startTracking}
              disabled={emergencyStopActive}
              className="flex items-center justify-center gap-2 px-3 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 active:scale-[0.98] text-white font-bold text-xs shadow-md shadow-indigo-600/20 transition-all cursor-pointer disabled:cursor-not-allowed"
              title="Start Automatic 4-LDR Solar Tracking (requires Sun Elevation >= 30°)"
            >
              <Play className="w-4 h-4 fill-current" />
              <span>TRACK SUN</span>
            </button>
          ) : (
            <button
              onClick={stopTracking}
              className="flex items-center justify-center gap-2 px-3 py-2.5 rounded-xl font-bold text-xs shadow-sm transition-all active:scale-[0.98] cursor-pointer bg-slate-800 hover:bg-slate-900 text-white"
              title="Stop Automatic Tracking"
            >
              <Pause className="w-4 h-4" />
              <span>STOP TRACKING</span>
            </button>
          )}

          <button
            onClick={emergencyStop}
            className="flex items-center justify-center gap-1.5 px-3 py-2.5 rounded-xl bg-red-600 hover:bg-red-700 text-white font-bold text-xs transition-colors shadow-sm shadow-red-600/20 active:scale-[0.98] cursor-pointer"
            title="Immediately send CMD,MOTOR,STOP to ESP32"
          >
            <ShieldAlert className="w-4 h-4" />
            <span>EMERGENCY STOP</span>
          </button>
        </div>

        {/* Tracking Mode Switcher (AUTO / MANUAL) */}
        <div className="mt-4 pt-4 border-t border-slate-100">
          <label className="text-xs font-semibold text-slate-500 block mb-2">
            TRACKING MODE
          </label>
          <div className="grid grid-cols-2 gap-2 bg-slate-100 p-1 rounded-xl">
            <button
              onClick={() => setTrackingMode('AUTO')}
              disabled={emergencyStopActive}
              className={`py-2 px-3 rounded-lg text-xs font-bold transition-all cursor-pointer disabled:opacity-50 ${
                trackingMode === 'AUTO'
                  ? 'bg-white text-indigo-700 shadow-sm border border-slate-200/60'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              AUTO
            </button>
            <button
              onClick={() => setTrackingMode('MANUAL')}
              disabled={emergencyStopActive}
              className={`py-2 px-3 rounded-lg text-xs font-bold transition-all cursor-pointer disabled:opacity-50 ${
                trackingMode === 'MANUAL'
                  ? 'bg-white text-indigo-700 shadow-sm border border-slate-200/60'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              MANUAL
            </button>
          </div>
        </div>

        {/* Manual D-Pad Jog Controls (Safety-Limited) */}
        <div className="mt-4 p-3 bg-indigo-50/60 rounded-xl border border-indigo-100">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-bold text-indigo-900">MANUAL MOTOR CONTROL</span>
            <div className="flex items-center gap-1">
              {[1, 5, 10].map((deg) => (
                <button
                  key={deg}
                  onClick={() => setManualStepDeg(deg)}
                  className={`px-1.5 py-0.5 rounded text-[10px] font-mono font-bold cursor-pointer ${
                    manualStepDeg === deg
                      ? 'bg-indigo-600 text-white'
                      : 'bg-white text-indigo-700 border border-indigo-200'
                  }`}
                  title={`Elevation step ${deg}° per arrow click`}
                >
                  {deg}°
                </button>
              ))}
            </div>
          </div>

          {trackingMode === 'AUTO' && (
            <div className="mb-2 p-1.5 rounded-lg bg-indigo-100/60 text-[10px] text-indigo-800 text-center font-medium">
              Locked in AUTO mode. Stop or switch to MANUAL to rotate manually.
            </div>
          )}

          {!esp32Connected && (
            <div className="mb-2 p-1.5 rounded-lg bg-rose-100/80 text-[10px] text-rose-800 text-center font-medium">
              Connect ESP32 USB Serial to rotate physical motors.
            </div>
          )}

          <div
            className={`flex flex-col items-center justify-center gap-1.5 py-1 select-none ${
              !canManualControl ? 'opacity-40 pointer-events-none' : ''
            }`}
          >
            <button
              onPointerDown={(e) => { e.preventDefault(); startContinuousHold('elevation', 1); }}
              onPointerUp={stopContinuousHold}
              onPointerLeave={stopContinuousHold}
              onPointerCancel={stopContinuousHold}
              disabled={!canManualControl}
              className="w-10 h-10 rounded-xl bg-white hover:bg-slate-50 active:bg-indigo-100 border border-indigo-200 flex items-center justify-center text-indigo-700 shadow-sm transition-all active:scale-95 cursor-pointer disabled:cursor-not-allowed touch-none"
              title={`Tap (+${manualStepDeg}°) or Hold for fast continuous UP`}
            >
              <ArrowUp className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-2">
              <button
                onPointerDown={(e) => { e.preventDefault(); startContinuousHold('azimuth', -1); }}
                onPointerUp={stopContinuousHold}
                onPointerLeave={stopContinuousHold}
                onPointerCancel={stopContinuousHold}
                disabled={!canManualControl}
                className="w-10 h-10 rounded-xl bg-white hover:bg-slate-50 active:bg-indigo-100 border border-indigo-200 flex items-center justify-center text-indigo-700 shadow-sm transition-all active:scale-95 cursor-pointer disabled:cursor-not-allowed touch-none"
                title="Tap or Hold for fast continuous LEFT"
              >
                <ArrowLeft className="w-5 h-5" />
              </button>

              <button
                onClick={() => { stopContinuousHold(); manualJog('azimuth', 0); }}
                disabled={!canManualControl}
                className="w-10 h-10 rounded-xl bg-indigo-100/70 hover:bg-indigo-200 flex items-center justify-center text-[10px] font-bold text-indigo-700 cursor-pointer"
                title="Stop Azimuth Motor"
              >
                STOP
              </button>

              <button
                onPointerDown={(e) => { e.preventDefault(); startContinuousHold('azimuth', 1); }}
                onPointerUp={stopContinuousHold}
                onPointerLeave={stopContinuousHold}
                onPointerCancel={stopContinuousHold}
                disabled={!canManualControl}
                className="w-10 h-10 rounded-xl bg-white hover:bg-slate-50 active:bg-indigo-100 border border-indigo-200 flex items-center justify-center text-indigo-700 shadow-sm transition-all active:scale-95 cursor-pointer disabled:cursor-not-allowed touch-none"
                title="Tap or Hold for fast continuous RIGHT"
              >
                <ArrowRight className="w-5 h-5" />
              </button>
            </div>

            <button
              onPointerDown={(e) => { e.preventDefault(); startContinuousHold('elevation', -1); }}
              onPointerUp={stopContinuousHold}
              onPointerLeave={stopContinuousHold}
              onPointerCancel={stopContinuousHold}
              disabled={!canManualControl}
              className="w-10 h-10 rounded-xl bg-white hover:bg-slate-50 active:bg-indigo-100 border border-indigo-200 flex items-center justify-center text-indigo-700 shadow-sm transition-all active:scale-95 cursor-pointer disabled:cursor-not-allowed touch-none"
              title={`Tap (-${manualStepDeg}°) or Hold for fast continuous DOWN`}
            >
              <ArrowDown className="w-5 h-5" />
            </button>
          </div>
          <div className="mt-1.5 text-center text-[9px] text-slate-500">
            Tap for 1 step · Hold arrow for fast continuous rotation
          </div>
          <div className="mt-2 text-center text-[10px] font-mono text-indigo-800 font-semibold">
            {motorRotation.rotation_summary}
          </div>
        </div>

        {/* Safety Gates Checklist */}
        <div className="mt-4 pt-4 border-t border-slate-100">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-slate-600">
              Tracking Safety Gates:
            </span>
            <span className="text-[10px] font-mono font-bold text-slate-500">
              Deadzone: ±{config.az_deadzone} / ±{config.el_deadzone} ADC
            </span>
          </div>
          <div className="space-y-1.5">
            {safetyChecks.map((item) => (
              <div key={item.label} className="flex items-center justify-between text-[11px]">
                <span className="text-slate-600">{item.label}</span>
                <span
                  className={`font-mono font-bold px-2 py-0.5 rounded-full text-[10px] ${
                    item.ok ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-700'
                  }`}
                >
                  {item.ok ? 'PASS' : 'BLOCKED'}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Calibrate LDR Baseline Button */}
        <div className="mt-4">
          <button
            onClick={calibrateSensors}
            disabled={isCalibrating || !esp32Connected || !ldr.is_valid}
            className={`w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl font-bold text-xs transition-all border cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed ${
              isCalibrating
                ? 'bg-amber-50 text-amber-700 border-amber-300'
                : 'bg-white hover:bg-slate-50 text-slate-700 border-slate-200 shadow-sm'
            }`}
          >
            <Sparkles className="w-3.5 h-3.5 text-amber-500" />
            <span>
              {isCalibrating
                ? `Calibrating LDR Offsets (${calibrationProgress}%)...`
                : 'Zero-Balance 4-LDR Offsets'}
            </span>
          </button>
        </div>
      </div>

      {/* 2. Independent Astronomical Sun Position Card (pvlib) */}
      <div className="glass-card rounded-2xl p-4 sm:p-5">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <Sun className="w-4 h-4 text-amber-500" />
            <h2 className="text-sm font-bold text-slate-800 uppercase tracking-wider">
              Sun Position (Independent)
            </h2>
          </div>
          <span className="text-[10px] font-mono bg-amber-50 text-amber-800 px-2 py-0.5 rounded-full border border-amber-200 font-bold">
            pvlib
          </span>
        </div>

        <div className="space-y-2 text-xs">
          <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/70 flex items-center justify-between">
            <span className="text-slate-600 font-medium">Sun Azimuth:</span>
            <span className="font-mono font-bold text-slate-900 text-sm">
              {sunValid && rawSunAzimuth !== null ? `${rawSunAzimuth.toFixed(2)}°` : '--'}
            </span>
          </div>

          <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/70 flex items-center justify-between">
            <span className="text-slate-600 font-medium">Sun Elevation:</span>
            <span className="font-mono font-bold text-slate-900 text-sm">
              {sunValid && rawSunElevation !== null ? `${rawSunElevation.toFixed(2)}°` : '--'}
            </span>
          </div>

          <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/70 flex items-center justify-between">
            <span className="text-slate-600 font-medium">Tracking Eligibility:</span>
            <span
              className={`font-mono font-bold text-[11px] px-2 py-0.5 rounded-full ${
                sunTrackingEligible
                  ? 'bg-emerald-100 text-emerald-800'
                  : 'bg-amber-100 text-amber-800'
              }`}
            >
              {sunTrackingEligible ? `ELIGIBLE (≥${minTrackingElevationDeg}°)` : `PAUSED (<${minTrackingElevationDeg}°)`}
            </span>
          </div>

          <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/70 flex items-center justify-between">
            <span className="text-slate-600 font-medium">Sun Position Status:</span>
            <span className="font-mono font-bold text-slate-800 text-[11px]">
              {sunError ? 'ERROR' : sunStatus}
            </span>
          </div>

          <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-[10px] text-slate-500">
            <span>
              {sunLocation.latitude}°N, {sunLocation.longitude}°E
            </span>
            <span className="font-semibold text-slate-700">{sunLocation.timezone}</span>
          </div>
        </div>
      </div>

      {/* 3. Hardware Controller & Bus Topology */}
      <div className="glass-card rounded-2xl p-4 sm:p-5">
        <h2 className="text-xs font-bold text-slate-500 uppercase tracking-wider mb-3">
          Controller & Motor Status
        </h2>

        <div className="space-y-2 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-slate-600 flex items-center gap-1.5">
              <Cpu className="w-3.5 h-3.5 text-emerald-500" />
              ML Model (.pkl):
            </span>
            <span className={`font-semibold text-[11px] font-mono ${modelLoaded ? 'text-emerald-600' : 'text-rose-600'}`}>
              {modelLoaded ? 'LOADED (20 FEATURES)' : 'NOT LOADED'}
            </span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-slate-600 flex items-center gap-1.5">
              <Cpu className="w-3.5 h-3.5 text-indigo-500" />
              ESP32 DevKit V1:
            </span>
            <span
              className={`font-semibold text-[11px] font-mono ${
                esp32Connected ? 'text-emerald-600' : 'text-amber-600'
              }`}
            >
              {esp32Connected ? 'USB SERIAL 115200' : 'DISCONNECTED'}
            </span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-slate-600 flex items-center gap-1.5">
              <Compass className="w-3.5 h-3.5 text-purple-500" />
              Azimuth MG995 (GPIO 25):
            </span>
            <span className="font-semibold text-[11px] font-mono text-indigo-700">
              {motorAzimuthStatus}
            </span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-slate-600 flex items-center gap-1.5">
              <Sliders className="w-3.5 h-3.5 text-purple-500" />
              Elevation MG995 (GPIO 26):
            </span>
            <span className="font-semibold text-[11px] font-mono text-indigo-700">
              {motorElevationStatus}
            </span>
          </div>

          <div className="pt-2 border-t border-slate-100 flex items-center justify-between">
            <span className="text-slate-600 font-medium">Total Rotated:</span>
            <span className="font-mono font-bold text-[10px] text-emerald-700">
              {motorRotation.rotation_summary}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
