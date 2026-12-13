"""Configuration constants for the SEISMOVISION dashboard."""

from pathlib import Path

APP_TITLE = "SEISMOVISION"
APP_SUBTITLE = "ESP32 Robotic Seismograph Prototype — Telemetry & Control"
APP_VERSION = "0.1.0-mvp"

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
SESSIONS_DIR = DATA_DIR / "sessions"
SESSIONS_DIR.mkdir(parents=True, exist_ok=True)

# Serial communication settings
DEFAULT_BAUD_RATE = 115200
SUPPORTED_BAUD_RATES = [115200, 9600, 57600, 230400]
SERIAL_READ_TIMEOUT_SEC = 0.1
SERIAL_WRITE_TIMEOUT_SEC = 0.5
TELEMETRY_TIMEOUT_SEC = 3.0
RECONNECT_INTERVAL_SEC = 2.5

# Live UI refresh cadence (seconds) for Streamlit fragment polling
UI_REFRESH_INTERVAL_SEC = 0.5

# Protocol commands (Laptop -> ESP32)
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
VALID_MOTOR_STATUSES = frozenset({"STOPPED", "MOVING", "EMERGENCY_STOP", "UNKNOWN"})
VALID_DIRECTIONS = frozenset({"NONE", "FORWARD", "BACKWARD", "LEFT", "RIGHT", "UNKNOWN"})
VALID_SERVO_STATUSES = frozenset({"RAISED", "LOWERED", "UNKNOWN"})

# 5x5 manual grid coordinates (A1..E5)
GRID_ROWS = ["A", "B", "C", "D", "E"]
GRID_COLS = [1, 2, 3, 4, 5]
GRID_COORDINATES = [f"{row}{col}" for row in GRID_ROWS for col in GRID_COLS]
DEFAULT_GRID_POSITION = "A1"

# Event log configuration
MAX_LOG_ENTRIES = 2000
EVENT_TYPES = [
    "CONNECTION",
    "COMMAND",
    "TILT_EVENT",
    "SERVO",
    "GRID_SELECT",
    "SAFETY_STOP",
    "ERROR",
    "SESSION",
    "DEMO",
]
