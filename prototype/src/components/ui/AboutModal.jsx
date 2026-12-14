import React from 'react';
import { X, Sun, Cpu } from 'lucide-react';

export const AboutModal = ({ isOpen, onClose }) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/40 backdrop-blur-xs animate-in fade-in duration-200">
      <div className="glass-card rounded-2xl max-w-xl w-full p-6 shadow-2xl border border-slate-200 animate-in zoom-in-95 duration-200">
        <div className="flex items-start justify-between pb-4 border-b border-slate-100">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-amber-500 text-white flex items-center justify-center shadow-md shadow-amber-500/20">
              <Sun className="w-6 h-6" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900">About AI Solar Tracker</h3>
              <p className="text-xs text-slate-500">
                Real-Time Dual-Axis Solar Tracking & Telemetry System
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-lg hover:bg-slate-100 text-slate-400 hover:text-slate-600 transition-colors cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="py-4 space-y-3 text-xs text-slate-600 leading-relaxed max-h-[60vh] overflow-y-auto pr-1">
          <p>
            The <strong>AI Solar Tracker</strong> integrates an ESP32 DevKit V1 hardware controller, a FastAPI USB-Serial backend with <code>pvlib</code> astronomical ephemeris, a pre-trained Gradient Boosting advisory model, and a live React + Three.js dashboard.
          </p>

          <div className="p-3 bg-indigo-50/70 rounded-xl border border-indigo-100 space-y-1.5">
            <h4 className="font-bold text-indigo-900 text-xs flex items-center gap-1.5">
              <Cpu className="w-4 h-4 text-indigo-600" />
              ESP32 DevKit V1 Pin & Hardware Configuration
            </h4>
            <ul className="space-y-1 text-indigo-800 text-[11px] list-disc list-inside">
              <li><strong>4-LDR Feedback Array:</strong> Top (GPIO 34), Bottom (GPIO 35), Left (GPIO 32), Right (GPIO 33)</li>
              <li><strong>Azimuth Drive:</strong> Continuous-rotation MG995 servo on GPIO 25 (~1500 µs neutral)</li>
              <li><strong>Elevation Drive:</strong> Positional MG995 servo on GPIO 26 (10°–170°, init 90°)</li>
              <li><strong>Ambient Light Monitor:</strong> BH1750 on I2C SDA GPIO 21 / SCL GPIO 22 (0x23)</li>
              <li><strong>Power Monitor:</strong> INA260 on I2C SDA GPIO 21 / SCL GPIO 22 (0x40)</li>
              <li><strong>Environment Sensor:</strong> DHT22 Data on GPIO 27</li>
            </ul>
          </div>

          <p>
            <strong>Mandatory Tracking Gate:</strong> Automatic motor actuation is permitted only when the calculated <code>pvlib</code> Sun Elevation is ≥ 30°, Track Sun is active, and all four LDR readings are valid.
          </p>

          <p>
            <strong>4-LDR Control & ML Separation:</strong> Motor corrections use <code>Horizontal_Error = Right_LDR - Left_LDR</code> and <code>Vertical_Error = Top_LDR - Bottom_LDR</code>. Advisory predictions from <code>solar_tracker_model.pkl</code> never override hardware safety or 4-LDR feedback.
          </p>
        </div>

        <div className="pt-4 border-t border-slate-100 flex justify-end">
          <button
            onClick={onClose}
            className="px-4 py-2 text-xs font-bold text-white bg-indigo-600 hover:bg-indigo-700 rounded-xl shadow-sm transition-colors cursor-pointer"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
