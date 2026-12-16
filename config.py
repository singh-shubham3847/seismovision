"""Central configuration constants for SEISMOVISION."""

from pathlib import Path

APP_NAME = "SEISMOVISION"
APP_TAGLINE = "Robotic Seismic & Obstacle Monitoring Dashboard"
APP_VERSION = "1.0.0"

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
LOGO_PATH = ASSETS_DIR / "logo.png"
DATA_DIR = BASE_DIR / "data"
SESSIONS_DIR = DATA_DIR / "sessions"
SESSIONS_DIR.mkdir(parents=True, exist_ok=True)

# Serial / Transport settings
DEFAULT_BAUD_RATE = 115200
SUPPORTED_BAUD_RATES = [115200, 9600, 57600, 230400]
SERIAL_READ_TIMEOUT_SEC = 0.1
SERIAL_WRITE_TIMEOUT_SEC = 0.5
TELEMETRY_TIMEOUT_SEC = 3.5
HEARTBEAT_INTERVAL_SEC = 1.0
RECONNECT_INTERVAL_SEC = 2.5

# Command flooding protection (STOP is never throttled)
COMMAND_MIN_INTERVAL_SEC = 0.15

# UI polling cadence for live updates
UI_REFRESH_INTERVAL_SEC = 0.5

# Sensor defaults
DEFAULT_ULTRASONIC_WARN_CM = 25.0
MAX_VALID_ULTRASONIC_CM = 450.0
DEFAULT_IR_ACTIVE_LOW = True  # True: 0 = Obstacle Detected, 1 = Clear
DEFAULT_TILT_ACTIVE_HIGH = True  # True: 1/HIGH = Tilt Detected, 0/LOW = Normal
DEFAULT_TILT_DEBOUNCE_MS = 0     # Hardware firmware debounces at 30-40ms; optional extra software debounce (ms)

# Time window options (seconds) for real-time graphs
TIME_WINDOW_OPTIONS = {
    "1 min (60s)": 60,
    "5 min": 300,
    "15 min": 900,
}

# Commands (Laptop -> ESP32)
COMMAND_FORWARD = "FORWARD"
COMMAND_BACKWARD = "BACKWARD"
COMMAND_LEFT = "LEFT"
COMMAND_RIGHT = "RIGHT"
COMMAND_STOP = "STOP"
COMMAND_PROBE_UP = "PROBE_UP"
COMMAND_PROBE_DOWN = "PROBE_DOWN"

VALID_COMMANDS = frozenset(
    {
        COMMAND_FORWARD,
        COMMAND_BACKWARD,
        COMMAND_LEFT,
        COMMAND_RIGHT,
        COMMAND_STOP,
        COMMAND_PROBE_UP,
        COMMAND_PROBE_DOWN,
    }
)

MOVEMENT_COMMANDS = frozenset(
    {
        COMMAND_FORWARD,
        COMMAND_BACKWARD,
        COMMAND_LEFT,
        COMMAND_RIGHT,
        COMMAND_STOP,
    }
)

SERVO_COMMANDS = frozenset(
    {
        COMMAND_PROBE_UP,
        COMMAND_PROBE_DOWN,
    }
)

# Telemetry enums
VALID_MOTOR_STATUSES = frozenset({"STOPPED", "RUNNING", "UNKNOWN"})
VALID_DIRECTIONS = frozenset(
    {"FORWARD", "BACKWARD", "LEFT", "RIGHT", "NONE", "UNKNOWN"}
)
VALID_SERVO_STATUSES = frozenset({"RAISED", "LOWERED", "DISABLED", "UNKNOWN"})

# Bounded history sizes
MAX_READING_HISTORY = 10000
MAX_EVENT_HISTORY = 5000
