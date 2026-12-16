/*
 * SEISMOVISION — ESP32 Robotic Seismograph Prototype Firmware
 *
 * Sensors & Actuators:
 *  - L298N Motor Driver (2 DC geared motors)
 *  - Digital Tilt Sensor (0 = Normal, 1 = Tilt detected)
 *  - HC-SR04 Ultrasonic Distance Sensor (cm, or null on timeout)
 *  - Digital IR Obstacle Sensor (raw 0/1; polarity configured in dashboard)
 *  - Optional SG90 Servo Motor (enable via ENABLE_SERVO below)
 *
 * Serial Protocol (115200 baud, one JSON object per line):
 *  Telemetry (ESP32 -> Laptop):
 *    {"type":"telemetry","tilt_state":0,"distance_cm":45.6,"ir_state":0,"motor_status":"STOPPED","motor_direction":"NONE","servo_status":"DISABLED","uptime_ms":12000}
 *
 *  Commands (Laptop -> ESP32):
 *    {"type":"command","action":"FORWARD"}
 *    Supported: FORWARD, BACKWARD, LEFT, RIGHT, STOP, PROBE_UP, PROBE_DOWN
 *    Keepalive: {"type":"heartbeat"}
 *
 * Safety:
 *  - Independent communication watchdog (COMM_WATCHDOG_MS):
 *    If motors are RUNNING and no command or heartbeat arrives within 3500 ms,
 *    the ESP32 automatically stops both motors regardless of laptop state.
 */

#include <Arduino.h>

// ---------------------------------------------------------------------------
// Feature Flags (match your installed hardware)
// ---------------------------------------------------------------------------
#define ENABLE_SERVO   false  // Set to true if SG90 servo is connected to PIN_SERVO
#define USE_L298N_PWM  false  // Set to true only if ENA/ENB jumpers are removed

// ---------------------------------------------------------------------------
// ESP32 DevKit V1 Pin Mapping
// ---------------------------------------------------------------------------
static const int PIN_IN1 = 26;
static const int PIN_IN2 = 27;
static const int PIN_IN3 = 14;
static const int PIN_IN4 = 13;

// Optional PWM pins if USE_L298N_PWM is true (ensure no conflict with other sensors)
static const int PIN_ENA = 25;
static const int PIN_ENB = 4;

static const int PIN_TILT = 32;  // Digital tilt sensor DO
static const int PIN_TRIG = 23;  // HC-SR04 TRIG
static const int PIN_ECHO = 18;  // HC-SR04 ECHO (use 5V->3.3V voltage divider!)
static const int PIN_IR   = 33;  // IR sensor DO (raw digital output)
static const int PIN_SERVO = 19; // Optional SG90 servo signal

// ---------------------------------------------------------------------------
// Timing & Calibration Constants
// ---------------------------------------------------------------------------
static const unsigned long SERIAL_BAUD_RATE      = 115200;
static const unsigned long TELEMETRY_INTERVAL_MS = 250;     // Configurable interval (4 Hz)
static const unsigned long TILT_DEBOUNCE_MS      = 30;
static const unsigned long COMM_WATCHDOG_MS      = 3500;    // Independent motor stop timeout
static const unsigned long ECHO_TIMEOUT_US       = 25000UL; // ~430 cm max range

// Set to false if your tilt sensor outputs HIGH when tilted
static const bool TILT_ACTIVE_LOW = true;

// SG90 angles (used when ENABLE_SERVO == true)
static const int SERVO_ANGLE_RAISED  = 25;
static const int SERVO_ANGLE_LOWERED = 110;

// PWM settings
static const uint8_t MOTOR_PWM_SPEED = 190;
static const int CH_ENA   = 0;
static const int CH_ENB   = 1;
static const int CH_SERVO = 2;

// ---------------------------------------------------------------------------
// State Variables
// ---------------------------------------------------------------------------
static String motorStatus    = "STOPPED";
static String motorDirection = "NONE";
static String servoStatus    = ENABLE_SERVO ? "RAISED" : "DISABLED";

static int rawTiltLast            = 0;
static int tiltState              = 0;
static unsigned long lastTiltEdge = 0;

static unsigned long lastTelemetryMs   = 0;
static unsigned long lastLaptopMsgMs   = 0;

static char serialBuf[256];
static size_t serialBufIdx = 0;

// ---------------------------------------------------------------------------
// Hardware Helpers (ESP32 Arduino Core 2.x & 3.x compatible)
// ---------------------------------------------------------------------------
void setupPwmPin(int pin, int channel, int freqHz, int resBits) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  ledcAttach(pin, freqHz, resBits);
#else
  ledcSetup(channel, freqHz, resBits);
  ledcAttachPin(pin, channel);
#endif
}

void writePwmPin(int pin, int channel, uint32_t duty) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  ledcWrite(pin, duty);
#else
  ledcWrite(channel, duty);
#endif
}

void setServoAngle(int angleDeg) {
#if ENABLE_SERVO
  int clamped = constrain(angleDeg, 0, 180);
  uint32_t pulseUs = map(clamped, 0, 180, 500, 2400);
  uint32_t maxDuty = (1UL << 16) - 1;
  uint32_t duty    = (uint32_t)(((uint64_t)pulseUs * maxDuty) / 20000ULL);
  writePwmPin(PIN_SERVO, CH_SERVO, duty);
#else
  (void)angleDeg;
#endif
}

void applyMotorOutputs(bool in1, bool in2, bool in3, bool in4, uint8_t pwm) {
  digitalWrite(PIN_IN1, in1 ? HIGH : LOW);
  digitalWrite(PIN_IN2, in2 ? HIGH : LOW);
  digitalWrite(PIN_IN3, in3 ? HIGH : LOW);
  digitalWrite(PIN_IN4, in4 ? HIGH : LOW);
#if USE_L298N_PWM
  writePwmPin(PIN_ENA, CH_ENA, pwm);
  writePwmPin(PIN_ENB, CH_ENB, pwm);
#else
  (void)pwm;
#endif
}

void stopMotors() {
  applyMotorOutputs(false, false, false, false, 0);
  motorStatus    = "STOPPED";
  motorDirection = "NONE";
}

void moveForward() {
  applyMotorOutputs(true, false, true, false, MOTOR_PWM_SPEED);
  motorStatus    = "RUNNING";
  motorDirection = "FORWARD";
}

void moveBackward() {
  applyMotorOutputs(false, true, false, true, MOTOR_PWM_SPEED);
  motorStatus    = "RUNNING";
  motorDirection = "BACKWARD";
}

void turnLeft() {
  applyMotorOutputs(false, true, true, false, MOTOR_PWM_SPEED);
  motorStatus    = "RUNNING";
  motorDirection = "LEFT";
}

void turnRight() {
  applyMotorOutputs(true, false, false, true, MOTOR_PWM_SPEED);
  motorStatus    = "RUNNING";
  motorDirection = "RIGHT";
}

// Returns distance in cm, or -1.0 if sensor timed out / disconnected
float readUltrasonicCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  unsigned long duration = pulseIn(PIN_ECHO, HIGH, ECHO_TIMEOUT_US);
  if (duration == 0) {
    return -1.0f;
  }
  float cm = (duration * 0.0343f) / 2.0f;
  if (cm < 0.5f || cm > 450.0f) {
    return -1.0f;
  }
  return cm;
}

int readRawTilt() {
  int val = digitalRead(PIN_TILT);
  if (TILT_ACTIVE_LOW) {
    return (val == LOW) ? 1 : 0;
  }
  return (val == HIGH) ? 1 : 0;
}

void updateTiltSensor() {
  int raw = readRawTilt();
  unsigned long now = millis();
  if (raw != rawTiltLast) {
    lastTiltEdge = now;
    rawTiltLast = raw;
  }
  if ((now - lastTiltEdge) >= TILT_DEBOUNCE_MS && raw != tiltState) {
    tiltState = raw;
  }
}

// ---------------------------------------------------------------------------
// JSON Serialization & Command Parsing
// ---------------------------------------------------------------------------
void sendTelemetry() {
  float distCm = readUltrasonicCm();
  int irState  = digitalRead(PIN_IR) == HIGH ? 1 : 0;

  Serial.print("{\"type\":\"telemetry\",");
  Serial.print("\"tilt_state\":");
  Serial.print(tiltState);
  Serial.print(",\"distance_cm\":");
  if (distCm < 0.0f) {
    Serial.print("null");
  } else {
    Serial.print(distCm, 1);
  }
  Serial.print(",\"ir_state\":");
  Serial.print(irState);
  Serial.print(",\"motor_status\":\"");
  Serial.print(motorStatus);
  Serial.print("\",\"motor_direction\":\"");
  Serial.print(motorDirection);
  Serial.print("\",\"servo_status\":\"");
  Serial.print(servoStatus);
  Serial.print("\",\"uptime_ms\":");
  Serial.print(millis());
  Serial.println("}");
}

void sendAck(const String& action) {
  Serial.print("{\"type\":\"ack\",\"action\":\"");
  Serial.print(action);
  Serial.println("\",\"status\":\"OK\"}");
}

void sendError(const String& msg) {
  Serial.print("{\"type\":\"error\",\"message\":\"");
  Serial.print(msg);
  Serial.println("\"}");
}

bool extractJsonField(const String& json, const String& key, String& outVal) {
  String pat = "\"" + key + "\"";
  int keyIdx = json.indexOf(pat);
  if (keyIdx < 0) return false;
  int colonIdx = json.indexOf(':', keyIdx + pat.length());
  if (colonIdx < 0) return false;
  int q1 = json.indexOf('"', colonIdx + 1);
  if (q1 < 0) return false;
  int q2 = json.indexOf('"', q1 + 1);
  if (q2 < 0) return false;
  outVal = json.substring(q1 + 1, q2);
  outVal.trim();
  return true;
}

void handleSerialJson(const String& rawLine) {
  String line = rawLine;
  line.trim();
  if (line.length() == 0) return;

  if (!line.startsWith("{") || !line.endsWith("}")) {
    sendError("Malformed JSON object");
    return;
  }

  String msgType;
  if (!extractJsonField(line, "type", msgType)) {
    sendError("Missing type field");
    return;
  }
  msgType.toLowerCase();

  // Any valid message resets independent communication watchdog
  lastLaptopMsgMs = millis();

  if (msgType == "heartbeat") {
    return;
  }

  if (msgType != "command") {
    sendError("Unsupported message type");
    return;
  }

  String action;
  if (!extractJsonField(line, "action", action)) {
    sendError("Missing action field");
    return;
  }
  action.toUpperCase();

  if (action == "FORWARD") {
    moveForward();
  } else if (action == "BACKWARD") {
    moveBackward();
  } else if (action == "LEFT") {
    turnLeft();
  } else if (action == "RIGHT") {
    turnRight();
  } else if (action == "STOP") {
    stopMotors();
  } else if (action == "PROBE_UP") {
#if ENABLE_SERVO
    setServoAngle(SERVO_ANGLE_RAISED);
    servoStatus = "RAISED";
#else
    sendError("Servo disabled in firmware");
    return;
#endif
  } else if (action == "PROBE_DOWN") {
#if ENABLE_SERVO
    setServoAngle(SERVO_ANGLE_LOWERED);
    servoStatus = "LOWERED";
#else
    sendError("Servo disabled in firmware");
    return;
#endif
  } else {
    sendError("Unknown command action");
    return;
  }

  sendAck(action);
  sendTelemetry();
  lastTelemetryMs = millis();
}

void pollSerial() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      serialBuf[serialBufIdx] = '\0';
      if (serialBufIdx > 0) {
        handleSerialJson(String(serialBuf));
      }
      serialBufIdx = 0;
    } else if (serialBufIdx < sizeof(serialBuf) - 1) {
      serialBuf[serialBufIdx++] = c;
    } else {
      serialBufIdx = 0;
      sendError("Serial command line overflow");
    }
  }
}

// ---------------------------------------------------------------------------
// Setup & Main Loop
// ---------------------------------------------------------------------------
void setup() {
  Serial.begin(SERIAL_BAUD_RATE);
  delay(100);

  pinMode(PIN_IN1, OUTPUT);
  pinMode(PIN_IN2, OUTPUT);
  pinMode(PIN_IN3, OUTPUT);
  pinMode(PIN_IN4, OUTPUT);

#if USE_L298N_PWM
  setupPwmPin(PIN_ENA, CH_ENA, 1000, 8);
  setupPwmPin(PIN_ENB, CH_ENB, 1000, 8);
#endif

#if ENABLE_SERVO
  setupPwmPin(PIN_SERVO, CH_SERVO, 50, 16);
  setServoAngle(SERVO_ANGLE_RAISED);
  servoStatus = "RAISED";
#else
  servoStatus = "DISABLED";
#endif

  pinMode(PIN_TILT, TILT_ACTIVE_LOW ? INPUT_PULLUP : INPUT);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_IR, INPUT);

  stopMotors();
  rawTiltLast     = readRawTilt();
  tiltState       = rawTiltLast;
  lastLaptopMsgMs = millis();

  sendTelemetry();
  lastTelemetryMs = millis();
}

void loop() {
  pollSerial();
  updateTiltSensor();

  unsigned long now = millis();

  // Independent ESP32 communication safety watchdog
  if (motorStatus == "RUNNING" && (now - lastLaptopMsgMs) >= COMM_WATCHDOG_MS) {
    stopMotors();
    sendError("Communication watchdog timeout: motors stopped");
    sendTelemetry();
    lastTelemetryMs = now;
  }

  if ((now - lastTelemetryMs) >= TELEMETRY_INTERVAL_MS) {
    sendTelemetry();
    lastTelemetryMs = now;
  }
}
