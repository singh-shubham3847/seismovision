"""Hardware communication package for SEISMOVISION."""

from .protocol import (
    ParseResult,
    TelemetryPacket,
    build_command,
    format_uptime_ms,
    parse_serial_line,
)
from .serial_manager import SerialManager

__all__ = [
    "ParseResult",
    "SerialManager",
    "TelemetryPacket",
    "build_command",
    "format_uptime_ms",
    "parse_serial_line",
]
