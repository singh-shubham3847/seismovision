# SEISMOVISION — Advanced Robotic Seismic Monitoring & Control Dashboard

**SEISMOVISION** is a local Windows 10 desktop-friendly monitoring and control dashboard built with **Python**, **Streamlit**, **PySerial**, **Pandas**, and **Plotly** for an **ESP32-based robotic prototype**.

> **Scientific Scope Notice:** This prototype uses a **digital tilt sensor** (`0` = Normal, `1` = Tilt detected), an **HC-SR04 ultrasonic sensor**, and an **IR obstacle sensor**. It does **not** include an ADXL345 or other accelerometer and does **not** measure acceleration, vibration amplitude, seismic magnitude, underground maps, or predict earthquakes.

---

## Features & Dashboard Pages

1. **MAIN DASHBOARD** — System header, live sensor status cards (Tilt, Ultrasonic, IR, Motor, optional Servo), and system overview.
2. **TILT ANALYSIS** — Large `NORMAL` / `TILT DETECTED` status indicator, real-time Plotly binary step graph (`1 min`, `5 min`, `15 min`, Pause/Resume, Clear), `0 → 1` event counter, normal/detection durations, and chronological event timeline.
3. **DISTANCE MONITORING** — Live HC-SR04 ultrasonic distance (cm), min/max/session average, obstacle threshold indicator, real-time Plotly distance chart, and safe handling of timeouts/`null` readings.
4. **IR SENSOR MONITORING** — Digital output, configurable module polarity (`Active-LOW` vs `Active-HIGH`), total detection events, and live event history.
5. **ROBOT CONTROL** — Directional controls (`FORWARD`, `BACKWARD`, `LEFT`, `RIGHT`, emergency `STOP`), active-page-only keyboard shortcuts (`W`/`A`/`S`/`D`/`Space`), safety warning, and optional SG90 Servo `PROBE UP` / `PROBE DOWN` controls.
6. **EVENT HISTORY** — Searchable & filterable event log (`All events`, `Tilt events`, `Obstacle events`, `Motor events`, `System errors`), Clear Log with confirmation, and CSV export.
7. **DATA MANAGEMENT** — Session metrics and CSV exports (`timestamp`, `tilt_state`, `ultrasonic_distance_cm`, `ir_state`, `motor_status`, `motor_direction`, `servo_status`) with empty cells for missing values.
8. **SETTINGS** — Auto-detected COM ports, baud rate (`115200`), Connect/Disconnect/Auto-Reconnect, SG90 servo enable/disable, IR polarity, Simulation Mode toggle, and Connection Diagnostics.
9. **ABOUT PROJECT** — System architecture, hardware list, and scientific scope statement.

---

## Project Structure

```text
seismovision/
├── app.py
├── config.py
├── run.bat
├── requirements.txt
├── README.md
├── .streamlit/
│   └── config.toml
├── pages/
│   ├── dashboard.py
│   ├── tilt_analysis.py
│   ├── distance_monitoring.py
│   ├── ir_monitoring.py
│   ├── robot_control.py
│   ├── event_history.py
│   ├── data_management.py
│   ├── settings.py
│   └── about.py
├── communication/
│   ├── __init__.py
│   ├── protocol.py
│   ├── connection_handler.py
│   └── serial_manager.py
├── components/
│   ├── __init__.py
│   ├── session_store.py
│   ├── navigation.py
│   ├── status_cards.py
│   ├── graphs.py
│   └── event_table.py
├── data/
│   └── sessions/
├── esp32_firmware/
│   └── seismovision_esp32.ino
├── arduino_test/
│   └── tilt_sensor_uno_test.ino
├── assets/
│   └── logo.png
└── tests/
    └── test_seismovision.py
```

---

## 1. Python & Dependency Setup (Windows 10)

1. Install **Python 3.10+** from [python.org](https://www.python.org/downloads/) (check **"Add Python to PATH"** during setup).
2. Open PowerShell or Command Prompt inside the `seismovision` folder:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

## 2. Running the Application

Double-click **`run.bat`** or run from Command Prompt / PowerShell:

```powershell
run.bat
```

Your browser will open at **`http://localhost:8501`**.

> **Offline Testing:** Open **SETTINGS** (or the sidebar toggle) and turn on **Simulation Mode** to test all charts, controls, and CSV exports without connecting hardware.

---

## 3. Identifying the ESP32 COM Port (Windows 10)

1. Plug the ESP32 into a USB port using a **data-capable** USB cable (charge-only cables will not show a COM port).
2. Press `Win + X` → open **Device Manager**.
3. Expand **Ports (COM & LPT)**.
4. Look for **Silicon Labs CP210x USB to UART Bridge (COMx)** or **USB-SERIAL CH340 (COMx)** — note the port number (for example, `COM3`).
5. If no port appears, install the CP210x or CH340 USB driver for your ESP32 board.

---

## 4. Uploading the ESP32 Firmware

1. Open [esp32_firmware/seismovision_esp32.ino](esp32_firmware/seismovision_esp32.ino) in **Arduino IDE**.
2. Install the ESP32 board package via **Tools → Board → Boards Manager** (`esp32 by Espressif Systems`).
3. At the top of `seismovision_esp32.ino`, verify feature flags:
   - `ENABLE_SERVO` (`false` by default; set `true` if SG90 servo is wired to `GPIO 19`)
   - `USE_L298N_PWM` (`false` by default if `ENA`/`ENB` jumpers are installed on L298N)
4. Select your ESP32 board (e.g., **DOIT ESP32 DEVKIT V1**) and your `COM` port under **Tools → Port**.
5. Click **Upload**.
6. Close Arduino Serial Monitor before clicking **Connect** inside SEISMOVISION.

---

## 4b. Testing Only the Tilt Sensor on Arduino Uno (9600 Baud)

If you want to verify your digital tilt sensor on an **Arduino Uno** before moving to the ESP32:

1. Wire Tilt Sensor `OUT` → Digital Pin `2`, `VCC` → `5V` (or `3.3V` per module), `GND` → `GND`.
2. Open [arduino_test/tilt_sensor_uno_test.ino](arduino_test/tilt_sensor_uno_test.ino) in Arduino IDE, select **Arduino Uno**, and upload.
3. Launch SEISMOVISION (`run.bat`), open **SETTINGS**, select **Arduino Uno Tilt Test (9600 baud)**, choose your Uno's `COM` port, and click **Connect**.
   - Both JSON telemetry and simple plain-text lines (`HIGH`/`LOW`, `1`/`0`, `TILT DETECTED`/`NORMAL POSITION`) are supported in Arduino Uno mode.

---

## 5. Hardware Wiring Overview (ESP32 DevKit V1)

| Component | Module Pin | ESP32 GPIO | Power / Notes |
|---|---|---|---|
| **L298N Driver** | `IN1` / `IN2` / `IN3` / `IN4` | `26` / `27` / `14` / `13` | Motor battery to L298N `+12V`/`GND`; `ENA`/`ENB` jumpers on |
| **Tilt Sensor** | `OUT` / `DO` | `GPIO 32` | `3.3V` + `GND` |
| **HC-SR04** | `TRIG` / `ECHO` | `GPIO 23` / `GPIO 18` | `5V` `VCC`; **use 5V→3.3V voltage divider on `ECHO`** |
| **IR Sensor** | `OUT` / `DO` | `GPIO 33` | `3.3V` (or check `DO` is `3.3V` safe) |
| **SG90 Servo** *(optional)* | Signal | `GPIO 19` | External regulated `5V` supply + common `GND` |

> **Electrical Safety:** Connect all grounds (`GND`) together. Never connect a motor battery or raw `5V` output directly to an ESP32 `3.3V` pin or GPIO.

---

## 6. Troubleshooting

- **"No COM ports detected" / Cannot open port:** Close Arduino IDE Serial Monitor or other serial terminals using the port, verify your USB cable carries data, and click **Refresh COM Ports**.
- **Invalid JSON warnings:** Confirm firmware baud rate matches **115200** in Settings.
- **Motors stop automatically after ~3.5 seconds of no laptop link:** This is expected safety behavior — both the laptop `SerialManager` and ESP32 `COMM_WATCHDOG_MS` enforce safe motor stops on communication loss.
- **IR sensor shows inverted state:** Change **IR Sensor Logic Polarity** on the **IR SENSOR MONITORING** or **SETTINGS** page (`Active-LOW` vs `Active-HIGH`).

---

## Running Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
