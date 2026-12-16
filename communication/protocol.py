"""JSON protocol serialization and validation for ESP32 <-> Laptop link."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from config import (
    MAX_VALID_ULTRASONIC_CM,
    VALID_COMMANDS,
    VALID_DIRECTIONS,
    VALID_MOTOR_STATUSES,
    VALID_SERVO_STATUSES,
)


@dataclass(frozen=True)
class TelemetryPacket:
    """Validated telemetry frame received from ESP32.

    Missing or timed-out sensor values remain None (never fabricated).
    """

    tilt_state: int | None
    distance_cm: float | None
    ir_state: int | None
    motor_status: str
    motor_direction: str
    servo_status: str
    uptime_ms: int | None
    received_at: datetime


@dataclass(frozen=True)
class ParseResult:
    """Outcome of parsing one newline-delimited JSON line."""

    ok: bool
    packet_type: str | None = None
    telemetry: TelemetryPacket | None = None
    ack_action: str | None = None
    ack_status: str | None = None
    error_message: str | None = None
    raw_line: str = ""
    parse_error: str | None = None


def build_command(action: str) -> str:
    """Serialize a validated command into a single-line JSON string."""
    if not isinstance(action, str):
        raise ValueError("Command action must be a string.")
    normalized = action.strip().upper()
    if normalized not in VALID_COMMANDS:
        raise ValueError(
            f"Unsupported command '{action}'. Allowed: {sorted(VALID_COMMANDS)}"
        )
    return json.dumps({"type": "command", "action": normalized}, separators=(",", ":")) + "\n"


def build_heartbeat() -> str:
    """Serialize a lightweight keepalive heartbeat line for ESP32 watchdog."""
    return '{"type":"heartbeat"}\n'


def format_uptime_ms(uptime_ms: int | None) -> str:
    """Format millisecond uptime as HH:MM:SS."""
    if uptime_ms is None or uptime_ms < 0:
        return "--:--:--"
    return format_duration_sec(uptime_ms // 1000)


def format_duration_sec(total_seconds: int | float | None) -> str:
    """Format integer/float seconds as HH:MM:SS."""
    if total_seconds is None or total_seconds < 0:
        return "--:--:--"
    secs = int(total_seconds)
    hours, remainder = divmod(secs, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def _parse_binary_state(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, int) and value in (0, 1):
        return int(value)
    return None


def _parse_distance_cm(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        dist = float(value)
        if 0.0 <= dist <= MAX_VALID_ULTRASONIC_CM:
            return round(dist, 2)
    return None


def _parse_enum(value: Any, allowed: frozenset[str], default: str = "UNKNOWN") -> str:
    if not isinstance(value, str) or not value.strip():
        return default
    norm = value.strip().upper()
    return norm if norm in allowed else default


def _parse_uptime_ms(value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return int(value)
    return None


def _parse_plain_tilt_line(cleaned: str, ts: datetime) -> ParseResult | None:
    """Parse simple Arduino Uno tilt test lines (HIGH/LOW/0/1/NORMAL/TILT DETECTED)."""
    upper = cleaned.upper()
    tilt_val: int | None = None
    if upper in {"0", "LOW", "NORMAL", "NORMAL POSITION", "CLEAR"}:
        tilt_val = 0
    elif upper in {"1", "HIGH", "TILT", "TILT DETECTED"}:
        tilt_val = 1

    if tilt_val is None:
        return None

    packet = TelemetryPacket(
        tilt_state=tilt_val,
        distance_cm=None,
        ir_state=None,
        motor_status="STOPPED",
        motor_direction="NONE",
        servo_status="DISABLED",
        uptime_ms=None,
        received_at=ts,
    )
    return ParseResult(
        ok=True,
        packet_type="telemetry",
        telemetry=packet,
        raw_line=cleaned,
    )


def parse_serial_line(
    raw_line: str,
    received_at: datetime | None = None,
    allow_plain_tilt: bool = False,
) -> ParseResult:
    """Parse and safely validate one line of JSON telemetry, ack, or error."""
    cleaned = raw_line.strip()
    if not cleaned:
        return ParseResult(ok=False, raw_line=raw_line, parse_error="Empty line.")

    ts = received_at or datetime.now()
    if allow_plain_tilt and not cleaned.startswith("{"):
        plain_res = _parse_plain_tilt_line(cleaned, ts)
        if plain_res is not None:
            return plain_res

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        return ParseResult(
            ok=False,
            raw_line=cleaned,
            parse_error=f"Invalid JSON: {exc.msg}",
        )

    if not isinstance(data, dict):
        return ParseResult(
            ok=False,
            raw_line=cleaned,
            parse_error="JSON payload must be an object.",
        )

    msg_type = data.get("type")
    if not isinstance(msg_type, str) or not msg_type.strip():
        return ParseResult(
            ok=False,
            raw_line=cleaned,
            parse_error="Missing or invalid 'type' field.",
        )

    msg_type = msg_type.strip().lower()

    if msg_type == "telemetry":
        packet = TelemetryPacket(
            tilt_state=_parse_binary_state(data.get("tilt_state")),
            distance_cm=_parse_distance_cm(data.get("distance_cm")),
            ir_state=_parse_binary_state(data.get("ir_state")),
            motor_status=_parse_enum(data.get("motor_status"), VALID_MOTOR_STATUSES),
            motor_direction=_parse_enum(data.get("motor_direction"), VALID_DIRECTIONS),
            servo_status=_parse_enum(data.get("servo_status"), VALID_SERVO_STATUSES),
            uptime_ms=_parse_uptime_ms(data.get("uptime_ms")),
            received_at=ts,
        )
        return ParseResult(
            ok=True,
            packet_type="telemetry",
            telemetry=packet,
            raw_line=cleaned,
        )

    if msg_type == "ack":
        action = str(data.get("action", "")).strip().upper() or None
        status = str(data.get("status", "OK")).strip().upper()
        return ParseResult(
            ok=True,
            packet_type="ack",
            ack_action=action,
            ack_status=status,
            raw_line=cleaned,
        )

    if msg_type == "error":
        message = str(data.get("message", "Unknown firmware error")).strip()
        return ParseResult(
            ok=True,
            packet_type="error",
            error_message=message,
            raw_line=cleaned,
        )

    return ParseResult(
        ok=False,
        packet_type=msg_type,
        raw_line=cleaned,
        parse_error=f"Unsupported message type '{msg_type}'.",
    )
