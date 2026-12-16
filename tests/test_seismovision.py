"""Automated verification suite for SEISMOVISION."""

from __future__ import annotations

import json
import queue
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from communication.connection_handler import ConnectionHandler  # noqa: E402
from communication.protocol import (  # noqa: E402
    TelemetryPacket,
    build_command,
    build_heartbeat,
    format_duration_sec,
    format_uptime_ms,
    parse_serial_line,
)
from communication.serial_manager import SerialManager  # noqa: E402
from components.event_table import filter_event_dataframe  # noqa: E402
from components.graphs import build_distance_figure, build_tilt_figure  # noqa: E402
from components.session_store import (  # noqa: E402
    dispatch_robot_command,
    events_to_dataframe,
    ingest_telemetry_packet,
    init_session_state,
    is_ir_obstacle,
    readings_to_dataframe,
    save_dataframe_csv,
)
from config import VALID_COMMANDS  # noqa: E402


class FakeSerialPort:
    """Deterministic in-memory serial port for unit and safety tests."""

    def __init__(self, incoming_lines: list[bytes] | None = None):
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
# 1. Protocol & Formatting Tests
# ---------------------------------------------------------------------------
def test_build_command_and_heartbeat():
    for cmd in VALID_COMMANDS:
        wire = build_command(cmd.lower())
        assert wire.endswith("\n")
        assert json.loads(wire) == {"type": "command", "action": cmd}

    assert json.loads(build_heartbeat()) == {"type": "heartbeat"}

    with pytest.raises(ValueError):
        build_command("TURBO")


def test_parse_telemetry_missing_and_invalid_fields():
    full = (
        '{"type":"telemetry","tilt_state":1,"distance_cm":45.6,"ir_state":0,'
        '"motor_status":"RUNNING","motor_direction":"FORWARD","servo_status":"RAISED","uptime_ms":12000}'
    )
    res = parse_serial_line(full)
    assert res.ok is True
    assert res.telemetry is not None
    assert res.telemetry.tilt_state == 1
    assert res.telemetry.distance_cm == 45.6
    assert res.telemetry.ir_state == 0
    assert res.telemetry.motor_status == "RUNNING"
    assert res.telemetry.motor_direction == "FORWARD"
    assert res.telemetry.servo_status == "RAISED"
    assert res.telemetry.uptime_ms == 12000

    # Null ultrasonic distance and missing fields handled safely without inventing values
    partial = '{"type":"telemetry","tilt_state":0,"distance_cm":null,"motor_status":"STOPPED"}'
    res2 = parse_serial_line(partial)
    assert res2.ok is True
    assert res2.telemetry is not None
    assert res2.telemetry.tilt_state == 0
    assert res2.telemetry.distance_cm is None
    assert res2.telemetry.ir_state is None
    assert res2.telemetry.servo_status == "UNKNOWN"

    # Malformed JSON ignored safely
    bad = parse_serial_line("{bad json")
    assert bad.ok is False
    assert "Invalid JSON" in (bad.parse_error or "")

    # Arduino Uno plain-text tilt mode
    assert parse_serial_line("HIGH", allow_plain_tilt=False).ok is False
    uno_hi = parse_serial_line("HIGH", allow_plain_tilt=True)
    assert uno_hi.ok is True and uno_hi.telemetry is not None and uno_hi.telemetry.tilt_state == 1
    uno_lo = parse_serial_line("NORMAL POSITION", allow_plain_tilt=True)
    assert uno_lo.ok is True and uno_lo.telemetry is not None and uno_lo.telemetry.tilt_state == 0

    assert format_uptime_ms(12000) == "00:00:12"
    assert format_duration_sec(3661) == "01:01:01"


def test_tilt_software_debounce_and_polarity():
    state: dict = {}
    init_session_state(state)
    state["tilt_active_high"] = True
    state["tilt_debounce_ms"] = 100

    t0 = datetime.now()
    def _pkt(val: int, dt_ms: int) -> TelemetryPacket:
        return TelemetryPacket(
            tilt_state=val,
            distance_cm=None,
            ir_state=None,
            motor_status="STOPPED",
            motor_direction="NONE",
            servo_status="DISABLED",
            uptime_ms=dt_ms,
            received_at=t0 + timedelta(milliseconds=dt_ms),
        )

    ingest_telemetry_packet(state, _pkt(0, 0))
    # Brief 40 ms bounce to 1 -> must NOT trigger event
    ingest_telemetry_packet(state, _pkt(1, 20))
    ingest_telemetry_packet(state, _pkt(0, 60))
    assert state["tilt_event_count"] == 0

    # Sustained 1 across >= 100 ms -> triggers 1 event
    ingest_telemetry_packet(state, _pkt(1, 200))
    ingest_telemetry_packet(state, _pkt(1, 320))
    assert state["tilt_event_count"] == 1
    assert state["latest_packet"].tilt_state == 1


# ---------------------------------------------------------------------------
# 2. SerialManager, Flood Protection, Timeout & Safe Stop Tests
# ---------------------------------------------------------------------------
def test_serial_manager_telemetry_flood_protection_and_safe_stop():
    fake = FakeSerialPort()
    mgr = SerialManager(
        serial_factory=lambda **_k: fake,
        telemetry_timeout_sec=2.0,
        heartbeat_interval_sec=0.3,
        command_min_interval_sec=0.5,
    )
    try:
        ok, _ = mgr.connect(port="COM4", baud_rate=115200, auto_reconnect=True)
        assert ok is True

        fake.push_line(
            '{"type":"telemetry","tilt_state":0,"distance_cm":33.2,"ir_state":1,'
            '"motor_status":"STOPPED","motor_direction":"NONE","servo_status":"DISABLED","uptime_ms":500}'
        )
        fake.push_line("{broken_json")
        time.sleep(0.2)

        packets = mgr.drain_telemetry()
        assert len(packets) == 1
        assert packets[0].distance_cm == 33.2

        snap = mgr.get_snapshot()
        assert snap["diagnostics"].invalid_json_count == 1

        # Repeated identical FORWARD within 0.5s should be flood-protected (throttled)
        ok1, _ = mgr.send_command("FORWARD")
        ok2, msg2 = mgr.send_command("FORWARD")
        assert ok1 is True and ok2 is True
        assert "debounced" in msg2.lower()

        # Emergency STOP is NEVER throttled
        ok_stop, _ = mgr.send_command("STOP")
        assert ok_stop is True

        fwd_writes = [w for w in fake.written if b'"action":"FORWARD"' in w]
        stop_writes = [w for w in fake.written if b'"action":"STOP"' in w]
        assert len(fwd_writes) == 1
        assert len(stop_writes) >= 1

        # Disconnect must send STOP before closing port
        mgr.disconnect()
        assert fake.is_open is False
        assert len([w for w in fake.written if b'"action":"STOP"' in w]) >= 2
    finally:
        mgr.shutdown()


def test_serial_manager_timeout_triggers_safety_stop_and_reconnect():
    created: list[FakeSerialPort] = []

    def factory(**_k):
        lines = []
        if len(created) >= 1:
            lines.append(
                b'{"type":"telemetry","tilt_state":0,"distance_cm":50.0,"ir_state":1,'
                b'"motor_status":"STOPPED","motor_direction":"NONE","servo_status":"DISABLED","uptime_ms":100}\n'
            )
        p = FakeSerialPort(incoming_lines=lines)
        created.append(p)
        return p

    mgr = SerialManager(
        serial_factory=factory,
        telemetry_timeout_sec=0.25,
        reconnect_interval_sec=0.15,
        heartbeat_interval_sec=10.0,
    )
    handler = ConnectionHandler(mgr)
    try:
        ok, _ = handler.connect(port="COM7", baud_rate=115200, auto_reconnect=True)
        assert ok is True

        time.sleep(0.4)
        assert any(b'"action":"STOP"' in w for w in created[0].written)
        events = handler.drain_events()
        assert any(e["event_type"] == "SAFETY_STOP" for e in events)

        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            snap = handler.get_snapshot()
            if len(created) >= 2 and snap["connection_state"] == "CONNECTED" and snap["telemetry"] is not None:
                break
            time.sleep(0.05)

        snap = handler.get_snapshot()
        assert len(created) >= 2
        assert snap["connection_state"] == "CONNECTED"
        assert snap["telemetry"] is not None
    finally:
        mgr.shutdown()


# ---------------------------------------------------------------------------
# 3. Tilt Edge Counting, IR Polarity, Graphs & CSV Export Tests
# ---------------------------------------------------------------------------
def test_tilt_edge_counting_ir_polarity_graphs_and_csv(tmp_path: Path):
    state: dict = {}
    init_session_state(state)
    state["ir_active_low"] = True
    state["ultrasonic_warn_cm"] = 25.0

    t0 = datetime.now() - timedelta(seconds=10)
    # 0 -> 1 (counts 1), repeated 1 (must NOT increment), 1 -> 0, 0 -> 1 (counts 2)
    samples = [
        (0, 40.0, 1, t0),
        (1, 20.0, 0, t0 + timedelta(seconds=2)),
        (1, None, 0, t0 + timedelta(seconds=4)),
        (0, 35.0, 1, t0 + timedelta(seconds=6)),
        (1, 30.0, 1, t0 + timedelta(seconds=8)),
    ]
    for tilt, dist, ir_val, ts in samples:
        ingest_telemetry_packet(
            state,
            TelemetryPacket(
                tilt_state=tilt,
                distance_cm=dist,
                ir_state=ir_val,
                motor_status="STOPPED",
                motor_direction="NONE",
                servo_status="RAISED",
                uptime_ms=1000,
                received_at=ts,
            ),
        )

    assert state["tilt_event_count"] == 2
    assert state["ir_event_count"] == 1
    assert state["us_obstacle_count"] == 1
    assert state["tilt_normal_duration_sec"] == pytest.approx(4.0, abs=0.1)
    assert state["tilt_detected_duration_sec"] == pytest.approx(4.0, abs=0.1)

    # IR polarity test
    assert is_ir_obstacle(0, True) is True
    assert is_ir_obstacle(1, True) is False
    assert is_ir_obstacle(1, False) is True
    assert is_ir_obstacle(None, True) is None

    # Graphs build cleanly
    tilt_fig = build_tilt_figure(state["readings"], window_seconds=60)
    dist_fig = build_distance_figure(state["readings"], window_seconds=60, warn_cm=25.0)
    assert tilt_fig is not None
    assert dist_fig is not None

    # CSV export exact columns and empty string for null distance
    df_read = readings_to_dataframe(state["readings"])
    assert list(df_read.columns) == [
        "timestamp",
        "tilt_state",
        "ultrasonic_distance_cm",
        "ir_state",
        "motor_status",
        "motor_direction",
        "servo_status",
    ]
    csv_path = save_dataframe_csv(df_read, "test_readings.csv", sessions_dir=tmp_path)
    assert csv_path.exists()
    lines = csv_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 6
    assert ",," in lines[3]  # null distance on 3rd sample stays empty

    # Event filtering
    df_ev = events_to_dataframe(state["event_log"])
    tilt_only = filter_event_dataframe(df_ev, category_filter="Tilt events")
    assert len(tilt_only) == 3  # two 0->1 detections + one 1->0 clear

    # Simulation command dispatch
    state["simulation_mode"] = True
    ok, _ = dispatch_robot_command(state, "FORWARD")
    assert ok is True
    assert state["sim_state"]["motor_status"] == "RUNNING"
    assert state["sim_state"]["motor_direction"] == "FORWARD"


# ---------------------------------------------------------------------------
# 4. Multipage Streamlit AppTest Smoke Check (Simulation Mode)
# ---------------------------------------------------------------------------
def test_streamlit_multipage_app_smoke():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT_DIR / "app.py"), default_timeout=20)
    at.run()
    assert not at.exception

    # Enable Simulation Mode via sidebar toggle
    sim_toggle = next(t for t in at.toggle if t.key == "sidebar_sim_toggle")
    sim_toggle.set_value(True).run()
    assert not at.exception
    assert at.session_state["simulation_mode"] is True

    # Navigate across all key pages via AppTest.switch_page
    for page_rel in [
        "pages/tilt_analysis.py",
        "pages/distance_monitoring.py",
        "pages/ir_monitoring.py",
        "pages/robot_control.py",
        "pages/event_history.py",
        "pages/data_management.py",
        "pages/settings.py",
        "pages/about.py",
        "pages/dashboard.py",
    ]:
        at.switch_page(page_rel).run()
        assert not at.exception, f"Exception on page {page_rel}: {at.exception}"
