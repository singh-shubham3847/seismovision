"""Transport abstraction and connection diagnostics handler.

Designed so USB Serial is used initially and Wi-Fi (TCP/WebSocket)
transports can be plugged into ConnectionHandler without modifying UI pages.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from communication.protocol import TelemetryPacket


@dataclass(frozen=True)
class ConnectionDiagnostics:
    """Diagnostic counters and latest state for troubleshooting."""

    transport_name: str
    connection_state: str
    endpoint: str | None
    baud_rate: int | None
    auto_reconnect: bool
    packets_received: int
    invalid_json_count: int
    timeout_count: int
    commands_sent: int
    commands_throttled: int
    last_raw_line: str | None
    last_error: str | None
    last_telemetry_at: datetime | None


class BaseTransport(ABC):
    """Abstract communication transport interface (USB Serial, Wi-Fi, etc.)."""

    @abstractmethod
    def connect(self, **kwargs: Any) -> tuple[bool, str]:
        """Establish link to the ESP32."""

    @abstractmethod
    def disconnect(self) -> None:
        """Send safe STOP if open and close link cleanly."""

    @abstractmethod
    def send_command(self, action: str) -> tuple[bool, str]:
        """Validate and send a command to the ESP32."""

    @abstractmethod
    def get_snapshot(self) -> dict[str, Any]:
        """Return thread-safe snapshot of state, latest telemetry, and diagnostics."""

    @abstractmethod
    def drain_telemetry(self) -> list[TelemetryPacket]:
        """Drain newly arrived telemetry packets since last poll."""

    @abstractmethod
    def drain_events(self) -> list[dict[str, Any]]:
        """Drain transport/system events (connect, disconnect, ack, error, safety stop)."""


class ConnectionHandler:
    """High-level coordinator wrapping the active transport implementation."""

    def __init__(self, transport: BaseTransport) -> None:
        self._transport = transport

    @property
    def transport(self) -> BaseTransport:
        return self._transport

    def set_transport(self, transport: BaseTransport) -> None:
        """Swap active transport cleanly (e.g., USB Serial -> Wi-Fi in future)."""
        self._transport.disconnect()
        self._transport = transport

    def connect(self, **kwargs: Any) -> tuple[bool, str]:
        return self._transport.connect(**kwargs)

    def disconnect(self) -> None:
        self._transport.disconnect()

    def send_command(self, action: str) -> tuple[bool, str]:
        return self._transport.send_command(action)

    def get_snapshot(self) -> dict[str, Any]:
        return self._transport.get_snapshot()

    def drain_telemetry(self) -> list[TelemetryPacket]:
        return self._transport.drain_telemetry()

    def drain_events(self) -> list[dict[str, Any]]:
        return self._transport.drain_events()
