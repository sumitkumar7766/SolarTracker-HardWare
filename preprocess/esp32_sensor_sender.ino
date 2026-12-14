
/*
 * ================================================================
 * ESP32 DUAL AXIS SOLAR TRACKER
 * ESP32 DevKit V1 | USB Serial 115200
 *
 * LDR:
 * TOP     GPIO 34
 * BOTTOM  GPIO 35
 * LEFT    GPIO 32
 * RIGHT   GPIO 33
 *
 * BH1750:
 * SDA GPIO 21
 * SCL GPIO 22
 * Address 0x23
 *
 * DHT22:
 * DATA GPIO 27
 *
 * MG995:
 * Azimuth   GPIO 25 (Continuous rotation)
 * Elevation GPIO 26 (Positional)
 *
 * Voltage / Current / Power:
 * Calculated using the ORIGINAL LUX-BASED LOGIC.
 * These are estimates, not INA260 measurements.
 * ================================================================
 */

#include <Wire.h>
#include <DHT.h>
#include <hp_BH1750.h>
#include <ESP32Servo.h>
#include <math.h>

// ---------------- PIN CONFIGURATION ----------------

#define LDR_TOP_PIN       34
#define LDR_BOTTOM_PIN    35
#define LDR_LEFT_PIN      32
#define LDR_RIGHT_PIN     33

#define I2C_SDA_PIN       21
#define I2C_SCL_PIN       22

#define DHT_PIN           27
#define DHT_TYPE          DHT22

#define AZIMUTH_PIN       25
#define ELEVATION_PIN     26

// ---------------- TIMING ----------------

#define LUX_LOW_THRESHOLD         150.0f
#define TELEMETRY_INTERVAL_MS     500UL
#define DHT_INTERVAL_MS           2000UL
#define MOTOR_COMMAND_TIMEOUT_MS  3000UL
#define SENSOR_ERR_INTERVAL_MS    10000UL
#define ADC_SAMPLES               4

// ---------------- MOTOR SETTINGS ----------------

int azNeutralUs = 1500;
int azSpeedUs = 300;
int azimuthMinDeg = 0;
int azimuthMaxDeg = 180;
int azimuthInitial = 90;
int azimuthStepDeg = 5;
int currentAzimuthAngle = 90;

unsigned long azPulseDurationMs = 420UL;
unsigned long activePulseDurationMs = 420UL;

int elevationMinDeg = 10;
int elevationMaxDeg = 170;
int elevationInitial = 90;
int elevationStepDeg = 1;

int deadzoneError = 50;

// ---------------- LDR OFFSETS ----------------

int ldrOffsetTop = 0;
int ldrOffsetBottom = 0;
int ldrOffsetLeft = 0;
int ldrOffsetRight = 0;

// ---------------- SENSOR OBJECTS ----------------

DHT dht(DHT_PIN, DHT_TYPE);
hp_BH1750 bh1750;

Servo servoAzimuth;
Servo servoElevation;

// ---------------- SENSOR STATUS ----------------

bool has_bh1750 = false;

float lastValidLux = NAN;
unsigned long lastBh1750ValidMs = 0;

float temperature = NAN;
float humidity = NAN;

bool dht22_ok = false;

unsigned long lastDhtReadMs = 0;

// ---------------- MOTOR STATE ----------------

int currentAzimuthCommand = 1500;
int currentElevationAngle = 90;

bool isMotorWatchdogArmed = false;
bool azPulseActive = false;

unsigned long azPulseStartMs = 0;
unsigned long lastMotorCommandTime = 0;

// ---------------- TIMERS ----------------

unsigned long lastTelemetryTime = 0;
unsigned long lastSensorErrorTime = 0;

// ---------------- SERIAL BUFFER ----------------

String serialRxBuffer = "";

// ---------------- FUNCTION DECLARATIONS ----------------

void processSerialCommand(const String& cmd);
void stopAllMotors();
void startAzimuthMove(int direction);
void stepAzimuth(int delta);
void stopAzimuthMotor();
void stepElevation(int delta);
int readAveragedADC(int pin);
void calculateLuxPower(
  float lux,
  float &voltage,
  float &current,
  float &power
);

// ================================================================
// SETUP
// ================================================================

void setup() {

  Serial.begin(115200);

  unsigned long startWait = millis();
  while (!Serial && millis() - startWait < 3000UL) {
    delay(10);
  }

  // I2C
  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
  Wire.setClock(100000);

  // DHT22
  dht.begin();

  // BH1750
  if (bh1750.begin(BH1750_TO_GROUND)) {

    has_bh1750 = true;

    bh1750.setQuality(BH1750_QUALITY_HIGH);
    bh1750.start();

  } else {

    has_bh1750 = false;
    Serial.println("ERR,SENSOR,BH1750_INIT_FAILED");
  }

  // ADC CONFIGURATION
  analogReadResolution(12);

  analogSetPinAttenuation(LDR_TOP_PIN, ADC_11db);
  analogSetPinAttenuation(LDR_BOTTOM_PIN, ADC_11db);
  analogSetPinAttenuation(LDR_LEFT_PIN, ADC_11db);
  analogSetPinAttenuation(LDR_RIGHT_PIN, ADC_11db);

  // SERVO CONFIGURATION
  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  ESP32PWM::allocateTimer(2);
  ESP32PWM::allocateTimer(3);

  servoAzimuth.setPeriodHertz(50);
  servoElevation.setPeriodHertz(50);

  servoAzimuth.attach(AZIMUTH_PIN, 500, 2500);
  servoElevation.attach(ELEVATION_PIN, 500, 2500);

  // SAFE INITIAL POSITION
  currentAzimuthAngle = azimuthInitial;
  currentAzimuthCommand = map(currentAzimuthAngle, 0, 180, 500, 2500);
  currentElevationAngle = elevationInitial;

  servoAzimuth.write(currentAzimuthAngle);
  servoElevation.write(currentElevationAngle);

  isMotorWatchdogArmed = false;
  azPulseActive = false;

  lastMotorCommandTime = millis();
  lastDhtReadMs = millis() - DHT_INTERVAL_MS;

  delay(500);

  Serial.println("SYSTEM_READY");
}

// ================================================================
// MAIN LOOP
// ================================================================

void loop() {

  unsigned long currentMillis = millis();

  // ------------------------------------------------
  // 1. SERIAL COMMAND LISTENER
  // ------------------------------------------------

  while (Serial.available() > 0) {

    char c = (char)Serial.read();

    if (c == '\n' || c == '\r') {

      serialRxBuffer.trim();

      if (serialRxBuffer.length() > 0) {

        processSerialCommand(serialRxBuffer);
        serialRxBuffer = "";
      }

    } else {

      if (serialRxBuffer.length() < 96) {
        serialRxBuffer += c;
      }
    }
  }

  // ------------------------------------------------
  // 2. AZIMUTH PULSE TIMER (NO SNAP-BACK)
  // ------------------------------------------------
  azPulseActive = false;

  // ------------------------------------------------
  // 3. MOTOR WATCHDOG
  // ------------------------------------------------

  if (
    isMotorWatchdogArmed &&
    currentMillis - lastMotorCommandTime >
      MOTOR_COMMAND_TIMEOUT_MS
  ) {

    stopAllMotors();

    Serial.println(
      "WARN,WATCHDOG_TIMEOUT_MOTORS_STOPPED"
    );
  }

  // ------------------------------------------------
  // 4. TELEMETRY INTERVAL
  // ------------------------------------------------

  if (
    currentMillis - lastTelemetryTime <
    TELEMETRY_INTERVAL_MS
  ) {
    return;
  }

  lastTelemetryTime = currentMillis;

  // ------------------------------------------------
  // 5. READ FOUR LDR SENSORS
  // ------------------------------------------------

  int raw_top = readAveragedADC(LDR_TOP_PIN);
  int raw_bottom = readAveragedADC(LDR_BOTTOM_PIN);
  int raw_left = readAveragedADC(LDR_LEFT_PIN);
  int raw_right = readAveragedADC(LDR_RIGHT_PIN);

  int top_ldr = constrain(
    raw_top + ldrOffsetTop, 0, 4095
  );

  int bottom_ldr = constrain(
    raw_bottom + ldrOffsetBottom, 0, 4095
  );

  int left_ldr = constrain(
    raw_left + ldrOffsetLeft, 0, 4095
  );

  int right_ldr = constrain(
    raw_right + ldrOffsetRight, 0, 4095
  );

  bool ldr_ok =
    raw_top >= 0 && raw_top <= 4095 &&
    raw_bottom >= 0 && raw_bottom <= 4095 &&
    raw_left >= 0 && raw_left <= 4095 &&
    raw_right >= 0 && raw_right <= 4095 &&
    (top_ldr + bottom_ldr +
     left_ldr + right_ldr) > 0;

  // DIFFERENTIAL ERROR

  int horizontal_error = right_ldr - left_ldr;
  int vertical_error = top_ldr - bottom_ldr;

  // NORMALIZED ERROR

  float horiz_sum = (float)(right_ldr + left_ldr);
  float vert_sum = (float)(top_ldr + bottom_ldr);

  float horizontal_norm =
    horiz_sum > 0.0f
    ? (float)horizontal_error / horiz_sum
    : 0.0f;

  float vertical_norm =
    vert_sum > 0.0f
    ? (float)vertical_error / vert_sum
    : 0.0f;

  // HORIZONTAL DIRECTION

  const char* horiz_dir = "CENTER";

  if (horizontal_error > deadzoneError) {
    horiz_dir = "RIGHT";
  }
  else if (horizontal_error < -deadzoneError) {
    horiz_dir = "LEFT";
  }

  // VERTICAL DIRECTION

  const char* vert_dir = "CENTER";

  if (vertical_error > deadzoneError) {
    vert_dir = "TOP";
  }
  else if (vertical_error < -deadzoneError) {
    vert_dir = "BOTTOM";
  }

  // ------------------------------------------------
  // 6. READ BH1750 LUX
  // ------------------------------------------------

  bool bh1750_ok = false;
  float lux = NAN;

  if (has_bh1750) {

    if (bh1750.hasValue()) {

      float measuredLux = bh1750.getLux();

      bh1750.start();

      if (
        !isnan(measuredLux) &&
        measuredLux >= 0.0f
      ) {

        lastValidLux = measuredLux;
        lastBh1750ValidMs = currentMillis;
      }
    }

    if (
      !isnan(lastValidLux) &&
      currentMillis - lastBh1750ValidMs <= 3000UL
    ) {

      lux = lastValidLux;
      bh1750_ok = true;
    }
  }

  const char* light_status = "SENSOR_ERR";

  if (bh1750_ok) {

    light_status =
      (lux >= LUX_LOW_THRESHOLD)
      ? "HIGH"
      : "LOW";
  }

  // ------------------------------------------------
  // 7. READ DHT22 EVERY 2 SECONDS
  // ------------------------------------------------

  if (
    currentMillis - lastDhtReadMs >=
    DHT_INTERVAL_MS
  ) {

    lastDhtReadMs = currentMillis;

    float newTemperature = dht.readTemperature();
    float newHumidity = dht.readHumidity();

    dht22_ok =
      !isnan(newTemperature) &&
      !isnan(newHumidity) &&
      newTemperature > -40.0f &&
      newTemperature < 85.0f &&
      newHumidity >= 0.0f &&
      newHumidity <= 100.0f;

    if (dht22_ok) {

      temperature = newTemperature;
      humidity = newHumidity;

    } else {

      temperature = NAN;
      humidity = NAN;
    }
  }

  // ------------------------------------------------
  // 8. ORIGINAL LUX-BASED VOLTAGE CURRENT POWER LOGIC
  // ------------------------------------------------

  float voltage_v = NAN;
  float current_a = NAN;
  float power_w = NAN;

  if (bh1750_ok) {

    calculateLuxPower(
      lux,
      voltage_v,
      current_a,
      power_w
    );
  }

  bool power_estimate_ok =
    bh1750_ok &&
    !isnan(voltage_v) &&
    !isnan(current_a) &&
    !isnan(power_w);

  // ------------------------------------------------
  // 9. SENSOR ERROR REPORTING
  // ------------------------------------------------

  if (
    currentMillis - lastSensorErrorTime >=
    SENSOR_ERR_INTERVAL_MS
  ) {

    if (!ldr_ok || !bh1750_ok || !dht22_ok) {

      lastSensorErrorTime = currentMillis;

      if (!ldr_ok) {
        Serial.println("ERR,SENSOR,LDR_INVALID");
      }

      if (!bh1750_ok) {
        Serial.println("ERR,SENSOR,BH1750_UNAVAILABLE");
      }

      if (!dht22_ok) {
        Serial.println("ERR,SENSOR,DHT22_UNAVAILABLE");
      }
    }
  }

  // ------------------------------------------------
  // 10. SEND 24-FIELD CSV TELEMETRY
  // ------------------------------------------------

  Serial.print(currentMillis);
  Serial.print(",");

  Serial.print(top_ldr);
  Serial.print(",");

  Serial.print(bottom_ldr);
  Serial.print(",");

  Serial.print(left_ldr);
  Serial.print(",");

  Serial.print(right_ldr);
  Serial.print(",");

  Serial.print(horizontal_error);
  Serial.print(",");

  Serial.print(vertical_error);
  Serial.print(",");

  Serial.print(horizontal_norm, 4);
  Serial.print(",");

  Serial.print(vertical_norm, 4);
  Serial.print(",");

  if (bh1750_ok) {
    Serial.print(lux, 2);
  } else {
    Serial.print("NAN");
  }

  Serial.print(",");

  Serial.print(light_status);
  Serial.print(",");

  Serial.print(horiz_dir);
  Serial.print(",");

  Serial.print(vert_dir);
  Serial.print(",");

  if (dht22_ok) {
    Serial.print(temperature, 1);
  } else {
    Serial.print("NAN");
  }

  Serial.print(",");

  if (dht22_ok) {
    Serial.print(humidity, 1);
  } else {
    Serial.print("NAN");
  }

  Serial.print(",");

  if (power_estimate_ok) {
    Serial.print(voltage_v, 2);
  } else {
    Serial.print("NAN");
  }

  Serial.print(",");

  if (power_estimate_ok) {
    Serial.print(current_a, 3);
  } else {
    Serial.print("NAN");
  }

  Serial.print(",");

  if (power_estimate_ok) {
    Serial.print(power_w, 2);
  } else {
    Serial.print("NAN");
  }

  Serial.print(",");

  Serial.print(currentAzimuthCommand);
  Serial.print(",");

  Serial.print(currentElevationAngle);
  Serial.print(",");

  Serial.print(ldr_ok ? 1 : 0);
  Serial.print(",");

  Serial.print(bh1750_ok ? 1 : 0);
  Serial.print(",");

  // Field 23: POWER_ESTIMATE_OK
  Serial.print(power_estimate_ok ? 1 : 0);
  Serial.print(",");

  // Field 24: DHT22_OK
  Serial.println(dht22_ok ? 1 : 0);
}

// ================================================================
// ORIGINAL LUX-BASED POWER CALCULATION
// ================================================================

void calculateLuxPower(
  float lux,
  float &voltage,
  float &current,
  float &power
) {

  voltage = 0.0f;
  current = 0.0f;
  power = 0.0f;

  if (isnan(lux) || lux < 0.0f) {

    voltage = NAN;
    current = NAN;
    power = NAN;
    return;
  }

  // ORIGINAL RANGE 1: 0 - 500 LUX

  if (lux <= 500.0f) {

    float r = (lux > 0)
      ? lux / 500.0f
      : 0.0f;

    voltage = r * 10.0f;
    current = r * 0.05f;
    power = r * 0.5f;
  }

  // ORIGINAL RANGE 2: 500 - 2000 LUX

  else if (lux <= 2000.0f) {

    float r = (lux - 500.0f) / 1500.0f;

    voltage = 8.0f + r * 10.0f;
    current = 0.02f + r * 0.13f;
    power = 0.2f + r * 1.8f;
  }

  // ORIGINAL RANGE 3: 2000 - 10000 LUX

  else if (lux <= 10000.0f) {

    float r = (lux - 2000.0f) / 8000.0f;

    voltage = 12.0f + r * 10.0f;
    current = 0.05f + r * 0.35f;
    power = 0.6f + r * 7.4f;
  }

  // ORIGINAL RANGE 4: 10000 - 30000 LUX

  else if (lux <= 30000.0f) {

    float r = (lux - 10000.0f) / 20000.0f;

    voltage = 18.0f + r * 6.0f;
    current = 0.1f + r * 0.7f;
    power = 2.0f + r * 13.0f;
  }

  // ORIGINAL RANGE 5: ABOVE 30000 LUX

  else {

    float r = (lux - 30000.0f) / 30000.0f;

    if (r > 1.0f) {
      r = 1.0f;
    }

    voltage = 20.0f + r * 5.0f;
    current = 0.2f + r * 1.0f;
    power = 4.0f + r * 21.0f;
  }
}

// ================================================================
// ADC AVERAGING
// ================================================================

int readAveragedADC(int pin) {

  long sum = 0;

  for (int i = 0; i < ADC_SAMPLES; i++) {

    sum += analogRead(pin);
  }

  return (int)(sum / ADC_SAMPLES);
}

// ================================================================
// AZIMUTH MOTOR (POSITIONAL HOLD - NEVER SNAPS BACK)
// ================================================================

void stepAzimuth(int delta) {

  int target = constrain(
    currentAzimuthAngle + delta,
    azimuthMinDeg,
    azimuthMaxDeg
  );

  if (target != currentAzimuthAngle) {

    int stepDir =
      (target > currentAzimuthAngle) ? 1 : -1;

    while (currentAzimuthAngle != target) {

      currentAzimuthAngle += stepDir;

      servoAzimuth.write(currentAzimuthAngle);

      delay(15);
    }

  } else {

    servoAzimuth.write(currentAzimuthAngle);
  }

  currentAzimuthCommand = map(currentAzimuthAngle, 0, 180, 500, 2500);
  isMotorWatchdogArmed = true;
}

void startAzimuthMove(int direction) {
  // -1 = LEFT, +1 = RIGHT
  stepAzimuth(direction < 0 ? -azimuthStepDeg : azimuthStepDeg);
}

// ================================================================
// STOP AZIMUTH (HOLDS CURRENT ROTATED POSITION)
// ================================================================

void stopAzimuthMotor() {

  servoAzimuth.write(currentAzimuthAngle);
  currentAzimuthCommand = map(currentAzimuthAngle, 0, 180, 500, 2500);

  azPulseActive = false;
  isMotorWatchdogArmed = false;
}

// ================================================================
// ELEVATION MOTOR
// ================================================================

void stepElevation(int delta) {

  int target = constrain(
    currentElevationAngle + delta,
    elevationMinDeg,
    elevationMaxDeg
  );

  if (target != currentElevationAngle) {

    int stepDir =
      (target > currentElevationAngle) ? 1 : -1;

    while (currentElevationAngle != target) {

      currentElevationAngle += stepDir;

      servoElevation.write(currentElevationAngle);

      delay(15);
    }

  } else {

    servoElevation.write(currentElevationAngle);
  }

  isMotorWatchdogArmed = true;
}

// ================================================================
// STOP ALL MOTORS
// ================================================================

void stopAllMotors() {

  stopAzimuthMotor();

  servoElevation.write(currentElevationAngle);

  isMotorWatchdogArmed = false;
}

// ================================================================
// SERIAL COMMAND HANDLER
// ================================================================

void processSerialCommand(const String& cmd) {

  if (!cmd.startsWith("CMD,")) {
    return;
  }

  lastMotorCommandTime = millis();

  // PING

  if (cmd == "CMD,PING") {

    isMotorWatchdogArmed = true;

    Serial.println("ACK,PING");
    return;
  }

  // STOP ALL

  if (cmd == "CMD,MOTOR,STOP") {

    stopAllMotors();

    Serial.println("ACK,MOTOR,STOP");
    return;
  }

  // AZIMUTH LEFT (supports CMD,AZ,LEFT or CMD,AZ,LEFT,<deg>)

  if (cmd == "CMD,AZ,LEFT" || cmd.startsWith("CMD,AZ,LEFT,")) {

    int stepAmt = azimuthStepDeg;
    if (cmd.startsWith("CMD,AZ,LEFT,")) {
      long v = cmd.substring(12).toInt();
      if (v > 0 && v <= 45) stepAmt = (int)v;
    }
    stepAzimuth(-stepAmt);

    Serial.println("ACK,AZ,LEFT");
    return;
  }

  // AZIMUTH RIGHT (supports CMD,AZ,RIGHT or CMD,AZ,RIGHT,<deg>)

  if (cmd == "CMD,AZ,RIGHT" || cmd.startsWith("CMD,AZ,RIGHT,")) {

    int stepAmt = azimuthStepDeg;
    if (cmd.startsWith("CMD,AZ,RIGHT,")) {
      long v = cmd.substring(13).toInt();
      if (v > 0 && v <= 45) stepAmt = (int)v;
    }
    stepAzimuth(stepAmt);

    Serial.println("ACK,AZ,RIGHT");
    return;
  }

  // AZIMUTH ANGLE (CMD,AZ,ANGLE,<deg>)

  if (cmd.startsWith("CMD,AZ,ANGLE,")) {

    int targetAngle = constrain(cmd.substring(13).toInt(), azimuthMinDeg, azimuthMaxDeg);
    stepAzimuth(targetAngle - currentAzimuthAngle);
    Serial.print("ACK,AZ,ANGLE,");
    Serial.println(currentAzimuthAngle);
    return;
  }

  // AZIMUTH STOP

  if (cmd == "CMD,AZ,STOP") {

    stopAzimuthMotor();

    Serial.println("ACK,AZ,STOP");
    return;
  }

  // ELEVATION UP (supports CMD,EL,UP or CMD,EL,UP,<deg>)

  if (cmd == "CMD,EL,UP" || cmd.startsWith("CMD,EL,UP,")) {

    int stepAmt = cmd.startsWith("CMD,EL,UP,")
      ? constrain(cmd.substring(10).toInt(), 1, 30)
      : elevationStepDeg;
    stepElevation(stepAmt);

    Serial.println("ACK,EL,UP");
    return;
  }

  // ELEVATION DOWN (supports CMD,EL,DOWN or CMD,EL,DOWN,<deg>)

  if (cmd == "CMD,EL,DOWN" || cmd.startsWith("CMD,EL,DOWN,")) {

    int stepAmt = cmd.startsWith("CMD,EL,DOWN,")
      ? constrain(cmd.substring(12).toInt(), 1, 30)
      : elevationStepDeg;
    stepElevation(-stepAmt);

    Serial.println("ACK,EL,DOWN");
    return;
  }

  // ELEVATION STOP

  if (cmd == "CMD,EL,STOP") {

    servoElevation.write(currentElevationAngle);

    Serial.println("ACK,EL,STOP");
    return;
  }

  // ELEVATION ANGLE

  if (cmd.startsWith("CMD,EL,ANGLE,")) {

    int targetAngle = cmd.substring(13).toInt();

    if (
      targetAngle >= elevationMinDeg &&
      targetAngle <= elevationMaxDeg
    ) {

      stepElevation(
        targetAngle - currentElevationAngle
      );

      Serial.print("ACK,EL,ANGLE,");
      Serial.println(currentElevationAngle);

    } else {

      Serial.println("ERR,EL_OUT_OF_BOUNDS");
    }

    return;
  }

  // SIMULTANEOUS AXIS COMMAND
  // CMD,MOVE,LEFT,UP
  // CMD,MOVE,RIGHT,DOWN
  // CMD,MOVE,STOP,HOLD

  if (cmd.startsWith("CMD,MOVE,")) {

    int firstComma = cmd.indexOf(',', 9);

    if (firstComma < 0) {

      Serial.println("ERR,BAD_MOVE_FORMAT");
      return;
    }

    String azOp = cmd.substring(9, firstComma);
    String elOp = cmd.substring(firstComma + 1);

    if (azOp == "LEFT") {

      startAzimuthMove(-1);

    } else if (azOp == "RIGHT") {

      startAzimuthMove(1);

    } else if (azOp == "STOP") {

      stopAzimuthMotor();

    } else {

      Serial.println("ERR,BAD_AZ_OP");
      return;
    }

    if (elOp == "UP") {

      stepElevation(elevationStepDeg);

    } else if (elOp == "DOWN") {

      stepElevation(-elevationStepDeg);

    } else if (elOp == "HOLD" || elOp == "STOP") {

      servoElevation.write(currentElevationAngle);

    } else {

      Serial.println("ERR,BAD_EL_OP");
      return;
    }

    isMotorWatchdogArmed = true;

    Serial.print("ACK,MOVE,");
    Serial.print(azOp);
    Serial.print(",");
    Serial.println(elOp);

    return;
  }

  // ==============================================================
  // RUNTIME CONFIGURATION
  // ==============================================================

  if (cmd.startsWith("CMD,CFG,")) {

    String rest = cmd.substring(8);

    int commaIdx = rest.indexOf(',');

    if (commaIdx < 0) {

      Serial.println("ERR,BAD_CFG_FORMAT");
      return;
    }

    String key = rest.substring(0, commaIdx);
    String val = rest.substring(commaIdx + 1);

    // AZIMUTH NEUTRAL

    if (key == "AZ_NEUTRAL") {

      azNeutralUs = constrain(
        val.toInt(), 1300, 1700
      );

      if (!azPulseActive) {
        stopAzimuthMotor();
      }

      Serial.print("ACK,CFG,AZ_NEUTRAL,");
      Serial.println(azNeutralUs);
    }

    // AZIMUTH SPEED

    else if (key == "AZ_SPEED") {

      azSpeedUs = constrain(
        val.toInt(), 10, 500
      );

      Serial.print("ACK,CFG,AZ_SPEED,");
      Serial.println(azSpeedUs);
    }

    // AZIMUTH PULSE DURATION

    else if (key == "AZ_PULSE") {

      azPulseDurationMs = (unsigned long)
        constrain(val.toInt(), 0, 2000);

      Serial.print("ACK,CFG,AZ_PULSE,");
      Serial.println(azPulseDurationMs);
    }

    // ELEVATION STEP

    else if (key == "EL_STEP") {

      elevationStepDeg = constrain(
        val.toInt(), 1, 15
      );

      Serial.print("ACK,CFG,EL_STEP,");
      Serial.println(elevationStepDeg);
    }

    // LDR DEADZONE

    else if (key == "DEADZONE") {

      deadzoneError = constrain(
        val.toInt(), 5, 500
      );

      Serial.print("ACK,CFG,DEADZONE,");
      Serial.println(deadzoneError);
    }

    // ELEVATION LIMITS

    else if (key == "EL_LIMITS") {

      int c2 = val.indexOf(',');

      if (c2 > 0) {

        int mn = constrain(
          val.substring(0, c2).toInt(), 0, 89
        );

        int mx = constrain(
          val.substring(c2 + 1).toInt(), 91, 180
        );

        if (mn < mx) {

          elevationMinDeg = mn;
          elevationMaxDeg = mx;

          currentElevationAngle = constrain(
            currentElevationAngle,
            elevationMinDeg,
            elevationMaxDeg
          );

          servoElevation.write(currentElevationAngle);

          Serial.print("ACK,CFG,EL_LIMITS,");
          Serial.print(elevationMinDeg);
          Serial.print(",");
          Serial.println(elevationMaxDeg);

        } else {

          Serial.println("ERR,BAD_EL_LIMITS");
        }
      }
    }

    // LDR OFFSETS

    else if (key == "LDR_OFFSETS") {

      int c1 = val.indexOf(',');
      int c2 = val.indexOf(',', c1 + 1);
      int c3 = val.indexOf(',', c2 + 1);

      if (c1 > 0 && c2 > c1 && c3 > c2) {

        ldrOffsetTop = constrain(
          val.substring(0, c1).toInt(),
          -1000, 1000
        );

        ldrOffsetBottom = constrain(
          val.substring(c1 + 1, c2).toInt(),
          -1000, 1000
        );

        ldrOffsetLeft = constrain(
          val.substring(c2 + 1, c3).toInt(),
          -1000, 1000
        );

        ldrOffsetRight = constrain(
          val.substring(c3 + 1).toInt(),
          -1000, 1000
        );

        Serial.println("ACK,CFG,LDR_OFFSETS");

      } else {

        Serial.println("ERR,BAD_LDR_OFFSETS");
      }
    }

    else {

      Serial.println("ERR,UNKNOWN_CFG_KEY");
    }

    return;
  }

  Serial.println("ERR,UNKNOWN_COMMAND");
}
