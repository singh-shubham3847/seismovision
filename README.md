# SEISMOVISION — ESP32 Robotic Seismograph Prototype Dashboard

SEISMOVISION is a local Windows 10 desktop-friendly Streamlit web dashboard for controlling and monitoring an **ESP32-based Robotic Seismograph Car prototype** over USB Serial (`115200` baud).

> **Scientific Scope Notice:** This educational robotics MVP monitors a **binary tilt/event sensor** (`DETECTED` / `CLEAR`), DC motor movement via an L298N driver, an SG90 servo probe, and manual `5 × 5` (`A1–E5`) grid selection. It does **not** include an accelerometer and does not compute acceleration, vibration amplitude, frequency, RMS, or earthquake predictions.

## Hardware Supported

- ESP32 development board
- L298N dual H-bridge motor driver + 2 DC geared motors
- Two-wheel robotic chassis with caster wheel
- Binary tilt sensor module
- SG90 micro servo motor (probe raise/lower)
- External battery supply

### Default ESP32 Pinout (`esp32/firmware.ino`)

| Component | Signal | ESP32 GPIO |
|---|---|---|
| L298N Left Motor | `ENA` (PWM) / `IN1` / `IN2` | `25` / `26` / `27` |
| L298N Right Motor | `ENB` (PWM) / `IN3` / `IN4` | `32` / `14` / `33` |
| Tilt Sensor Module | Digital Out | `18` (`INPUT_PULLUP`, active-low configurable) |
| SG90 Servo Motor | PWM Signal (50 Hz) | `19` |

## Project Structure

```text
seismovision/
├── app.py                     # Main Streamlit dashboard application
├── config.py                  # Constants, serial settings, valid commands, grid coords
├── requirements.txt           # Python dependencies
├── README.md
├── .streamlit/
│   └── config.toml            # Dark industrial theme configuration
├── hardware/
│   ├── __init__.py
│   ├── protocol.py            # Single-line JSON command builder & telemetry validator
│   └── serial_manager.py      # Thread-safe PySerial manager, auto-reconnect, timeout & safe stop
├── components/
│   ├── __init__.py
│   ├── robot_control.py       # Panels B & E: Movement/STOP, keyboard shortcuts, SG90 probe
│   ├── sensor_monitor.py      # Panel C: Binary tilt status & Plotly event timeline
│   ├── grid_tracker.py        # Panel D: Manual 5x5 grid selector (A1..E5)
│   └── event_log.py           # Panels F & G: Filterable log table & CSV export
├── data/
│   └── sessions/              # Saved session CSV exports
├── esp32/
│   └── firmware.ino           # Arduino sketch for ESP32 (no external libraries required)
└── tests/
    └── test_seismovision.py   # Automated unit & integration tests
```

## Setup & Run (Windows 10)

1. **Flash the ESP32**
   - Open `esp32/firmware.ino` in Arduino IDE.
   - Select your ESP32 board and COM port, then upload.
   - Verify pin numbers match your wiring (`TILT_ACTIVE_LOW` can be toggled in `firmware.ino` if your sensor outputs `HIGH` on tilt).

2. **Create / Activate Virtual Environment & Install Dependencies**
   ```powershell
   cd seismovision
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. **Launch SEISMOVISION**
   ```powershell
   streamlit run app.py
   ```
   Open `http://localhost:8501` in your browser.

4. **Preview Without Hardware (Optional)**
   - Toggle **Demo Mode** in the top bar to preview the dashboard with explicitly labelled `[DEMO]` sample data.

## Serial JSON Protocol (`115200` baud, newline-delimited)

**ESP32 → Laptop (Telemetry):**
```json
{"type":"telemetry","motor_status":"STOPPED","direction":"NONE","tilt_detected":false,"servo_status":"RAISED","uptime_ms":12000}
```

**Laptop → ESP32 (Commands):**
```json
{"type":"command","action":"FORWARD"}
```
Supported actions: `FORWARD`, `BACKWARD`, `LEFT`, `RIGHT`, `STOP`, `PROBE_UP`, `PROBE_DOWN`.

## Running Tests

```powershell
pytest -v
```
