/*
 * SEISMOVISION — Arduino Uno Digital Tilt Sensor Test Sketch
 *
 * Purpose:
 *   Initial hardware verification of the digital tilt sensor on an Arduino Uno
 *   before migrating to the full ESP32 robot controller.
 *
 * Wiring (Arduino Uno):
 *   Tilt Sensor OUT/DO -> Digital Pin 2
 *   Tilt Sensor VCC    -> 5V (or 3.3V per module spec)
 *   Tilt Sensor GND    -> GND
 *
 * Serial Output (9600 baud):
 *   Emits JSON telemetry compatible with SEISMOVISION:
 *     {"type":"telemetry","tilt_state":0}
 *     {"type":"telemetry","tilt_state":1}
 */

#define TILT_PIN 2

// Set to false if your tilt module outputs LOW when tilted
const bool TILT_ACTIVE_HIGH = true;
const unsigned long DEBOUNCE_MS = 40;
const unsigned long SAMPLE_INTERVAL_MS = 200;

int lastRawReading = LOW;
int stableTiltState = 0;
unsigned long lastDebounceTime = 0;
unsigned long lastSendTime = 0;

int readNormalizedTilt() {
  int raw = digitalRead(TILT_PIN);
  if (TILT_ACTIVE_HIGH) {
    return (raw == HIGH) ? 1 : 0;
  }
  return (raw == LOW) ? 1 : 0;
}

void sendTiltTelemetry(int state) {
  Serial.print("{\"type\":\"telemetry\",\"tilt_state\":");
  Serial.print(state);
  Serial.println("}");
}

void setup() {
  Serial.begin(9600);
  pinMode(TILT_PIN, INPUT);

  lastRawReading = digitalRead(TILT_PIN);
  stableTiltState = readNormalizedTilt();
  sendTiltTelemetry(stableTiltState);
  lastSendTime = millis();
}

void loop() {
  int raw = digitalRead(TILT_PIN);
  unsigned long now = millis();

  if (raw != lastRawReading) {
    lastDebounceTime = now;
    lastRawReading = raw;
  }

  if ((now - lastDebounceTime) >= DEBOUNCE_MS) {
    int normalized = readNormalizedTilt();
    if (normalized != stableTiltState) {
      stableTiltState = normalized;
      sendTiltTelemetry(stableTiltState);
      lastSendTime = now;
    }
  }

  if ((now - lastSendTime) >= SAMPLE_INTERVAL_MS) {
    sendTiltTelemetry(stableTiltState);
    lastSendTime = now;
  }
}
