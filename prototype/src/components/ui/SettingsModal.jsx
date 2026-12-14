import React, { useState, useEffect } from 'react';
import { X, Settings, RefreshCw, ShieldAlert } from 'lucide-react';
import { useSimulation } from '../../context/SimulationContext';

export const SettingsModal = ({ isOpen, onClose }) => {
  const {
    config,
    updateBackendConfig,
    serialPorts,
    refreshSerialPorts,
    reconnectSerialPort,
    showLabels,
    setShowLabels,
    showSunPath,
    setShowSunPath,
    showElectronics,
    setShowElectronics,
  } = useSimulation();

  const [draft, setDraft] = useState(config);
  const [selectedPort, setSelectedPort] = useState(config.serial_port || '');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setDraft(config);
      setSelectedPort(config.serial_port || '');
      refreshSerialPorts();
    }
  }, [isOpen, config, refreshSerialPorts]);

  if (!isOpen) return null;

  const handleSave = async () => {
    setSaving(true);
    try {
      await updateBackendConfig({
        motor_enabled: draft.motor_enabled,
        min_sun_elevation_deg: Number(draft.min_sun_elevation_deg),
        az_deadzone: Number(draft.az_deadzone),
        el_deadzone: Number(draft.el_deadzone),
        az_neutral: Number(draft.az_neutral),
        az_speed: Number(draft.az_speed),
        az_pulse_ms: Number(draft.az_pulse_ms),
        elevation_step_deg: Number(draft.elevation_step_deg),
        elevation_min: Number(draft.elevation_min),
        elevation_max: Number(draft.elevation_max),
        azimuth_reverse: !!draft.azimuth_reverse,
        elevation_reverse: !!draft.elevation_reverse,
      });
      if (selectedPort && selectedPort !== config.serial_port) {
        await reconnectSerialPort(selectedPort);
      }
      onClose();
    } catch {
      // handled in context log
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/40 backdrop-blur-xs animate-in fade-in duration-200">
      <div className="glass-card rounded-2xl max-w-lg w-full p-6 shadow-2xl border border-slate-200 animate-in zoom-in-95 duration-200">
        <div className="flex items-start justify-between pb-4 border-b border-slate-100">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-indigo-50 border border-indigo-100 flex items-center justify-center text-indigo-600">
              <Settings className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900">Hardware Calibration & Safety</h3>
              <p className="text-xs text-slate-500">Synced live to FastAPI & ESP32 firmware</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-lg hover:bg-slate-100 text-slate-400 hover:text-slate-600 transition-colors cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="py-4 space-y-4 text-xs max-h-[65vh] overflow-y-auto pr-1">
          {/* Motor Enable Safety Gate */}
          <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 space-y-2">
            <label className="flex items-center justify-between cursor-pointer">
              <span className="font-bold text-amber-900 flex items-center gap-1.5">
                <ShieldAlert className="w-4 h-4 text-amber-600" />
                Enable Physical Motors (MOTOR_ENABLED)
              </span>
              <input
                type="checkbox"
                checked={!!draft.motor_enabled}
                onChange={(e) => setDraft({ ...draft, motor_enabled: e.target.checked })}
                className="rounded text-indigo-600 focus:ring-0 cursor-pointer w-4 h-4"
              />
            </label>
            <p className="text-[10px] text-amber-800">
              Keep OFF during initial serial/LDR/solar verification. Enable only with external 5–6V motor supply & common GND connected.
            </p>
          </div>

          {/* USB Serial Port Selection */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-slate-700">ESP32 USB Serial Port (115200 baud)</span>
              <button
                onClick={refreshSerialPorts}
                className="text-[10px] text-indigo-600 hover:underline flex items-center gap-1 cursor-pointer"
              >
                <RefreshCw className="w-3 h-3" /> Scan Ports
              </button>
            </div>
            <div className="flex gap-2">
              <input
                type="text"
                value={selectedPort}
                onChange={(e) => setSelectedPort(e.target.value)}
                list="serial-port-options"
                className="flex-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white font-mono text-[11px]"
                placeholder="/dev/cu.usbserial-0001"
              />
              <datalist id="serial-port-options">
                {serialPorts.map((p) => (
                  <option key={p.device} value={p.device}>
                    {p.description}
                  </option>
                ))}
              </datalist>
            </div>
          </div>

          {/* Dead Zones & Sun Gate */}
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="block text-[10px] font-semibold text-slate-600 mb-1">
                Min Sun El (°)
              </label>
              <input
                type="number"
                min="0"
                max="85"
                value={draft.min_sun_elevation_deg}
                onChange={(e) => setDraft({ ...draft, min_sun_elevation_deg: e.target.value })}
                className="w-full px-2 py-1.5 rounded-lg border border-slate-200 font-mono"
              />
            </div>
            <div>
              <label className="block text-[10px] font-semibold text-slate-600 mb-1">
                Az Deadzone (ADC)
              </label>
              <input
                type="number"
                min="5"
                max="500"
                value={draft.az_deadzone}
                onChange={(e) => setDraft({ ...draft, az_deadzone: e.target.value })}
                className="w-full px-2 py-1.5 rounded-lg border border-slate-200 font-mono"
              />
            </div>
            <div>
              <label className="block text-[10px] font-semibold text-slate-600 mb-1">
                El Deadzone (ADC)
              </label>
              <input
                type="number"
                min="5"
                max="500"
                value={draft.el_deadzone}
                onChange={(e) => setDraft({ ...draft, el_deadzone: e.target.value })}
                className="w-full px-2 py-1.5 rounded-lg border border-slate-200 font-mono"
              />
            </div>
          </div>

          {/* Servo Calibration & Pulse Settings */}
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="block text-[10px] font-semibold text-slate-600 mb-1">
                Az Neutral (µs)
              </label>
              <input
                type="number"
                min="1300"
                max="1700"
                value={draft.az_neutral}
                onChange={(e) => setDraft({ ...draft, az_neutral: e.target.value })}
                className="w-full px-2 py-1.5 rounded-lg border border-slate-200 font-mono"
              />
            </div>
            <div>
              <label className="block text-[10px] font-semibold text-slate-600 mb-1">
                Az Speed Offset (µs)
              </label>
              <input
                type="number"
                min="10"
                max="200"
                value={draft.az_speed}
                onChange={(e) => setDraft({ ...draft, az_speed: e.target.value })}
                className="w-full px-2 py-1.5 rounded-lg border border-slate-200 font-mono"
              />
            </div>
            <div>
              <label className="block text-[10px] font-semibold text-slate-600 mb-1">
                Az Pulse (ms)
              </label>
              <input
                type="number"
                min="50"
                max="1500"
                value={draft.az_pulse_ms}
                onChange={(e) => setDraft({ ...draft, az_pulse_ms: e.target.value })}
                className="w-full px-2 py-1.5 rounded-lg border border-slate-200 font-mono"
              />
            </div>
          </div>

          {/* Elevation Limits & Direction Inversion */}
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="block text-[10px] font-semibold text-slate-600 mb-1">
                El Step (°)
              </label>
              <input
                type="number"
                min="1"
                max="10"
                value={draft.elevation_step_deg}
                onChange={(e) => setDraft({ ...draft, elevation_step_deg: e.target.value })}
                className="w-full px-2 py-1.5 rounded-lg border border-slate-200 font-mono"
              />
            </div>
            <div>
              <label className="block text-[10px] font-semibold text-slate-600 mb-1">
                El Min (°)
              </label>
              <input
                type="number"
                min="0"
                max="85"
                value={draft.elevation_min}
                onChange={(e) => setDraft({ ...draft, elevation_min: e.target.value })}
                className="w-full px-2 py-1.5 rounded-lg border border-slate-200 font-mono"
              />
            </div>
            <div>
              <label className="block text-[10px] font-semibold text-slate-600 mb-1">
                El Max (°)
              </label>
              <input
                type="number"
                min="95"
                max="180"
                value={draft.elevation_max}
                onChange={(e) => setDraft({ ...draft, elevation_max: e.target.value })}
                className="w-full px-2 py-1.5 rounded-lg border border-slate-200 font-mono"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <label className="flex items-center justify-between p-2 rounded-lg bg-slate-50 border border-slate-100 cursor-pointer">
              <span className="text-slate-700 font-medium">Reverse Azimuth</span>
              <input
                type="checkbox"
                checked={!!draft.azimuth_reverse}
                onChange={(e) => setDraft({ ...draft, azimuth_reverse: e.target.checked })}
                className="rounded text-indigo-600 focus:ring-0 cursor-pointer w-4 h-4"
              />
            </label>
            <label className="flex items-center justify-between p-2 rounded-lg bg-slate-50 border border-slate-100 cursor-pointer">
              <span className="text-slate-700 font-medium">Reverse Elevation</span>
              <input
                type="checkbox"
                checked={!!draft.elevation_reverse}
                onChange={(e) => setDraft({ ...draft, elevation_reverse: e.target.checked })}
                className="rounded text-indigo-600 focus:ring-0 cursor-pointer w-4 h-4"
              />
            </label>
          </div>

          {/* 3D Visual Overlays */}
          <div className="space-y-2 pt-3 border-t border-slate-100">
            <span className="font-semibold text-slate-700 block">3D Visual Overlays</span>

            <label className="flex items-center justify-between p-2 rounded-lg bg-slate-50 border border-slate-100 cursor-pointer">
              <span className="text-slate-600">Show 3D Component Labels</span>
              <input
                type="checkbox"
                checked={showLabels}
                onChange={(e) => setShowLabels(e.target.checked)}
                className="rounded text-indigo-600 focus:ring-0 cursor-pointer w-4 h-4"
              />
            </label>

            <label className="flex items-center justify-between p-2 rounded-lg bg-slate-50 border border-slate-100 cursor-pointer">
              <span className="text-slate-600">Show Sun Path Trajectory Arc</span>
              <input
                type="checkbox"
                checked={showSunPath}
                onChange={(e) => setShowSunPath(e.target.checked)}
                className="rounded text-indigo-600 focus:ring-0 cursor-pointer w-4 h-4"
              />
            </label>

            <label className="flex items-center justify-between p-2 rounded-lg bg-slate-50 border border-slate-100 cursor-pointer">
              <span className="text-slate-600">Transparent Electronics Box</span>
              <input
                type="checkbox"
                checked={showElectronics}
                onChange={(e) => setShowElectronics(e.target.checked)}
                className="rounded text-indigo-600 focus:ring-0 cursor-pointer w-4 h-4"
              />
            </label>
          </div>
        </div>

        <div className="pt-4 border-t border-slate-100 flex justify-end gap-2">
          <button
            onClick={onClose}
            className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-xl transition-colors cursor-pointer"
          >
            Cancel
          </button>
          <button
            onClick={handleSave}
            disabled={saving}
            className="px-4 py-2 text-xs font-bold text-white bg-indigo-600 hover:bg-indigo-700 rounded-xl shadow-sm transition-colors cursor-pointer disabled:opacity-50"
          >
            {saving ? 'Syncing...' : 'Apply & Sync to ESP32'}
          </button>
        </div>
      </div>
    </div>
  );
};
