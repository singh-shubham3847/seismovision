"""JSON serial protocol helpers and validators for ESP32 communication."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from config import (
    VALID_COMMANDS,
    VALID_DIRECTIONS,
    VALID_MOTOR_STATUSES,
    VALID_SERVO_STATUSES,
)


@dataclass(frozen=True)
class TelemetryPacket:
    """Validated telemetry snapshot parsed from a single ESP32 JSON line."""

    motor_status: str
    direction: str
    tilt_detected: bool
    servo_status: str
    uptime_ms: int
    received_at: datetime


@dataclass(frozen=True)
class ParseResult:
    """Result of parsing one line of serial input from the ESP32."""

    ok: bool
    packet_type: str | None = None
    telemetry: TelemetryPacket | None = None
    ack_action: str | None = None
    ack_status: str | None = None
    error_message: str | None = None
    raw_line: str = ""
    parse_error: str | None = None


def build_command(action: str) -> str:
    """Serialize and validate a laptop-to-ESP32 command as a single JSON line."""
    if not isinstance(action, str):
        raise ValueError("Command action must be a string.")
    normalized = action.strip().upper()
    if normalized not in VALID_COMMANDS:
        raise ValueError(
            f"Unsupported command '{action}'. Allowed: {sorted(VALID_COMMANDS)}"
        )
    payload = {"type": "command", "action": normalized}
    return json.dumps(payload, separators=(",", ":")) + "\n"


def format_uptime_ms(uptime_ms: int | None) -> str:
    """Format millisecond uptime as HH:MM:SS."""
    if uptime_ms is None or uptime_ms < 0:
        return "--:--:--"
    total_seconds = uptime_ms // 1000
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def _normalize_enum(value: Any, allowed: frozenset[str], field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Field '{field_name}' must be a non-empty string.")
    normalized = value.strip().upper()
    if normalized not in allowed:
        return "UNKNOWN"
    return normalized


def parse_serial_line(
    raw_line: str, received_at: datetime | None = None
) -> ParseResult:
    """Parse and validate one newline-delimited JSON message from the ESP32."""
    cleaned = raw_line.strip()
    if not cleaned:
        return ParseResult(ok=False, raw_line=raw_line, parse_error="Empty serial line.")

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
    ts = received_at or datetime.now()

    if msg_type == "telemetry":
        return _parse_telemetry(data, cleaned, ts)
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


def _parse_telemetry(
    data: dict[str, Any], raw_line: str, received_at: datetime
) -> ParseResult:
    required_fields = (
        "motor_status",
        "direction",
        "tilt_detected",
        "servo_status",
        "uptime_ms",
    )
    missing = [f for f in required_fields if f not in data]
    if missing:
        return ParseResult(
            ok=False,
            packet_type="telemetry",
            raw_line=raw_line,
            parse_error=f"Missing telemetry fields: {', '.join(missing)}",
        )

    tilt_detected = data["tilt_detected"]
    if not isinstance(tilt_detected, bool):
        return ParseResult(
            ok=False,
            packet_type="telemetry",
            raw_line=raw_line,
            parse_error="Field 'tilt_detected' must be a boolean.",
        )

    uptime_ms = data["uptime_ms"]
    if (
        not isinstance(uptime_ms, int)
        or isinstance(uptime_ms, bool)
        or uptime_ms < 0
    ):
        return ParseResult(
            ok=False,
            packet_type="telemetry",
            raw_line=raw_line,
            parse_error="Field 'uptime_ms' must be a non-negative integer.",
        )

    try:
        motor_status = _normalize_enum(
            data["motor_status"], VALID_MOTOR_STATUSES, "motor_status"
        )
        direction = _normalize_enum(
            data["direction"], VALID_DIRECTIONS, "direction"
        )
        servo_status = _normalize_enum(
            data["servo_status"], VALID_SERVO_STATUSES, "servo_status"
        )
    except ValueError as exc:
        return ParseResult(
            ok=False,
            packet_type="telemetry",
            raw_line=raw_line,
            parse_error=str(exc),
        )

    packet = TelemetryPacket(
        motor_status=motor_status,
        direction=direction,
        tilt_detected=tilt_detected,
        servo_status=servo_status,
        uptime_ms=uptime_ms,
        received_at=received_at,
    )
    return ParseResult(
        ok=True,
        packet_type="telemetry",
        telemetry=packet,
        raw_line=raw_line,
    )
