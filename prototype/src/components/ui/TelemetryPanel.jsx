import React from 'react';
import { Activity, Compass, RotateCcw } from 'lucide-react';
import { useSimulation } from '../../context/SimulationContext';

export const TelemetryPanel = () => {
  const {
    ldr,
    sensorStatus,
    estimatedPanelAzimuth,
    azimuthIsMeasured,
    panelElevationDeg,
    motorAzimuthStatus,
    motorElevationStatus,
    azimuthCommandUs,
    motorRotation,
    resetRotation,
    esp32Connected,
    config,
  } = useSimulation();

  const hasLdr = esp32Connected && ldr.is_valid;
  const horizontalError = ldr.horizontal_error;
  const verticalError = ldr.vertical_error;
  const horizNorm = ldr.horizontal_normalized;
  const vertNorm = ldr.vertical_normalized;

  const isHorizExceeded =
    hasLdr && horizontalError !== null && Math.abs(horizontalError) > (config.az_deadzone ?? 50);
  const isVertExceeded =
    hasLdr && verticalError !== null && Math.abs(verticalError) > (config.el_deadzone ?? 50);

  const getPercent = (val) =>
    typeof val === 'number' ? Math.min(100, Math.max(0, (val / 4095) * 100)) : 0;

  const ldrCards = [
    { label: 'TOP LDR', gpio: 'GPIO 34', value: ldr.top },
    { label: 'BOTTOM LDR', gpio: 'GPIO 35', value: ldr.bottom },
    { label: 'LEFT LDR', gpio: 'GPIO 32', value: ldr.left },
    { label: 'RIGHT LDR', gpio: 'GPIO 33', value: ldr.right },
  ];

  return (
    <div className="space-y-4">
      {/* 1. Four Physical LDR Sensors Card */}
      <div className="glass-card rounded-2xl p-4 sm:p-5">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-indigo-600" />
            <h2 className="text-sm font-bold text-slate-800 uppercase tracking-wider">
              4-LDR Sensor Feedback
            </h2>
          </div>
          <span
            className={`text-[10px] font-mono px-2 py-0.5 rounded-full font-bold ${
              hasLdr
                ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                : 'bg-rose-50 text-rose-700 border border-rose-200'
            }`}
          >
            {esp32Connected ? `LDR: ${sensorStatus.ldr}` : 'DISCONNECTED'}
          </span>
        </div>

        {esp32Connected && ldr.error && (
          <div className="mb-2.5 px-2.5 py-1.5 rounded-lg bg-rose-50 border border-rose-200 text-[10px] font-mono text-rose-700">
            {ldr.error}
          </div>
        )}

        {/* 4 Physical LDR Cards */}
        <div className="grid grid-cols-2 gap-2.5">
          {ldrCards.map((item) => (
            <div
              key={item.gpio}
              className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80 hover:border-indigo-200 transition-colors"
            >
              <div className="flex items-center justify-between mb-1">
                <span className="text-[11px] font-bold text-slate-700">{item.label}</span>
                <span className="text-[9px] font-mono text-slate-400">{item.gpio}</span>
              </div>
              <div className="font-mono text-base font-extrabold text-slate-900">
                {item.value !== null && item.value !== undefined ? item.value : '--'}
              </div>
              <div className="w-full bg-slate-200 rounded-full h-1.5 mt-1.5 overflow-hidden">
                <div
                  className="bg-indigo-600 h-1.5 rounded-full transition-all duration-150"
                  style={{ width: `${getPercent(item.value)}%` }}
                />
              </div>
            </div>
          ))}
        </div>

        {/* Mandatory Differential & Normalized Errors */}
        <div className="mt-3 pt-3 border-t border-slate-100 grid grid-cols-2 gap-2 text-xs">
          <div className="p-2 rounded-lg bg-slate-50 border border-slate-100">
            <div className="text-[10px] text-slate-500 font-medium">Horizontal (R - L)</div>
            <div className="flex items-center justify-between mt-0.5">
              <span className="font-mono font-bold text-slate-800">
                {horizontalError !== null
                  ? horizontalError >= 0
                    ? `+${horizontalError}`
                    : horizontalError
                  : '--'}
              </span>
              {hasLdr && (
                <span
                  className={`text-[9px] font-bold px-1.5 py-0.2 rounded ${
                    isHorizExceeded
                      ? 'bg-amber-100 text-amber-800'
                      : 'bg-emerald-100 text-emerald-800'
                  }`}
                >
                  {isHorizExceeded ? (horizontalError > 0 ? 'RIGHT' : 'LEFT') : 'DEADZONE'}
                </span>
              )}
            </div>
            <div className="text-[9px] font-mono text-slate-400 mt-0.5">
              Norm: {horizNorm !== null ? horizNorm.toFixed(3) : '--'}
            </div>
          </div>

          <div className="p-2 rounded-lg bg-slate-50 border border-slate-100">
            <div className="text-[10px] text-slate-500 font-medium">Vertical (T - B)</div>
            <div className="flex items-center justify-between mt-0.5">
              <span className="font-mono font-bold text-slate-800">
                {verticalError !== null
                  ? verticalError >= 0
                    ? `+${verticalError}`
                    : verticalError
                  : '--'}
              </span>
              {hasLdr && (
                <span
                  className={`text-[9px] font-bold px-1.5 py-0.2 rounded ${
                    isVertExceeded
                      ? 'bg-amber-100 text-amber-800'
                      : 'bg-emerald-100 text-emerald-800'
                  }`}
                >
                  {isVertExceeded ? (verticalError > 0 ? 'UP' : 'DOWN') : 'DEADZONE'}
                </span>
              )}
            </div>
            <div className="text-[9px] font-mono text-slate-400 mt-0.5">
              Norm: {vertNorm !== null ? vertNorm.toFixed(3) : '--'}
            </div>
          </div>
        </div>
      </div>

      {/* 2. Independent Solar Panel Position & Motor Status Card */}
      <div className="glass-card rounded-2xl p-4 sm:p-5">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <Compass className="w-4 h-4 text-indigo-600" />
            <h2 className="text-sm font-bold text-slate-800 uppercase tracking-wider">
              Panel Position & Rotation
            </h2>
          </div>
          <button
            onClick={resetRotation}
            className="text-[10px] font-bold text-indigo-700 bg-indigo-50 hover:bg-indigo-100 px-2 py-0.5 rounded-full border border-indigo-200 flex items-center gap-1 cursor-pointer"
            title="Reset net rotation counter to 0° from current position"
          >
            <RotateCcw className="w-3 h-3" />
            <span>Reset 0°</span>
          </button>
        </div>

        <div className="space-y-3">
          {/* Azimuth Axis: Movement State + Estimated Dead-Reckoning (No Encoder) */}
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/80">
            <div className="flex items-center justify-between text-xs mb-1">
              <span className="font-bold text-slate-700">Azimuth Movement State</span>
              <span
                className={`font-mono font-bold px-2 py-0.5 rounded-full text-[11px] ${
                  motorAzimuthStatus === 'LEFT' || motorAzimuthStatus === 'RIGHT'
                    ? 'bg-emerald-100 text-emerald-800'
                    : 'bg-slate-200 text-slate-700'
                }`}
              >
                {motorAzimuthStatus}
              </span>
            </div>

            <div className="flex items-center justify-between text-[11px] text-slate-600 mt-1.5">
              <span>Est. Azimuth (No Encoder):</span>
              <span className="font-mono font-bold text-indigo-600">
                {estimatedPanelAzimuth !== null ? `${estimatedPanelAzimuth.toFixed(1)}°` : '--'}
              </span>
            </div>
            <div className="flex items-center justify-between text-[11px] text-slate-700 mt-1">
              <span>Rotated (Est.):</span>
              <span className="font-mono font-bold text-emerald-700">
                {motorRotation.azimuth_rotated_deg >= 0 ? '+' : ''}
                {motorRotation.azimuth_rotated_deg.toFixed(1)}° ({motorRotation.azimuth_pulse_count} pulses, Total {motorRotation.azimuth_total_travel_deg.toFixed(1)}°)
              </span>
            </div>
            <div className="text-[9px] text-slate-400 mt-0.5">
              {azimuthIsMeasured
                ? 'Measured by encoder'
                : 'Estimated from commanded pulses only (continuous MG995 has no encoder)'}
            </div>

            <div className="mt-2 pt-2 border-t border-slate-200/60 flex items-center justify-between text-xs">
              <span className="text-slate-500 font-medium">Azimuth MG995 (GPIO 25):</span>
              <span className="font-semibold font-mono text-slate-700">
                {azimuthCommandUs} µs
              </span>
            </div>
          </div>

          {/* Elevation Axis: Known Commanded Positional Angle (10° - 170°) */}
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/80">
            <div className="flex items-center justify-between text-xs mb-1">
              <span className="font-bold text-slate-700">Commanded Panel Elevation</span>
              <span className="font-mono font-bold text-indigo-600">
                {panelElevationDeg.toFixed(1)}°
              </span>
            </div>
            <div className="w-full bg-slate-200 rounded-full h-2 overflow-hidden">
              <div
                className="bg-indigo-600 h-2 rounded-full transition-all duration-150"
                style={{
                  width: `${Math.max(0, Math.min(100, ((panelElevationDeg - 10) / 160.0) * 100))}%`,
                }}
              />
            </div>
            <div className="flex justify-between text-[9px] text-slate-400 mt-1 font-mono">
              <span>10° Min</span>
              <span>90° Init</span>
              <span>170° Max</span>
            </div>

            <div className="flex items-center justify-between text-[11px] text-slate-700 mt-2">
              <span>Rotated from Start:</span>
              <span className="font-mono font-bold text-emerald-700">
                {motorRotation.elevation_rotated_deg >= 0 ? '+' : ''}
                {motorRotation.elevation_rotated_deg.toFixed(1)}° ({motorRotation.elevation_step_count} steps, Total {motorRotation.elevation_total_travel_deg.toFixed(1)}°)
              </span>
            </div>

            <div className="mt-2.5 pt-2 border-t border-slate-200/60 flex items-center justify-between text-xs">
              <span className="text-slate-500 font-medium">Elevation MG995 (GPIO 26):</span>
              <span
                className={`font-semibold font-mono flex items-center gap-1.5 ${
                  motorElevationStatus !== 'HOLD' ? 'text-indigo-600' : 'text-slate-500'
                }`}
              >
                <span
                  className={`w-2 h-2 rounded-full ${
                    motorElevationStatus !== 'HOLD'
                      ? 'bg-indigo-500 animate-pulse'
                      : 'bg-slate-300'
                  }`}
                />
                {motorElevationStatus}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
