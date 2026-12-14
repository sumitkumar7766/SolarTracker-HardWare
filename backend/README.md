# AI Solar Tracker IoT System – Hardware, Firmware, Backend & Frontend

Complete real-time dual-axis solar tracking system integrating ESP32 DevKit V1 USB Serial telemetry, FastAPI backend, `pvlib` astronomical ephemeris (≥ 30° Sun elevation gate), mandatory 4-LDR closed-loop motor control, pre-trained advisory ML (`solar_tracker_model.pkl`), and live React/Three.js dashboard.

---

## 1. ESP32 DevKit V1 Wiring & Pin Configuration

| Subsystem | Signal / Pin | ESP32 DevKit V1 GPIO | Notes |
| :--- | :--- | :--- | :--- |
| **4-LDR Array** | TOP LDR | **GPIO 34** | Input-only ADC1 (10kΩ voltage divider) |
| **4-LDR Array** | BOTTOM LDR | **GPIO 35** | Input-only ADC1 (10kΩ voltage divider) |
| **4-LDR Array** | LEFT LDR | **GPIO 32** | ADC1 |
| **4-LDR Array** | RIGHT LDR | **GPIO 33** | ADC1 |
| **BH1750** | SDA / SCL | **GPIO 21 / GPIO 22** | I2C `0x23` (`ADDR` -> GND) |
| **INA260** | SDA / SCL | **GPIO 21 / GPIO 22** | I2C `0x40` (shared I2C bus) |
| **DHT22** | DATA | **GPIO 27** | 4.7kΩ–10kΩ pull-up to 3.3V |
| **Azimuth MG995** | PWM Signal | **GPIO 25** | Continuous-rotation MG995 (~1500 µs neutral) |
| **Elevation MG995** | PWM Signal | **GPIO 26** | Positional MG995 (10°–170°, init 90°) |

### External Motor Power Supply (Mandatory)
- Power both MG995 servos from a **dedicated regulated 5–6V DC supply** with sufficient current capacity (≥ 3A peak).
- **Connect external supply GND and ESP32 GND together** (common ground reference). Do **not** power MG995 motors from the ESP32 3.3V/5V USB regulator.

---

## 2. Firmware Flashing (`preprocess/esp32_sensor_sender.ino`)

1. Open [esp32_sensor_sender.ino](../preprocess/esp32_sensor_sender.ino) in Arduino IDE.
2. Install libraries: `DHT sensor library`, `hp_BH1750`, `Adafruit INA260 Library`, `ESP32Servo`.
3. Select **ESP32 Dev Module**, baud **115200**, and upload over USB.
4. Close Serial Monitor before starting the FastAPI backend so the USB serial port is free.

---

## 3. Running Backend & Frontend

### Backend (FastAPI @ 8000)
```bash
cd /Users/sumitkumar776693/Desktop/Project/SolarPanelIOT/backend
python3.13 -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### Frontend (React Vite @ 5173)
```bash
cd /Users/sumitkumar776693/Desktop/Project/SolarPanelIOT/prototype
npm run dev
```

---

## 4. Safe Commissioning, Calibration & Testing Sequence

`MOTOR_ENABLED` defaults to `false` in `backend/.env` so you can verify the entire pipeline before moving physical motors:

1. **Serial & Sensors (Dry-Run Mode, `MOTOR_ENABLED=false`)**:
   - Confirm ESP32 connects in the dashboard header (`ESP32 CONNECTED`) or use **Settings → Scan Ports** to pick `/dev/cu.usbserial-*`.
   - Verify all 4 LDRs (`GPIO 34/35/32/33`), `Horizontal_Error = Right - Left`, `Vertical_Error = Top - Bottom`, and secondary sensors (`BH1750`, `INA260`, `DHT22`). Unavailable hardware displays `--` and `UNAVAILABLE` (never fabricated values).
   - Click **Zero-Balance 4-LDR Offsets** under uniform light if the LDRs have small baseline tolerances.
2. **Solar Position & 30° Safety Gate**:
   - Check the independent **Sun Position** card (`pvlib`, configured `LATITUDE`/`LONGITUDE`/`TIMEZONE`).
   - Click **Track Sun**. If Sun Elevation `< 30°`, the dashboard shows **`Tracking Paused – Sun Elevation Below 30°`** and holds/stops motors.
   - If Sun Elevation `>= 30°`, the dashboard shows **`Tracking Active – LDR-Based Correction`** and reports `WOULD MOVE LEFT/RIGHT/UP/DOWN` in dry-run mode.
3. **Neutral & Direction Calibration (`MOTOR_ENABLED=true`)**:
   - Enable physical motors via **Settings** (or set `MOTOR_ENABLED=true` in `backend/.env`) with external 5–6V motor power connected.
   - If the continuous MG995 creeps at `1500` µs, adjust **Az Neutral (µs)** in Settings until stationary.
   - Test slow movements in **MANUAL** mode using the D-Pad; toggle **Reverse Azimuth** / **Reverse Elevation** if physical mounting moves opposite to the command.
   - Verify **Emergency Stop** immediately sends `CMD,MOTOR,STOP` and latches until **Reset Emergency Stop** is clicked.
