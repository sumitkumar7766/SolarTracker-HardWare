import React from 'react';
import { BrainCircuit, Sparkles, TrendingUp, CheckCircle, AlertCircle } from 'lucide-react';
import { useSimulation } from '../../context/SimulationContext';

export const AIPredictionCard = () => {
  const {
    estimatedPanelAzimuth,
    panelElevationDeg,
    power,
    targetPanelAzimuth,
    targetPanelElevation,
    azimuthCorrection,
    elevationCorrection,
    mlValid,
    mlStatus,
    modelLoaded,
    aiDecision,
    config,
  } = useSimulation();

  const isOptimal = aiDecision.includes('Aligned') || aiDecision.includes('LOCKED');

  return (
    <div className="glass-card rounded-2xl p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-xl bg-purple-50 border border-purple-100 flex items-center justify-center text-purple-600">
            <BrainCircuit className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-slate-900 leading-tight">
              AI Predictive Engine & 4-LDR Motor Decision
            </h2>
            <span className="text-[10px] font-bold text-purple-600 uppercase tracking-wide">
              solar_tracker_model.pkl (20 Validated Features — Advisory Telemetry Only)
            </span>
          </div>
        </div>

        <div
          className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-bold ${
            mlValid
              ? 'bg-purple-50 border-purple-200 text-purple-700'
              : 'bg-amber-50 border-amber-200 text-amber-800'
          }`}
        >
          {mlValid ? <Sparkles className="w-3.5 h-3.5 text-purple-500" /> : <AlertCircle className="w-3.5 h-3.5 text-amber-500" />}
          <span>{modelLoaded ? mlStatus : 'MODEL NOT LOADED'}</span>
        </div>
      </div>

      {/* Main Decision Banner */}
      <div
        className={`p-3 rounded-xl border mb-3 flex flex-wrap items-center justify-between gap-3 ${
          isOptimal
            ? 'bg-emerald-50/80 border-emerald-200 text-emerald-900'
            : 'bg-indigo-50/80 border-indigo-200 text-indigo-900'
        }`}
      >
        <div className="flex items-center gap-2.5">
          {isOptimal ? (
            <CheckCircle className="w-5 h-5 text-emerald-600 flex-shrink-0" />
          ) : (
            <TrendingUp className="w-5 h-5 text-indigo-600 flex-shrink-0" />
          )}
          <div>
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
              4-LDR Motor Control Decision (Sun Gate ≥ {config.min_sun_elevation_deg}°)
            </span>
            <span className="text-xs sm:text-sm font-extrabold">{aiDecision}</span>
          </div>
        </div>

        <div className="text-right">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
            ML Residuals (Advisory Only)
          </span>
          <span className="font-mono font-extrabold text-xs sm:text-sm text-purple-700">
            {mlValid && azimuthCorrection !== null && elevationCorrection !== null
              ? `ΔAz: ${azimuthCorrection > 0 ? '+' : ''}${azimuthCorrection.toFixed(2)}° | ΔEl: ${
                  elevationCorrection > 0 ? '+' : ''
                }${elevationCorrection.toFixed(2)}°`
              : 'Unavailable (Missing/Invalid Inputs)'}
          </span>
        </div>
      </div>

      {/* Advisory ML Coordinates vs Hardware Panel Position */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
        <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/70">
          <span className="text-[10px] font-semibold text-slate-500 uppercase">
            ML Advisory Azimuth
          </span>
          <div className="font-mono text-sm font-bold text-slate-800 mt-0.5">
            {mlValid && targetPanelAzimuth !== null ? `${targetPanelAzimuth.toFixed(1)}°` : '--'}
          </div>
          <span className="text-[9px] text-slate-400">
            Est. Panel (No Encoder): {estimatedPanelAzimuth !== null ? `${estimatedPanelAzimuth.toFixed(1)}°` : '--'}
          </span>
        </div>

        <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/70">
          <span className="text-[10px] font-semibold text-slate-500 uppercase">
            ML Advisory Elevation
          </span>
          <div className="font-mono text-sm font-bold text-slate-800 mt-0.5">
            {mlValid && targetPanelElevation !== null ? `${targetPanelElevation.toFixed(1)}°` : '--'}
          </div>
          <span className="text-[9px] text-slate-400">
            Cmd Panel El: {panelElevationDeg.toFixed(1)}°
          </span>
        </div>

        <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/70">
          <span className="text-[10px] font-semibold text-slate-500 uppercase">
            Measured Power (INA260)
          </span>
          <div className="font-mono text-sm font-bold text-indigo-600 mt-0.5">
            {power !== null ? `${power.toFixed(2)} W` : '--'}
          </div>
          <span className="text-[9px] text-slate-400">Real Hardware Bus</span>
        </div>

        <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/70">
          <span className="text-[10px] font-semibold text-slate-500 uppercase">
            4-LDR Dead Zones
          </span>
          <div className="font-mono text-sm font-bold text-slate-700 mt-0.5">
            ±{config.az_deadzone} / ±{config.el_deadzone}
          </div>
          <span className="text-[9px] text-slate-400">ADC Counts (Az / El)</span>
        </div>
      </div>

      <div className="mt-3 pt-2 text-[10px] text-slate-400 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100">
        <span>
          * Physical motor actuation is governed strictly by Sun Elevation ≥ {config.min_sun_elevation_deg}° and valid 4-LDR feedback.
        </span>
        <span className="font-mono font-semibold text-purple-600">Model: solar_tracker_model.pkl</span>
      </div>
    </div>
  );
};
