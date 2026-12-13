/*
 * SEISMOVISION — ESP32 Robotic Seismograph Prototype Firmware
 *
 * Hardware supported:
 *  - ESP32 development board (115200 baud USB Serial)
 *  - L298N Dual H-Bridge Motor Driver + 2 DC geared motors
 *  - Binary Tilt Sensor module (digital output)
 *  - SG90 Servo Motor (probe raise / lower mechanism)
 *
 * Protocol (one complete JSON object per line at 115200 baud):
 *  Incoming command:
 *    {"type":"command","action":"FORWARD"}
 *    Allowed actions: FORWARD, BACKWARD, LEFT, RIGHT, STOP, PROBE_UP, PROBE_DOWN
 *
 *  Outgoing telemetry (every 250 ms and on state transitions):
 *    {"type":"telemetry","motor_status":"STOPPED","direction":"NONE","tilt_detected":false,"servo_status":"RAISED","uptime_ms":12000}
 *
 *  Outgoing ack / error:
 *    {"type":"ack","action":"PROBE_DOWN","status":"OK"}
 *    {"type":"error","message":"Invalid command"}
 *
 * Zero external libraries required (uses native ESP32 LEDC 50Hz PWM for SG90).
 */

#include <Arduino.h>

// ---------------------------------------------------------------------------
// Pin Configuration (Safe ESP32 GPIOs, avoiding boot-strapping pins 0, 2, 12, 15)
// ---------------------------------------------------------------------------
static const int PIN_ENA = 25;  // Left motor PWM
static const int PIN_IN1 = 26;  // Left motor dir A
static const int PIN_IN2 = 27;  // Left motor dir B

static const int PIN_IN3 = 14;  // Right motor dir A
static const int PIN_IN4 = 33;  // Right motor dir B
static const int PIN_ENB = 32;  // Right motor PWM

static const int PIN_TILT_SENSOR = 18;  // Binary tilt sensor input
static const int PIN_SERVO       = 19;  // SG90 servo signal pin

// ---------------------------------------------------------------------------
// Hardware & Safety Tuning
// ---------------------------------------------------------------------------
static const unsigned long SERIAL_BAUD_RATE       = 115200;
static const unsigned long TELEMETRY_INTERVAL_MS  = 250;     // 4 Hz telemetry
static const unsigned long TILT_DEBOUNCE_MS       = 35;      // Debounce digital tilt pin
static const unsigned long MOTOR_SAFETY_TIMEOUT_MS = 15000;  // Stop motors if no command/refresh in 15s (0 = disabled)

// Adjust to false if your tilt sensor module outputs HIGH when tilted
static const bool TILT_ACTIVE_LOW = true;

// Motor speed (0..255). Adjust for balanced straight tracking.
static const uint8_t MOTOR_PWM_SPEED = 185;
static const uint8_t TURN_PWM_SPEED  = 165;

// SG90 servo angles (degrees) for probe mechanism
static const int SERVO_ANGLE_RAISED  = 25;
static const int SERVO_ANGLE_LOWERED = 110;

// LEDC PWM parameters
static const int MOTOR_PWM_FREQ_HZ   = 1000;
static const int MOTOR_PWM_RES_BITS  = 8;
static const int SERVO_PWM_FREQ_HZ   = 50;
static const int SERVO_PWM_RES_BITS  = 16;

// Legacy ESP32 Core 2.x LEDC channel assignments
static const int CH_ENA   = 0;
static const int CH_ENB   = 1;
static const int CH_SERVO = 2;

// ---------------------------------------------------------------------------
// Runtime State
// ---------------------------------------------------------------------------
static String motorStatus = "STOPPED";
static String direction   = "NONE";
static String servoStatus = "RAISED";

static bool rawTiltLast       = false;
static bool tiltDetected      = false;
static unsigned long lastTiltEdgeMs = 0;

static unsigned long lastTelemetryMs   = 0;
static unsigned long lastDriveCommandMs = 0;

static char serialBuffer[256];
static size_t serialBufferIdx = 0;

// ---------------------------------------------------------------------------
// Hardware Helpers (Core 2.x & 3.x compatible LEDC)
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
  int clamped = constrain(angleDeg, 0, 180);
  // SG90 standard pulse width: 500 us (0 deg) to 2400 us (180 deg) at 50 Hz (20,000 us period)
  uint32_t pulseUs = map(clamped, 0, 180, 500, 2400);
  uint32_t maxDuty = (1UL << SERVO_PWM_RES_BITS) - 1;
  uint32_t duty    = (uint32_t)(((uint64_t)pulseUs * maxDuty) / 20000ULL);
  writePwmPin(PIN_SERVO, CH_SERVO, duty);
}

void stopMotors() {
  digitalWrite(PIN_IN1, LOW);
  digitalWrite(PIN_IN2, LOW);
  digitalWrite(PIN_IN3, LOW);
  digitalWrite(PIN_IN4, LOW);
  writePwmPin(PIN_ENA, CH_ENA, 0);
  writePwmPin(PIN_ENB, CH_ENB, 0);
  motorStatus = "STOPPED";
  direction   = "NONE";
}

void moveForward() {
  digitalWrite(PIN_IN1, HIGH);
  digitalWrite(PIN_IN2, LOW);
  digitalWrite(PIN_IN3, HIGH);
  digitalWrite(PIN_IN4, LOW);
  writePwmPin(PIN_ENA, CH_ENA, MOTOR_PWM_SPEED);
  writePwmPin(PIN_ENB, CH_ENB, MOTOR_PWM_SPEED);
  motorStatus = "MOVING";
  direction   = "FORWARD";
  lastDriveCommandMs = millis();
}

void moveBackward() {
  digitalWrite(PIN_IN1, LOW);
  digitalWrite(PIN_IN2, HIGH);
  digitalWrite(PIN_IN3, LOW);
  digitalWrite(PIN_IN4, HIGH);
  writePwmPin(PIN_ENA, CH_ENA, MOTOR_PWM_SPEED);
  writePwmPin(PIN_ENB, CH_ENB, MOTOR_PWM_SPEED);
  motorStatus = "MOVING";
  direction   = "BACKWARD";
  lastDriveCommandMs = millis();
}

void turnLeft() {
  // Differential pivot left: left motor reverse, right motor forward
  digitalWrite(PIN_IN1, LOW);
  digitalWrite(PIN_IN2, HIGH);
  digitalWrite(PIN_IN3, HIGH);
  digitalWrite(PIN_IN4, LOW);
  writePwmPin(PIN_ENA, CH_ENA, TURN_PWM_SPEED);
  writePwmPin(PIN_ENB, CH_ENB, TURN_PWM_SPEED);
  motorStatus = "MOVING";
  direction   = "LEFT";
  lastDriveCommandMs = millis();
}

void turnRight() {
  // Differential pivot right: left motor forward, right motor reverse
  digitalWrite(PIN_IN1, HIGH);
  digitalWrite(PIN_IN2, LOW);
  digitalWrite(PIN_IN3, LOW);
  digitalWrite(PIN_IN4, HIGH);
  writePwmPin(PIN_ENA, CH_ENA, TURN_PWM_SPEED);
  writePwmPin(PIN_ENB, CH_ENB, TURN_PWM_SPEED);
  motorStatus = "MOVING";
  direction   = "RIGHT";
  lastDriveCommandMs = millis();
}

void raiseProbe() {
  setServoAngle(SERVO_ANGLE_RAISED);
  servoStatus = "RAISED";
}

void lowerProbe() {
  setServoAngle(SERVO_ANGLE_LOWERED);
  servoStatus = "LOWERED";
}

// ---------------------------------------------------------------------------
// Serial JSON Messaging
// ---------------------------------------------------------------------------
void sendTelemetry() {
  Serial.print("{\"type\":\"telemetry\",");
  Serial.print("\"motor_status\":\"");
  Serial.print(motorStatus);
  Serial.print("\",\"direction\":\"");
  Serial.print(direction);
  Serial.print("\",\"tilt_detected\":");
  Serial.print(tiltDetected ? "true" : "false");
  Serial.print(",\"servo_status\":\"");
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

void sendError(const String& message) {
  Serial.print("{\"type\":\"error\",\"message\":\"");
  Serial.print(message);
  Serial.println("\"}");
}

// Extracts a string field value from a flat JSON object: "key":"value"
bool extractJsonStringField(const String& json, const String& key, String& outValue) {
  String pattern = "\"" + key + "\"";
  int keyIdx = json.indexOf(pattern);
  if (keyIdx < 0) return false;

  int colonIdx = json.indexOf(':', keyIdx + pattern.length());
  if (colonIdx < 0) return false;

  int firstQuote = json.indexOf('"', colonIdx + 1);
  if (firstQuote < 0) return false;

  int secondQuote = json.indexOf('"', firstQuote + 1);
  if (secondQuote < 0) return false;

  outValue = json.substring(firstQuote + 1, secondQuote);
  outValue.trim();
  return true;
}

void handleJsonLine(const String& rawLine) {
  String line = rawLine;
  line.trim();
  if (line.length() == 0) return;

  if (!line.startsWith("{") || !line.endsWith("}")) {
    sendError("Malformed JSON object");
    return;
  }

  String msgType;
  if (!extractJsonStringField(line, "type", msgType)) {
    sendError("Missing type field");
    return;
  }
  msgType.toLowerCase();

  if (msgType != "command") {
    sendError("Unsupported message type");
    return;
  }

  String action;
  if (!extractJsonStringField(line, "action", action)) {
    sendError("Missing action field");
    return;
  }
  action.toUpperCase();

  // Strictly validate action before executing hardware actuation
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
    raiseProbe();
  } else if (action == "PROBE_DOWN") {
    lowerProbe();
  } else {
    sendError("Unknown command action");
    return;
  }

  sendAck(action);
  sendTelemetry();
  lastTelemetryMs = millis();
}

void pollSerialCommands() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;

    if (c == '\n') {
      serialBuffer[serialBufferIdx] = '\0';
      if (serialBufferIdx > 0) {
        handleJsonLine(String(serialBuffer));
      }
      serialBufferIdx = 0;
    } else if (serialBufferIdx < sizeof(serialBuffer) - 1) {
      serialBuffer[serialBufferIdx++] = c;
    } else {
      // Line exceeded buffer limit; discard and notify
      serialBufferIdx = 0;
      sendError("Command line overflow");
    }
  }
}

void updateTiltSensor() {
  bool raw = (digitalRead(PIN_TILT_SENSOR) == (TILT_ACTIVE_LOW ? LOW : HIGH));
  unsigned long now = millis();

  if (raw != rawTiltLast) {
    lastTiltEdgeMs = now;
    rawTiltLast = raw;
  }

  if ((now - lastTiltEdgeMs) >= TILT_DEBOUNCE_MS && raw != tiltDetected) {
    tiltDetected = raw;
    sendTelemetry();
    lastTelemetryMs = now;
  }
}

// ---------------------------------------------------------------------------
// Arduino Setup & Loop
// ---------------------------------------------------------------------------
void setup() {
  Serial.begin(SERIAL_BAUD_RATE);
  delay(100);

  pinMode(PIN_IN1, OUTPUT);
  pinMode(PIN_IN2, OUTPUT);
  pinMode(PIN_IN3, OUTPUT);
  pinMode(PIN_IN4, OUTPUT);

  setupPwmPin(PIN_ENA, CH_ENA, MOTOR_PWM_FREQ_HZ, MOTOR_PWM_RES_BITS);
  setupPwmPin(PIN_ENB, CH_ENB, MOTOR_PWM_FREQ_HZ, MOTOR_PWM_RES_BITS);
  setupPwmPin(PIN_SERVO, CH_SERVO, SERVO_PWM_FREQ_HZ, SERVO_PWM_RES_BITS);

  pinMode(PIN_TILT_SENSOR, TILT_ACTIVE_LOW ? INPUT_PULLUP : INPUT);

  stopMotors();
  raiseProbe();

  rawTiltLast = (digitalRead(PIN_TILT_SENSOR) == (TILT_ACTIVE_LOW ? LOW : HIGH));
  tiltDetected = rawTiltLast;

  sendTelemetry();
  lastTelemetryMs = millis();
}

void loop() {
  pollSerialCommands();
  updateTiltSensor();

  unsigned long now = millis();

  // Safety timeout: halt motors if driving continuously past safety threshold
  if (MOTOR_SAFETY_TIMEOUT_MS > 0 && motorStatus == "MOVING") {
    if ((now - lastDriveCommandMs) >= MOTOR_SAFETY_TIMEOUT_MS) {
      stopMotors();
      sendTelemetry();
      lastTelemetryMs = now;
    }
  }

  if ((now - lastTelemetryMs) >= TELEMETRY_INTERVAL_MS) {
    sendTelemetry();
    lastTelemetryMs = now;
  }
}
