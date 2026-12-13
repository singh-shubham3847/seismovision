"""Thread-safe USB Serial manager for ESP32 communication."""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

import serial
from serial.tools import list_ports

from config import (
    COMMAND_STOP,
    DEFAULT_BAUD_RATE,
    RECONNECT_INTERVAL_SEC,
    SERIAL_READ_TIMEOUT_SEC,
    SERIAL_WRITE_TIMEOUT_SEC,
    SERVO_COMMANDS,
    TELEMETRY_TIMEOUT_SEC,
)
from hardware.protocol import TelemetryPacket, build_command, parse_serial_line


@dataclass(frozen=True)
class SerialPortInfo:
    """Available serial port metadata."""

    device: str
    description: str
    hwid: str


class SerialManager:
    """Manages background serial I/O, reconnection, timeouts, and safe stop."""

    def __init__(
        self,
        serial_factory: Callable[..., Any] | None = None,
        telemetry_timeout_sec: float = TELEMETRY_TIMEOUT_SEC,
        reconnect_interval_sec: float = RECONNECT_INTERVAL_SEC,
    ) -> None:
        self._serial_factory = serial_factory or serial.Serial
        self._telemetry_timeout_sec = telemetry_timeout_sec
        self._reconnect_interval_sec = reconnect_interval_sec

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._worker_thread: threading.Thread | None = None

        self._serial: Any | None = None
        self._port: str | None = None
        self._baud_rate: int = DEFAULT_BAUD_RATE
        self._auto_reconnect: bool = True
        self._manual_disconnect: bool = True

        self._connection_state: str = "DISCONNECTED"
        self._last_error: str | None = None
        self._last_activity_monotonic: float | None = None
        self._last_reconnect_attempt_monotonic: float = 0.0

        self._latest_telemetry: TelemetryPacket | None = None
        self._last_tilt_state: bool | None = None
        self._packets_received: int = 0
        self._invalid_json_count: int = 0
        self._last_invalid_log_monotonic: float = 0.0

        self._last_command: str | None = None
        self._last_command_time: datetime | None = None
        self._servo_command_status: str = "IDLE"
        self._last_servo_op_time: datetime | None = None

        self._events: deque[dict[str, Any]] = deque(maxlen=500)

    @staticmethod
    def list_ports() -> list[SerialPortInfo]:
        """Return available serial ports sorted by device name."""
        ports = sorted(list_ports.comports(), key=lambda p: p.device)
        return [
            SerialPortInfo(
                device=p.device,
                description=p.description or "USB Serial Device",
                hwid=p.hwid or "",
            )
            for p in ports
        ]

    def connect(
        self,
        port: str,
        baud_rate: int = DEFAULT_BAUD_RATE,
        auto_reconnect: bool = True,
    ) -> tuple[bool, str]:
        """Open serial port and start background telemetry reader."""
        if not port or not port.strip():
            return False, "No serial port selected."

        cleaned_port = port.strip()
        with self._lock:
            self._close_port_locked(send_stop=False)
            self._port = cleaned_port
            self._baud_rate = baud_rate
            self._auto_reconnect = auto_reconnect
            self._manual_disconnect = False
            self._connection_state = "CONNECTING"
            self._last_error = None
            self._latest_telemetry = None
            self._last_tilt_state = None

            try:
                self._open_port_locked()
            except Exception as exc:
                self._connection_state = "ERROR"
                self._last_error = f"Failed to open {cleaned_port}: {exc}"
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
        """Send safe STOP if open, then cleanly close serial connection."""
        with self._lock:
            self._manual_disconnect = True
            self._auto_reconnect = False
            was_connected = self._serial is not None or self._connection_state in {
                "CONNECTED",
                "RECONNECTING",
                "TIMEOUT",
            }
            port_name = self._port
            self._close_port_locked(send_stop=True)
            self._connection_state = "DISCONNECTED"
            self._latest_telemetry = None
            self._last_tilt_state = None
            self._last_error = None
            if was_connected and port_name:
                self._enqueue_event_locked(
                    event_type="CONNECTION",
                    description=f"Disconnected from {port_name} (safe stop sent).",
                )

    def shutdown(self) -> None:
        """Stop background thread and close serial port."""
        self.disconnect()
        self._stop_event.set()
        thread = self._worker_thread
        if thread and thread.is_alive():
            thread.join(timeout=1.0)

    def send_command(self, action: str) -> tuple[bool, str]:
        """Validate and immediately transmit a command JSON line to the ESP32."""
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

            try:
                self._serial.write(wire_line.encode("utf-8"))
                if hasattr(self._serial, "flush"):
                    self._serial.flush()
            except Exception as exc:
                self._last_error = f"Serial write failed for {normalized}: {exc}"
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
            self._last_command = normalized
            self._last_command_time = now
            if normalized in SERVO_COMMANDS:
                self._servo_command_status = f"SENT ({normalized})"
                self._last_servo_op_time = now
            return True, f"Sent command: {normalized}"

    def get_snapshot(self) -> dict[str, Any]:
        """Return a thread-safe snapshot of connection state and latest telemetry."""
        with self._lock:
            telemetry = self._latest_telemetry
            if self._connection_state != "CONNECTED":
                telemetry = None
            return {
                "connection_state": self._connection_state,
                "port": self._port,
                "baud_rate": self._baud_rate,
                "auto_reconnect": self._auto_reconnect,
                "last_error": self._last_error,
                "telemetry": telemetry,
                "packets_received": self._packets_received,
                "invalid_json_count": self._invalid_json_count,
                "last_command": self._last_command,
                "last_command_time": self._last_command_time,
                "servo_command_status": self._servo_command_status,
                "last_servo_op_time": self._last_servo_op_time,
            }

    def drain_events(self) -> list[dict[str, Any]]:
        """Consume all buffered hardware/protocol events since the last drain."""
        with self._lock:
            items = list(self._events)
            self._events.clear()
            return items

    def _open_port_locked(self) -> None:
        self._serial = self._serial_factory(
            port=self._port,
            baudrate=self._baud_rate,
            timeout=SERIAL_READ_TIMEOUT_SEC,
            write_timeout=SERIAL_WRITE_TIMEOUT_SEC,
        )
        self._connection_state = "CONNECTED"
        self._last_activity_monotonic = time.monotonic()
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
            stop_line = build_command(COMMAND_STOP).encode("utf-8")
            self._serial.write(stop_line)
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
            ser = None
            state = "DISCONNECTED"
            with self._lock:
                ser = self._serial
                state = self._connection_state

            if ser is not None and state == "CONNECTED":
                self._poll_serial_once(ser)
            elif state in {"RECONNECTING", "TIMEOUT"}:
                self._maybe_reconnect()
                time.sleep(0.1)
            else:
                time.sleep(0.1)

    def _poll_serial_once(self, ser: Any) -> None:
        try:
            raw_bytes = ser.readline()
        except Exception as exc:
            with self._lock:
                if self._serial is ser and not self._manual_disconnect:
                    self._handle_comm_loss_locked(
                        reason=f"Serial read error: {exc}",
                        attempt_stop=False,
                    )
            return

        if raw_bytes:
            line = raw_bytes.decode("utf-8", errors="replace").strip()
            if line:
                self._process_incoming_line(line)
                return

        # No complete line received on this read slice; verify timeout.
        with self._lock:
            if (
                self._serial is ser
                and self._connection_state == "CONNECTED"
                and self._last_activity_monotonic is not None
            ):
                elapsed = time.monotonic() - self._last_activity_monotonic
                if elapsed > self._telemetry_timeout_sec:
                    self._handle_comm_loss_locked(
                        reason=(
                            f"Telemetry timeout ({elapsed:.1f}s without ESP32 packet)."
                        ),
                        attempt_stop=True,
                    )

    def _process_incoming_line(self, line: str) -> None:
        result = parse_serial_line(line)
        with self._lock:
            if not result.ok:
                self._invalid_json_count += 1
                self._last_error = result.parse_error or "Invalid serial packet."
                now_mono = time.monotonic()
                if now_mono - self._last_invalid_log_monotonic >= 2.0:
                    self._last_invalid_log_monotonic = now_mono
                    self._enqueue_event_locked(
                        event_type="ERROR",
                        description=f"Malformed serial packet ignored: {self._last_error}",
                    )
                return

            self._last_activity_monotonic = time.monotonic()

            if result.packet_type == "telemetry" and result.telemetry is not None:
                pkt = result.telemetry
                self._latest_telemetry = pkt
                self._packets_received += 1
                self._last_error = None

                if self._last_tilt_state is None:
                    self._last_tilt_state = pkt.tilt_detected
                elif pkt.tilt_detected != self._last_tilt_state:
                    self._last_tilt_state = pkt.tilt_detected
                    state_label = "DETECTED" if pkt.tilt_detected else "CLEAR"
                    self._enqueue_event_locked(
                        event_type="TILT_EVENT",
                        description=f"Tilt sensor state changed to {state_label}.",
                        telemetry=pkt,
                    )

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
                self._servo_command_status = f"ERROR ({err_msg})"
                self._enqueue_event_locked(
                    event_type="ERROR",
                    description=f"ESP32 error: {err_msg}",
                )

    def _handle_comm_loss_locked(self, reason: str, attempt_stop: bool) -> None:
        stop_sent = False
        if attempt_stop:
            stop_sent = self._try_safe_stop_locked()
        self._close_port_locked(send_stop=False)
        self._latest_telemetry = None
        self._last_tilt_state = None
        self._last_error = reason
        self._last_reconnect_attempt_monotonic = time.monotonic()

        stop_note = (
            "Safe STOP sent prior to port close."
            if stop_sent
            else "Port closed; local motor status reset for safety."
        )
        self._enqueue_event_locked(
            event_type="SAFETY_STOP",
            description=f"Communication loss: {reason} {stop_note}",
        )

        if self._auto_reconnect and not self._manual_disconnect and self._port:
            self._connection_state = "RECONNECTING"
            self._enqueue_event_locked(
                event_type="CONNECTION",
                description=(
                    f"Connection lost on {self._port}. Attempting auto-reconnect..."
                ),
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
                    description=(
                        f"Reconnected to {self._port} at {self._baud_rate} baud."
                    ),
                )
            except Exception as exc:
                self._last_error = f"Reconnect to {self._port} failed: {exc}"

    def _enqueue_event_locked(
        self,
        event_type: str,
        description: str,
        telemetry: TelemetryPacket | None = None,
    ) -> None:
        pkt = telemetry or self._latest_telemetry
        tilt_state = (
            ("DETECTED" if pkt.tilt_detected else "CLEAR")
            if pkt is not None
            else "UNKNOWN"
        )
        robot_status = (
            f"{pkt.motor_status} ({pkt.direction})"
            if pkt is not None
            else "DISCONNECTED"
        )
        servo_status = pkt.servo_status if pkt is not None else "UNKNOWN"
        self._events.append(
            {
                "timestamp": datetime.now(),
                "event_type": event_type,
                "tilt_state": tilt_state,
                "robot_status": robot_status,
                "servo_status": servo_status,
                "description": description,
            }
        )
