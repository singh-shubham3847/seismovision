"""Thread-safe PySerial transport with heartbeat, reconnect, timeout & safe stop."""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

import serial
from serial.tools import list_ports

from communication.connection_handler import BaseTransport, ConnectionDiagnostics
from communication.protocol import (
    TelemetryPacket,
    build_command,
    build_heartbeat,
    parse_serial_line,
)
from config import (
    COMMAND_MIN_INTERVAL_SEC,
    COMMAND_STOP,
    DEFAULT_BAUD_RATE,
    HEARTBEAT_INTERVAL_SEC,
    RECONNECT_INTERVAL_SEC,
    SERIAL_READ_TIMEOUT_SEC,
    SERIAL_WRITE_TIMEOUT_SEC,
    SERVO_COMMANDS,
    TELEMETRY_TIMEOUT_SEC,
)


@dataclass(frozen=True)
class SerialPortInfo:
    """Detected serial port metadata."""

    device: str
    description: str
    hwid: str


class SerialManager(BaseTransport):
    """Background-threaded USB Serial manager for ESP32 communication."""

    def __init__(
        self,
        serial_factory: Callable[..., Any] | None = None,
        telemetry_timeout_sec: float = TELEMETRY_TIMEOUT_SEC,
        reconnect_interval_sec: float = RECONNECT_INTERVAL_SEC,
        heartbeat_interval_sec: float = HEARTBEAT_INTERVAL_SEC,
        command_min_interval_sec: float = COMMAND_MIN_INTERVAL_SEC,
    ) -> None:
        self._serial_factory = serial_factory or serial.Serial
        self._telemetry_timeout_sec = telemetry_timeout_sec
        self._reconnect_interval_sec = reconnect_interval_sec
        self._heartbeat_interval_sec = heartbeat_interval_sec
        self._command_min_interval_sec = command_min_interval_sec

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._worker_thread: threading.Thread | None = None

        self._serial: Any | None = None
        self._port: str | None = None
        self._baud_rate: int = DEFAULT_BAUD_RATE
        self._auto_reconnect: bool = True
        self._manual_disconnect: bool = True
        self._allow_plain_tilt: bool = False

        self._connection_state: str = "DISCONNECTED"
        self._last_error: str | None = None
        self._last_raw_line: str | None = None
        self._last_activity_monotonic: float | None = None
        self._last_heartbeat_monotonic: float = 0.0
        self._last_reconnect_attempt_monotonic: float = 0.0

        self._latest_telemetry: TelemetryPacket | None = None
        self._packets_received: int = 0
        self._invalid_json_count: int = 0
        self._timeout_count: int = 0
        self._commands_sent: int = 0
        self._commands_throttled: int = 0
        self._last_invalid_log_monotonic: float = 0.0

        self._last_sent_action: str | None = None
        self._last_sent_monotonic: float = 0.0
        self._last_command: str | None = None
        self._last_command_time: datetime | None = None
        self._servo_command_status: str = "IDLE"
        self._last_servo_op_time: datetime | None = None

        self._telemetry_queue: deque[TelemetryPacket] = deque(maxlen=1000)
        self._event_queue: deque[dict[str, Any]] = deque(maxlen=500)

    @staticmethod
    def list_ports() -> list[SerialPortInfo]:
        """Return available Windows/host COM ports sorted by device name."""
        ports = sorted(list_ports.comports(), key=lambda p: p.device)
        return [
            SerialPortInfo(
                device=p.device,
                description=p.description or "USB Serial Device",
                hwid=p.hwid or "",
            )
            for p in ports
        ]

    def set_plain_tilt_mode(self, enabled: bool) -> None:
        """Allow plain-text Arduino Uno tilt lines (HIGH/LOW/0/1) in addition to JSON."""
        with self._lock:
            self._allow_plain_tilt = bool(enabled)

    def connect(
        self,
        port: str = "",
        baud_rate: int = DEFAULT_BAUD_RATE,
        auto_reconnect: bool = True,
        allow_plain_tilt: bool | None = None,
        **_: Any,
    ) -> tuple[bool, str]:
        """Open COM port and start background telemetry & heartbeat thread."""
        if not port or not port.strip():
            return False, "No COM port selected."

        cleaned_port = port.strip()
        with self._lock:
            self._close_port_locked(send_stop=False)
            self._port = cleaned_port
            self._baud_rate = baud_rate
            self._auto_reconnect = auto_reconnect
            if allow_plain_tilt is not None:
                self._allow_plain_tilt = bool(allow_plain_tilt)
            self._manual_disconnect = False
            self._connection_state = "CONNECTING"
            self._last_error = None
            self._latest_telemetry = None

            try:
                self._open_port_locked()
            except Exception as exc:
                self._connection_state = "ERROR"
                self._last_error = f"Unable to open {cleaned_port}: {exc}"
                self._enqueue_event_locked(
                    event_type="ERROR",
                    description=self._last_error,
                )
                return False, self._last_error

            self._ensure_worker_started_locked()
            self._enqueue_event_locked(
                event_type="CONNECTION",
                description=f"Connected to {cleaned_port} at {baud_rate} baud.",
            )
            return True, f"Connected to {cleaned_port} ({baud_rate} baud)."

    def disconnect(self) -> None:
        """Send STOP command first, then close serial port safely."""
        with self._lock:
            self._manual_disconnect = True
            self._auto_reconnect = False
            was_active = self._serial is not None or self._connection_state in {
                "CONNECTED",
                "CONNECTING",
                "RECONNECTING",
                "TIMEOUT",
            }
            port_name = self._port
            self._close_port_locked(send_stop=True)
            self._connection_state = "DISCONNECTED"
            self._latest_telemetry = None
            self._last_error = None
            if was_active and port_name:
                self._enqueue_event_locked(
                    event_type="CONNECTION",
                    description=f"Disconnected from {port_name} (safe STOP sent).",
                )

    def shutdown(self) -> None:
        """Stop worker thread and close serial port."""
        self.disconnect()
        self._stop_event.set()
        thread = self._worker_thread
        if thread and thread.is_alive():
            thread.join(timeout=1.0)

    def send_command(self, action: str) -> tuple[bool, str]:
        """Validate, flood-protect, and transmit a JSON command line to ESP32."""
        try:
            wire_line = build_command(action)
        except ValueError as exc:
            return False, str(exc)

        normalized = action.strip().upper()
        with self._lock:
            if self._serial is None or not getattr(self._serial, "is_open", False):
                msg = f"Cannot send {normalized}: ESP32 is not connected."
                self._last_error = msg
                return False, msg

            # Flood protection (never throttle emergency STOP)
            now_mono = time.monotonic()
            if (
                normalized != COMMAND_STOP
                and self._last_sent_action == normalized
                and (now_mono - self._last_sent_monotonic) < self._command_min_interval_sec
            ):
                self._commands_throttled += 1
                return True, f"Command {normalized} debounced (flood protection)."

            try:
                self._serial.write(wire_line.encode("utf-8"))
                if hasattr(self._serial, "flush"):
                    self._serial.flush()
            except Exception as exc:
                self._last_error = f"Serial write error for {normalized}: {exc}"
                self._enqueue_event_locked(
                    event_type="ERROR",
                    description=self._last_error,
                )
                self._handle_comm_loss_locked(
                    reason=f"Write failure during {normalized}: {exc}",
                    attempt_stop=False,
                )
                return False, self._last_error

            now = datetime.now()
            self._last_sent_action = normalized
            self._last_sent_monotonic = now_mono
            self._last_heartbeat_monotonic = now_mono
            self._commands_sent += 1
            self._last_command = normalized
            self._last_command_time = now

            if normalized in SERVO_COMMANDS:
                self._servo_command_status = f"SENT ({normalized})"
                self._last_servo_op_time = now

            return True, f"Sent command: {normalized}"

    def get_snapshot(self) -> dict[str, Any]:
        """Return thread-safe connection status, telemetry, and diagnostics."""
        with self._lock:
            telemetry = (
                self._latest_telemetry
                if self._connection_state == "CONNECTED"
                else None
            )
            diag = ConnectionDiagnostics(
                transport_name="USB Serial",
                connection_state=self._connection_state,
                endpoint=self._port,
                baud_rate=self._baud_rate,
                auto_reconnect=self._auto_reconnect,
                packets_received=self._packets_received,
                invalid_json_count=self._invalid_json_count,
                timeout_count=self._timeout_count,
                commands_sent=self._commands_sent,
                commands_throttled=self._commands_throttled,
                last_raw_line=self._last_raw_line,
                last_error=self._last_error,
                last_telemetry_at=telemetry.received_at if telemetry else None,
            )
            return {
                "connection_state": self._connection_state,
                "port": self._port,
                "baud_rate": self._baud_rate,
                "auto_reconnect": self._auto_reconnect,
                "last_error": self._last_error,
                "telemetry": telemetry,
                "last_command": self._last_command,
                "last_command_time": self._last_command_time,
                "servo_command_status": self._servo_command_status,
                "last_servo_op_time": self._last_servo_op_time,
                "diagnostics": diag,
            }

    def drain_telemetry(self) -> list[TelemetryPacket]:
        """Consume all newly received telemetry packets."""
        with self._lock:
            items = list(self._telemetry_queue)
            self._telemetry_queue.clear()
            return items

    def drain_events(self) -> list[dict[str, Any]]:
        """Consume all queued system/hardware events."""
        with self._lock:
            items = list(self._event_queue)
            self._event_queue.clear()
            return items

    def _open_port_locked(self) -> None:
        self._serial = self._serial_factory(
            port=self._port,
            baudrate=self._baud_rate,
            timeout=SERIAL_READ_TIMEOUT_SEC,
            write_timeout=SERIAL_WRITE_TIMEOUT_SEC,
        )
        self._connection_state = "CONNECTED"
        now_mono = time.monotonic()
        self._last_activity_monotonic = now_mono
        self._last_heartbeat_monotonic = now_mono
        self._last_error = None

    def _close_port_locked(self, send_stop: bool) -> None:
        if self._serial is not None:
            if send_stop:
                self._try_safe_stop_locked()
            try:
                if getattr(self._serial, "is_open", False):
                    self._serial.close()
            except Exception:
                pass
            finally:
                self._serial = None

    def _try_safe_stop_locked(self) -> bool:
        if self._serial is None or not getattr(self._serial, "is_open", False):
            return False
        try:
            self._serial.write(build_command(COMMAND_STOP).encode("utf-8"))
            if hasattr(self._serial, "flush"):
                self._serial.flush()
            return True
        except Exception:
            return False

    def _ensure_worker_started_locked(self) -> None:
        if self._worker_thread is None or not self._worker_thread.is_alive():
            self._stop_event.clear()
            self._worker_thread = threading.Thread(
                target=self._worker_loop,
                name="seismovision-serial-worker",
                daemon=True,
            )
            self._worker_thread.start()

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._lock:
                ser = self._serial
                state = self._connection_state

            if ser is not None and state == "CONNECTED":
                self._maybe_send_heartbeat(ser)
                self._poll_serial_once(ser)
            elif state in {"RECONNECTING", "TIMEOUT"}:
                self._maybe_reconnect()
                time.sleep(0.1)
            else:
                time.sleep(0.1)

    def _maybe_send_heartbeat(self, ser: Any) -> None:
        with self._lock:
            if self._serial is not ser or self._connection_state != "CONNECTED":
                return
            now_mono = time.monotonic()
            if (now_mono - self._last_heartbeat_monotonic) < self._heartbeat_interval_sec:
                return
            try:
                ser.write(build_heartbeat().encode("utf-8"))
                if hasattr(ser, "flush"):
                    ser.flush()
                self._last_heartbeat_monotonic = now_mono
            except Exception as exc:
                self._handle_comm_loss_locked(
                    reason=f"Heartbeat write failed: {exc}",
                    attempt_stop=False,
                )

    def _poll_serial_once(self, ser: Any) -> None:
        try:
            raw_bytes = ser.readline()
        except Exception as exc:
            with self._lock:
                if self._serial is ser and not self._manual_disconnect:
                    self._handle_comm_loss_locked(
                        reason=f"Serial connection dropped: {exc}",
                        attempt_stop=False,
                    )
            return

        if raw_bytes:
            line = raw_bytes.decode("utf-8", errors="replace").strip()
            if line:
                self._process_incoming_line(line)
                return

        with self._lock:
            if (
                self._serial is ser
                and self._connection_state == "CONNECTED"
                and self._last_activity_monotonic is not None
            ):
                elapsed = time.monotonic() - self._last_activity_monotonic
                if elapsed > self._telemetry_timeout_sec:
                    self._timeout_count += 1
                    self._handle_comm_loss_locked(
                        reason=f"Telemetry timeout ({elapsed:.1f}s without ESP32 response).",
                        attempt_stop=True,
                    )

    def _process_incoming_line(self, line: str) -> None:
        with self._lock:
            allow_plain = self._allow_plain_tilt
        result = parse_serial_line(line, allow_plain_tilt=allow_plain)
        with self._lock:
            self._last_raw_line = line
            if not result.ok:
                self._invalid_json_count += 1
                self._last_error = result.parse_error or "Invalid JSON packet."
                now_mono = time.monotonic()
                if now_mono - self._last_invalid_log_monotonic >= 2.0:
                    self._last_invalid_log_monotonic = now_mono
                    self._enqueue_event_locked(
                        event_type="ERROR",
                        description=f"Invalid serial data ignored: {self._last_error}",
                    )
                return

            self._last_activity_monotonic = time.monotonic()

            if result.packet_type == "telemetry" and result.telemetry is not None:
                pkt = result.telemetry
                self._latest_telemetry = pkt
                self._packets_received += 1
                self._last_error = None
                self._telemetry_queue.append(pkt)

            elif result.packet_type == "ack":
                action = result.ack_action or "UNKNOWN"
                status = result.ack_status or "OK"
                if action in SERVO_COMMANDS:
                    self._servo_command_status = f"ACK {status} ({action})"
                    self._last_servo_op_time = datetime.now()
                    self._enqueue_event_locked(
                        event_type="SERVO",
                        description=f"ESP32 acknowledged {action}: {status}.",
                    )

            elif result.packet_type == "error":
                err_msg = result.error_message or "Firmware rejected command."
                self._last_error = err_msg
                self._enqueue_event_locked(
                    event_type="ERROR",
                    description=f"ESP32 firmware error: {err_msg}",
                )

    def _handle_comm_loss_locked(self, reason: str, attempt_stop: bool) -> None:
        stop_sent = self._try_safe_stop_locked() if attempt_stop else False
        self._close_port_locked(send_stop=False)
        self._latest_telemetry = None
        self._last_error = reason
        self._last_reconnect_attempt_monotonic = time.monotonic()

        note = (
            "Emergency STOP sent prior to port close."
            if stop_sent
            else "Port closed; motor state reset and ESP32 watchdog will halt motors."
        )
        self._enqueue_event_locked(
            event_type="SAFETY_STOP",
            description=f"Communication lost: {reason} {note}",
        )

        if self._auto_reconnect and not self._manual_disconnect and self._port:
            self._connection_state = "RECONNECTING"
            self._enqueue_event_locked(
                event_type="CONNECTION",
                description=f"Auto-reconnect scheduled on {self._port}...",
            )
        else:
            self._connection_state = "TIMEOUT"

    def _maybe_reconnect(self) -> None:
        with self._lock:
            if (
                self._manual_disconnect
                or not self._auto_reconnect
                or not self._port
                or self._connection_state not in {"RECONNECTING", "TIMEOUT"}
            ):
                return
            now = time.monotonic()
            if now - self._last_reconnect_attempt_monotonic < self._reconnect_interval_sec:
                return
            self._last_reconnect_attempt_monotonic = now

            try:
                self._open_port_locked()
                self._enqueue_event_locked(
                    event_type="CONNECTION",
                    description=f"Reconnected to {self._port} at {self._baud_rate} baud.",
                )
            except Exception as exc:
                self._last_error = f"Reconnect to {self._port} failed: {exc}"

    def _enqueue_event_locked(self, event_type: str, description: str) -> None:
        self._event_queue.append(
            {
                "timestamp": datetime.now(),
                "event_type": event_type,
                "description": description,
            }
        )
