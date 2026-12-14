import React from 'react';
import { Zap, Thermometer, Droplets, Sun } from 'lucide-react';
import { useSimulation } from '../../context/SimulationContext';

export const EnergyWeatherCard = () => {
  const {
    voltage,
    current,
    power,
    powerSource,
    energyToday,
    temperature,
    humidity,
    lux,
    lightStatus,
    sensorStatus,
    esp32Connected,
  } = useSimulation();

  const statusBadgeClass = (status) => {
    if (status === 'OK' || status === 'LUX_ESTIMATE')
      return 'bg-emerald-50 text-emerald-700 border-emerald-200';
    if (status === 'UNAVAILABLE' || status === 'INVALID' || status === 'STALE')
      return 'bg-amber-50 text-amber-800 border-amber-200';
    return 'bg-slate-100 text-slate-600 border-slate-200';
  };

  return (
    <div className="space-y-4">
      {/* 1. INA260 Real Electrical Telemetry */}
      <div className="glass-card rounded-2xl p-4 sm:p-5">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <Zap className="w-4 h-4 text-amber-500" />
            <h2 className="text-sm font-bold text-slate-800 uppercase tracking-wider">
              Power Bus ({powerSource === 'LUX_ESTIMATE' ? 'Lux Estimate' : 'No INA260'})
            </h2>
          </div>
          <span
            className={`text-[10px] font-mono border px-2 py-0.5 rounded-full font-bold ${statusBadgeClass(
              sensorStatus.power_estimate || sensorStatus.ina260
            )}`}
          >
            PWR: {sensorStatus.power_estimate || sensorStatus.ina260}
          </span>
        </div>

        <div className="grid grid-cols-2 gap-2.5">
          <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
            <span className="text-[10px] font-semibold text-slate-500 uppercase tracking-wider">
              Bus Voltage
            </span>
            <div className="font-mono text-base font-extrabold text-slate-900 mt-0.5">
              {esp32Connected && voltage !== null ? (
                <>
                  {voltage.toFixed(2)} <span className="text-xs font-medium text-slate-500">V</span>
                </>
              ) : (
                '--'
              )}
            </div>
            <span className="text-[9px] text-slate-400">
              {powerSource === 'LUX_ESTIMATE' ? 'ESP32 Lux Curve Estimate' : 'Unavailable'}
            </span>
          </div>

          <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
            <span className="text-[10px] font-semibold text-slate-500 uppercase tracking-wider">
              Load Current
            </span>
            <div className="font-mono text-base font-extrabold text-slate-900 mt-0.5">
              {esp32Connected && current !== null ? (
                <>
                  {current.toFixed(3)} <span className="text-xs font-medium text-slate-500">A</span>
                </>
              ) : (
                '--'
              )}
            </div>
            <span className="text-[9px] text-slate-400">
              {powerSource === 'LUX_ESTIMATE' ? 'ESP32 Lux Curve Estimate' : 'Unavailable'}
            </span>
          </div>

          <div className="p-2.5 rounded-xl bg-indigo-50/70 border border-indigo-100">
            <span className="text-[10px] font-semibold text-indigo-700 uppercase tracking-wider">
              Solar Power
            </span>
            <div className="font-mono text-base font-extrabold text-indigo-900 mt-0.5">
              {esp32Connected && power !== null ? (
                <>
                  {power.toFixed(2)} <span className="text-xs font-medium text-indigo-600">W</span>
                </>
              ) : (
                '--'
              )}
            </div>
            <span className="text-[9px] text-indigo-500 font-medium">Measured Generation</span>
          </div>

          <div className="p-2.5 rounded-xl bg-emerald-50/70 border border-emerald-100">
            <span className="text-[10px] font-semibold text-emerald-700 uppercase tracking-wider">
              Harvested Today
            </span>
            <div className="font-mono text-base font-extrabold text-emerald-900 mt-0.5">
              {typeof energyToday === 'number' ? energyToday.toFixed(4) : '0.0000'}{' '}
              <span className="text-xs font-medium text-emerald-600">kWh</span>
            </div>
            <span className="text-[9px] text-emerald-500 font-medium">Integrated Power</span>
          </div>
        </div>
      </div>

      {/* 2. DHT22 & BH1750 Environmental Telemetry */}
      <div className="glass-card rounded-2xl p-4 sm:p-5">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <Thermometer className="w-4 h-4 text-sky-500" />
            <h2 className="text-sm font-bold text-slate-800 uppercase tracking-wider">
              Environment & Lux
            </h2>
          </div>
          <div className="flex items-center gap-1">
            <span
              className={`text-[9px] font-mono border px-1.5 py-0.5 rounded-full font-bold ${statusBadgeClass(
                sensorStatus.dht22
              )}`}
            >
              DHT22: {sensorStatus.dht22}
            </span>
            <span
              className={`text-[9px] font-mono border px-1.5 py-0.5 rounded-full font-bold ${statusBadgeClass(
                sensorStatus.bh1750
              )}`}
            >
              BH1750: {sensorStatus.bh1750}
            </span>
          </div>
        </div>

        <div className="grid grid-cols-3 gap-2">
          <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
            <div className="flex items-center gap-1 text-slate-500 mb-0.5">
              <Thermometer className="w-3 h-3 text-red-500" />
              <span className="text-[9px] font-semibold uppercase">Temp</span>
            </div>
            <div className="font-mono text-sm font-extrabold text-slate-800">
              {esp32Connected && temperature !== null ? `${temperature.toFixed(1)}°C` : '--'}
            </div>
            <span className="text-[9px] text-slate-400">GPIO 27</span>
          </div>

          <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
            <div className="flex items-center gap-1 text-slate-500 mb-0.5">
              <Droplets className="w-3 h-3 text-sky-500" />
              <span className="text-[9px] font-semibold uppercase">Humidity</span>
            </div>
            <div className="font-mono text-sm font-extrabold text-slate-800">
              {esp32Connected && humidity !== null ? `${humidity.toFixed(1)}%` : '--'}
            </div>
            <span className="text-[9px] text-slate-400">GPIO 27</span>
          </div>

          <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
            <div className="flex items-center gap-1 text-slate-500 mb-0.5">
              <Sun className="w-3 h-3 text-amber-500" />
              <span className="text-[9px] font-semibold uppercase">Lux</span>
            </div>
            <div className="font-mono text-sm font-extrabold text-slate-800">
              {esp32Connected && lux !== null ? `${lux.toFixed(0)}` : '--'}
            </div>
            <span className="text-[9px] text-slate-400">Monitor Only</span>
          </div>
        </div>

        <div className="mt-2.5 pt-2 border-t border-slate-100 flex items-center justify-between text-[11px] text-slate-500">
          <span>BH1750 Ambient Status:</span>
          <span className="font-mono font-bold text-slate-700">{lightStatus}</span>
        </div>
      </div>
    </div>
  );
};
