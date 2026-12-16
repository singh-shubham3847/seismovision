"""Communication package for SEISMOVISION (Serial now, extensible to Wi-Fi)."""

from .connection_handler import BaseTransport, ConnectionDiagnostics, ConnectionHandler
from .protocol import (
    ParseResult,
    TelemetryPacket,
    build_command,
    build_heartbeat,
    format_duration_sec,
    format_uptime_ms,
    parse_serial_line,
)
from .serial_manager import SerialManager, SerialPortInfo

__all__ = [
    "BaseTransport",
    "ConnectionDiagnostics",
    "ConnectionHandler",
    "ParseResult",
    "SerialManager",
    "SerialPortInfo",
    "TelemetryPacket",
    "build_command",
    "build_heartbeat",
    "format_duration_sec",
    "format_uptime_ms",
    "parse_serial_line",
]
