"""Automated tests for SEISMOVISION protocol, serial manager, state, and dashboard."""

from __future__ import annotations

import json
import queue
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from components.event_log import (  # noqa: E402
    append_event,
    events_to_dataframe,
    filter_events_df,
    save_session_csv,
)
from components.grid_tracker import (  # noqa: E402
    init_grid_state,
    record_grid_tilt_event,
    select_grid_cell,
)
from config import GRID_COORDINATES, VALID_COMMANDS  # noqa: E402
from hardware.protocol import (  # noqa: E402
    build_command,
    format_uptime_ms,
    parse_serial_line,
)
from hardware.serial_manager import SerialManager  # noqa: E402


class FakeSerialPort:
    """In-memory fake pyserial port for deterministic unit tests."""

    def __init__(self, incoming_lines: list[bytes] | None = None, fail_open: bool = False):
        if fail_open:
            raise OSError("Simulated COM port unavailable")
        self.is_open = True
        self.written: list[bytes] = []
        self._rx: queue.Queue[bytes] = queue.Queue()
        for line in incoming_lines or []:
            self._rx.put(line)

    def push_line(self, text: str) -> None:
        self._rx.put((text.rstrip("\n") + "\n").encode("utf-8"))

    def readline(self) -> bytes:
        if not self.is_open:
            raise OSError("Port closed")
        try:
            return self._rx.get(timeout=0.05)
        except queue.Empty:
            return b""

    def write(self, data: bytes) -> int:
        if not self.is_open:
            raise OSError("Port closed")
        self.written.append(data)
        return len(data)

    def flush(self) -> None:
        pass

    def close(self) -> None:
        self.is_open = False


# ---------------------------------------------------------------------------
# Protocol Tests
# ---------------------------------------------------------------------------
def test_build_command_valid_and_invalid():
    for cmd in VALID_COMMANDS:
        wire = build_command(cmd.lower())
        assert wire.endswith("\n")
        assert wire.count("\n") == 1
        parsed = json.loads(wire)
        assert parsed == {"type": "command", "action": cmd}

    with pytest.raises(ValueError):
        build_command("JUMP")
    with pytest.raises(ValueError):
        build_command("")


def test_parse_telemetry_valid_and_invalid():
    line = (
        '{"type":"telemetry","motor_status":"MOVING","direction":"FORWARD",'
        '"tilt_detected":true,"servo_status":"LOWERED","uptime_ms":12345}'
    )
    res = parse_serial_line(line)
    assert res.ok is True
    assert res.packet_type == "telemetry"
    assert res.telemetry is not None
    assert res.telemetry.motor_status == "MOVING"
    assert res.telemetry.direction == "FORWARD"
    assert res.telemetry.tilt_detected is True
    assert res.telemetry.servo_status == "LOWERED"
    assert res.telemetry.uptime_ms == 12345

    # Invalid JSON
    bad_json = parse_serial_line("{not valid json")
    assert bad_json.ok is False
    assert "Invalid JSON" in (bad_json.parse_error or "")

    # Missing required field
    missing = parse_serial_line('{"type":"telemetry","motor_status":"STOPPED"}')
    assert missing.ok is False
    assert "Missing telemetry fields" in (missing.parse_error or "")

    # Boolean passed for uptime_ms must be rejected
    bool_uptime = parse_serial_line(
        '{"type":"telemetry","motor_status":"STOPPED","direction":"NONE",'
        '"tilt_detected":false,"servo_status":"RAISED","uptime_ms":true}'
    )
    assert bool_uptime.ok is False

    # Ack & error
    ack = parse_serial_line('{"type":"ack","action":"PROBE_UP","status":"OK"}')
    assert ack.ok is True
    assert ack.packet_type == "ack"
    assert ack.ack_action == "PROBE_UP"

    err = parse_serial_line('{"type":"error","message":"Unknown command"}')
    assert err.ok is True
    assert err.packet_type == "error"
    assert err.error_message == "Unknown command"


def test_format_uptime_ms():
    assert format_uptime_ms(None) == "--:--:--"
    assert format_uptime_ms(0) == "00:00:00"
    assert format_uptime_ms(12_000) == "00:00:12"
    assert format_uptime_ms(3_665_000) == "01:01:05"


# ---------------------------------------------------------------------------
# SerialManager Tests
# ---------------------------------------------------------------------------
def test_serial_manager_telemetry_commands_and_safe_stop():
    fake_port = FakeSerialPort()

    def factory(**_kwargs):
        return fake_port

    mgr = SerialManager(
        serial_factory=factory,
        telemetry_timeout_sec=1.5,
        reconnect_interval_sec=0.5,
    )
    try:
        ok, _ = mgr.connect("COM9", baud_rate=115200, auto_reconnect=True)
        assert ok is True

        fake_port.push_line(
            '{"type":"telemetry","motor_status":"STOPPED","direction":"NONE",'
            '"tilt_detected":false,"servo_status":"RAISED","uptime_ms":1000}'
        )
        fake_port.push_line(
            '{"type":"telemetry","motor_status":"MOVING","direction":"FORWARD",'
            '"tilt_detected":true,"servo_status":"RAISED","uptime_ms":1250}'
        )
        fake_port.push_line("{broken_json")

        time.sleep(0.25)
        snap = mgr.get_snapshot()
        assert snap["connection_state"] == "CONNECTED"
        assert snap["packets_received"] == 2
        assert snap["invalid_json_count"] == 1
        assert snap["telemetry"] is not None
        assert snap["telemetry"].tilt_detected is True

        events = mgr.drain_events()
        types = [e["event_type"] for e in events]
        assert "CONNECTION" in types
        assert "TILT_EVENT" in types
        assert "ERROR" in types

        sent, _ = mgr.send_command("FORWARD")
        assert sent is True
        assert any(b'"action":"FORWARD"' in w for w in fake_port.written)

        # Manual disconnect must send STOP prior to closing
        mgr.disconnect()
        assert any(b'"action":"STOP"' in w for w in fake_port.written)
        assert fake_port.is_open is False
        assert mgr.get_snapshot()["connection_state"] == "DISCONNECTED"
        assert mgr.get_snapshot()["telemetry"] is None
    finally:
        mgr.shutdown()


def test_serial_manager_timeout_triggers_safe_stop_and_reconnect():
    ports_created: list[FakeSerialPort] = []

    def factory(**_kwargs):
        initial_lines = []
        if len(ports_created) >= 1:
            # Reconnected port immediately resumes ESP32 telemetry
            initial_lines.append(
                b'{"type":"telemetry","motor_status":"STOPPED","direction":"NONE",'
                b'"tilt_detected":false,"servo_status":"RAISED","uptime_ms":200}\n'
            )
        port = FakeSerialPort(incoming_lines=initial_lines)
        ports_created.append(port)
        return port

    mgr = SerialManager(
        serial_factory=factory,
        telemetry_timeout_sec=0.25,
        reconnect_interval_sec=0.15,
    )
    try:
        ok, _ = mgr.connect("COM5", baud_rate=115200, auto_reconnect=True)
        assert ok is True
        assert len(ports_created) == 1

        # Wait past telemetry_timeout_sec without sending packets -> timeout + safe stop
        time.sleep(0.4)
        first_port = ports_created[0]
        assert any(b'"action":"STOP"' in w for w in first_port.written)
        events = mgr.drain_events()
        assert any(e["event_type"] == "SAFETY_STOP" for e in events)

        # Auto-reconnect should reopen a new port handle and resume CONNECTED
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            snap = mgr.get_snapshot()
            if (
                len(ports_created) >= 2
                and snap["connection_state"] == "CONNECTED"
                and snap["telemetry"] is not None
            ):
                break
            time.sleep(0.05)

        snap = mgr.get_snapshot()
        assert len(ports_created) >= 2
        assert snap["connection_state"] == "CONNECTED"
        assert snap["telemetry"] is not None
    finally:
        mgr.shutdown()


# ---------------------------------------------------------------------------
# Grid & Event Log & CSV Tests
# ---------------------------------------------------------------------------
def test_grid_tracker_state():
    grid = init_grid_state()
    assert len(grid) == 25
    assert set(grid.keys()) == set(GRID_COORDINATES)

    select_grid_cell(grid, "C4", datetime(2026, 12, 10, 12, 0, 0))
    record_grid_tilt_event(grid, "C4", datetime(2026, 12, 10, 12, 0, 5))
    assert grid["C4"]["visits"] == 1
    assert grid["C4"]["tilt_events"] == 1
    assert grid["C4"]["last_selected"] == "12:00:00"
    assert grid["C4"]["last_tilt_at"] == "12:00:05"

    with pytest.raises(ValueError):
        select_grid_cell(grid, "Z9")


def test_event_log_filtering_and_csv_export(tmp_path: Path):
    entries: list[dict] = []
    append_event(
        entries,
        event_type="CONNECTION",
        grid_position="A1",
        tilt_state="CLEAR",
        robot_status="STOPPED (NONE)",
        servo_status="RAISED",
        description="Connected COM3",
    )
    append_event(
        entries,
        event_type="TILT_EVENT",
        grid_position="B2",
        tilt_state="DETECTED",
        robot_status="MOVING (FORWARD)",
        servo_status="LOWERED",
        description="Tilt switch triggered",
    )

    df = events_to_dataframe(entries)
    assert len(df) == 2
    assert list(df.columns) == [
        "Timestamp",
        "Event Type",
        "Grid Position",
        "Tilt Sensor State",
        "Robot Status",
        "Servo State",
        "Description",
    ]

    filtered = filter_events_df(df, event_types=["TILT_EVENT"], grid_positions=["B2"])
    assert len(filtered) == 1
    assert filtered.iloc[0]["Tilt Sensor State"] == "DETECTED"

    saved_path = save_session_csv(df, "SES-TEST", sessions_dir=tmp_path)
    assert saved_path.exists()
    content = saved_path.read_text(encoding="utf-8")
    assert "Tilt switch triggered" in content
    assert "B2" in content


# ---------------------------------------------------------------------------
# Streamlit AppTest Smoke Test
# ---------------------------------------------------------------------------
def test_streamlit_app_smoke_demo_mode():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT_DIR / "app.py"), default_timeout=15)
    at.run()
    assert not at.exception

    # Toggle Demo Mode ON
    demo_toggle = next(t for t in at.toggle if t.key == "toggle_demo_mode")
    demo_toggle.set_value(True).run()
    assert not at.exception
    assert at.session_state["demo_mode"] is True

    # Click grid cell C3 and FORWARD command in Demo Mode
    c3_btn = next(b for b in at.button if b.key == "grid_btn_C3")
    c3_btn.click().run()
    assert at.session_state["current_grid"] == "C3"

    fwd_btn = next(b for b in at.button if b.key == "cmd_forward")
    fwd_btn.click().run()
    assert at.session_state["demo_state"]["motor_status"] == "MOVING"
    assert at.session_state["demo_state"]["direction"] == "FORWARD"

    stop_btn = next(b for b in at.button if b.key == "cmd_stop")
    stop_btn.click().run()
    assert at.session_state["demo_state"]["motor_status"] == "STOPPED"

    # Probe Down / Probe Up in Demo Mode
    probe_down_btn = next(b for b in at.button if b.key == "servo_panel_down")
    probe_down_btn.click().run()
    assert at.session_state["demo_state"]["servo_status"] == "LOWERED"

    probe_up_btn = next(b for b in at.button if b.key == "servo_panel_up")
    probe_up_btn.click().run()
    assert at.session_state["demo_state"]["servo_status"] == "RAISED"

    # Clear Log requires confirmation
    req_clear = next(b for b in at.button if b.key == "btn_request_clear_log")
    req_clear.click().run()
    assert at.session_state["confirm_clear_log"] is True
    assert len(at.session_state["event_log"]) > 0

    confirm_clear = next(b for b in at.button if b.key == "btn_confirm_clear_log")
    confirm_clear.click().run()
    assert at.session_state["confirm_clear_log"] is False
    assert len(at.session_state["event_log"]) == 0
