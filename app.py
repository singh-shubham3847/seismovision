"""SEISMOVISION — MVP Dashboard for ESP32 Robotic Seismograph Prototype."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import streamlit as st
import streamlit.components.v1 as components

from components.event_log import (
    append_event,
    create_session_id,
    events_to_dataframe,
    filter_events_df,
    save_session_csv,
)
from components.grid_tracker import (
    init_grid_state,
    record_grid_tilt_event,
    render_grid_tracker,
    select_grid_cell,
)
from components.robot_control import (
    render_robot_control_panel,
    render_servo_probe_panel,
)
from components.sensor_monitor import render_sensor_monitor
from config import (
    APP_SUBTITLE,
    APP_TITLE,
    APP_VERSION,
    COMMAND_BACKWARD,
    COMMAND_FORWARD,
    COMMAND_LEFT,
    COMMAND_PROBE_DOWN,
    COMMAND_PROBE_UP,
    COMMAND_RIGHT,
    COMMAND_STOP,
    DEFAULT_BAUD_RATE,
    DEFAULT_GRID_POSITION,
    EVENT_TYPES,
    SESSIONS_DIR,
    SERVO_COMMANDS,
    SUPPORTED_BAUD_RATES,
    UI_REFRESH_INTERVAL_SEC,
)
from hardware.protocol import format_uptime_ms
from hardware.serial_manager import SerialManager


CUSTOM_CSS = """
<style>
    .block-container {
        padding-top: 1.1rem;
        padding-bottom: 1.5rem;
        max-width: 1420px;
    }
    .sv-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 0.75rem 1.1rem;
        background: linear-gradient(135deg, #111823 0%, #151F2E 100%);
        border: 1px solid #233246;
        border-radius: 10px;
        margin-bottom: 0.85rem;
    }
    .sv-title {
        font-size: 1.45rem;
        font-weight: 700;
        letter-spacing: 0.08em;
        color: #F0F6FC;
        margin: 0;
    }
    .sv-subtitle {
        font-size: 0.82rem;
        color: #8B9EB3;
        margin-top: 2px;
    }
    .sv-section-header {
        font-size: 0.78rem;
        font-weight: 700;
        letter-spacing: 0.09em;
        color: #9FB0C3;
        border-bottom: 1px solid #223042;
        padding-bottom: 0.35rem;
        margin: 0.6rem 0 0.65rem 0;
    }
    .sv-card {
        background: #131A24;
        border: 1px solid #223042;
        border-radius: 8px;
        padding: 0.75rem 0.95rem;
        margin-bottom: 0.65rem;
    }
    .sv-kv-row {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(125px, 1fr));
        gap: 0.75rem;
        align-items: center;
    }
    .sv-label {
        font-size: 0.68rem;
        font-weight: 600;
        letter-spacing: 0.07em;
        color: #7D91A8;
        display: block;
    }
    .sv-value {
        font-family: "Consolas", "Courier New", monospace;
        font-size: 0.98rem;
        font-weight: 600;
        color: #E6EDF3;
        margin-top: 2px;
    }
    .sv-emerald { color: #10B981 !important; }
    .sv-cyan { color: #06B6D4 !important; }
    .sv-amber { color: #F59E0B !important; }
    .sv-red { color: #EF4444 !important; }
    .sv-muted { color: #7D91A8 !important; }

    .sv-pill {
        display: inline-block;
        padding: 0.18rem 0.62rem;
        border-radius: 999px;
        font-family: "Consolas", "Courier New", monospace;
        font-size: 0.78rem;
        font-weight: 700;
        letter-spacing: 0.05em;
    }
    .sv-pill-green { background: rgba(16, 185, 129, 0.16); color: #34D399; border: 1px solid rgba(16, 185, 129, 0.45); }
    .sv-pill-amber { background: rgba(245, 158, 11, 0.18); color: #FBBF24; border: 1px solid rgba(245, 158, 11, 0.55); }
    .sv-pill-red { background: rgba(239, 68, 68, 0.18); color: #F87171; border: 1px solid rgba(239, 68, 68, 0.55); }
    .sv-pill-cyan { background: rgba(6, 182, 212, 0.16); color: #22D3EE; border: 1px solid rgba(6, 182, 212, 0.5); }
    .sv-pill-muted { background: rgba(125, 145, 168, 0.14); color: #9FB0C3; border: 1px solid rgba(125, 145, 168, 0.35); }

    .sv-badge {
        display: inline-block;
        padding: 0.1rem 0.45rem;
        border-radius: 4px;
        font-size: 0.68rem;
        font-weight: 700;
        margin-left: 0.4rem;
        vertical-align: middle;
    }
    .sv-badge-demo {
        background: rgba(245, 158, 11, 0.2);
        color: #FBBF24;
        border: 1px solid rgba(245, 158, 11, 0.5);
    }
    .sv-demo-banner {
        background: rgba(245, 158, 11, 0.12);
        border: 1px solid rgba(245, 158, 11, 0.45);
        color: #FCD34D;
        padding: 0.55rem 0.9rem;
        border-radius: 8px;
        font-size: 0.85rem;
        margin-bottom: 0.8rem;
    }
    .sv-empty-chart {
        background: #0E141D;
        border: 1px dashed #253549;
        border-radius: 8px;
        padding: 2.2rem 1rem;
        text-align: center;
        color: #7D91A8;
        font-size: 0.86rem;
    }
    .sv-stop-wrap button {
        background-color: #DC2626 !important;
        border-color: #EF4444 !important;
        color: #FFFFFF !important;
        font-weight: 700 !important;
    }
    .sv-stop-wrap button:hover {
        background-color: #B91C1C !important;
        border-color: #F87171 !important;
    }
</style>
"""


def _init_session_state() -> None:
    if "serial_manager" not in st.session_state:
        st.session_state["serial_manager"] = SerialManager()
    if "session_id" not in st.session_state:
        st.session_state["session_id"] = create_session_id()
    if "demo_mode" not in st.session_state:
        st.session_state["demo_mode"] = False
    if "current_grid" not in st.session_state:
        st.session_state["current_grid"] = DEFAULT_GRID_POSITION
    if "grid_state" not in st.session_state:
        st.session_state["grid_state"] = init_grid_state()
        select_grid_cell(st.session_state["grid_state"], DEFAULT_GRID_POSITION)
    if "event_log" not in st.session_state:
        st.session_state["event_log"] = []
        append_event(
            st.session_state["event_log"],
            event_type="SESSION",
            grid_position=DEFAULT_GRID_POSITION,
            tilt_state="UNKNOWN",
            robot_status="DISCONNECTED",
            servo_status="UNKNOWN",
            description=f"Session {st.session_state['session_id']} initialized.",
        )
    if "tilt_history" not in st.session_state:
        st.session_state["tilt_history"] = []
    if "total_tilt_events" not in st.session_state:
        st.session_state["total_tilt_events"] = 0
    if "latest_tilt_event_ts" not in st.session_state:
        st.session_state["latest_tilt_event_ts"] = None
    if "demo_state" not in st.session_state:
        st.session_state["demo_state"] = _build_initial_demo_state()
    if "demo_initialized" not in st.session_state:
        st.session_state["demo_initialized"] = False


def _build_initial_demo_state() -> dict[str, Any]:
    return {
        "motor_status": "STOPPED",
        "direction": "NONE",
        "tilt_detected": False,
        "servo_status": "RAISED",
        "servo_command_status": "ACK OK (DEMO)",
        "last_servo_op_time": datetime.now(),
        "uptime_ms": 42000,
    }


def _seed_demo_samples() -> None:
    """Load explicit, static DEMO sample state & log entries for offline UI preview."""
    now = datetime.now()
    st.session_state["demo_state"] = {
        "motor_status": "STOPPED",
        "direction": "NONE",
        "tilt_detected": False,
        "servo_status": "RAISED",
        "servo_command_status": "ACK OK (DEMO)",
        "last_servo_op_time": now - timedelta(seconds=12),
        "uptime_ms": 42000,
    }
    st.session_state["current_grid"] = "B3"
    grid = init_grid_state()
    select_grid_cell(grid, "A1", now - timedelta(seconds=45))
    select_grid_cell(grid, "B2", now - timedelta(seconds=30))
    record_grid_tilt_event(grid, "B2", now - timedelta(seconds=24))
    select_grid_cell(grid, "B3", now - timedelta(seconds=15))
    st.session_state["grid_state"] = grid
    st.session_state["total_tilt_events"] = 1
    st.session_state["latest_tilt_event_ts"] = now - timedelta(seconds=24)
    st.session_state["tilt_history"] = [
        {"timestamp": now - timedelta(seconds=40), "detected": False, "grid": "A1"},
        {"timestamp": now - timedelta(seconds=24), "detected": True, "grid": "B2"},
        {"timestamp": now - timedelta(seconds=20), "detected": False, "grid": "B2"},
    ]
    st.session_state["event_log"] = []
    append_event(
        st.session_state["event_log"],
        event_type="DEMO",
        grid_position="A1",
        tilt_state="CLEAR",
        robot_status="STOPPED (NONE)",
        servo_status="RAISED",
        description="[DEMO] Sample session initialized (static interface preview).",
        timestamp=now - timedelta(seconds=45),
    )
    append_event(
        st.session_state["event_log"],
        event_type="DEMO",
        grid_position="B2",
        tilt_state="DETECTED",
        robot_status="STOPPED (NONE)",
        servo_status="LOWERED",
        description="[DEMO] Sample binary tilt switch transition: DETECTED.",
        timestamp=now - timedelta(seconds=24),
    )
    append_event(
        st.session_state["event_log"],
        event_type="DEMO",
        grid_position="B3",
        tilt_state="CLEAR",
        robot_status="STOPPED (NONE)",
        servo_status="RAISED",
        description="[DEMO] Operator manually selected grid B3.",
        timestamp=now - timedelta(seconds=15),
    )


def _reset_session() -> None:
    st.session_state["session_id"] = create_session_id()
    st.session_state["current_grid"] = DEFAULT_GRID_POSITION
    st.session_state["grid_state"] = init_grid_state()
    select_grid_cell(st.session_state["grid_state"], DEFAULT_GRID_POSITION)
    st.session_state["event_log"] = []
    st.session_state["tilt_history"] = []
    st.session_state["total_tilt_events"] = 0
    st.session_state["latest_tilt_event_ts"] = None
    st.session_state["confirm_clear_log"] = False
    st.session_state["last_saved_csv"] = None
    append_event(
        st.session_state["event_log"],
        event_type="SESSION",
        grid_position=DEFAULT_GRID_POSITION,
        tilt_state="UNKNOWN",
        robot_status="DISCONNECTED",
        servo_status="UNKNOWN",
        description=f"New experiment session {st.session_state['session_id']} started.",
    )


def _sync_serial_events() -> None:
    """Drain queued events from SerialManager into Streamlit session state."""
    if st.session_state.get("demo_mode", False):
        return

    mgr: SerialManager = st.session_state["serial_manager"]
    events = mgr.drain_events()
    current_grid = st.session_state["current_grid"]

    for ev in events:
        ts: datetime = ev["timestamp"]
        ev_type: str = ev["event_type"]
        tilt_state: str = ev["tilt_state"]

        if ev_type == "TILT_EVENT":
            detected = tilt_state == "DETECTED"
            st.session_state["tilt_history"].append(
                {
                    "timestamp": ts,
                    "detected": detected,
                    "grid": current_grid,
                }
            )
            if detected:
                st.session_state["total_tilt_events"] += 1
                st.session_state["latest_tilt_event_ts"] = ts
                record_grid_tilt_event(
                    st.session_state["grid_state"], current_grid, ts
                )

        append_event(
            st.session_state["event_log"],
            event_type=ev_type,
            grid_position=current_grid,
            tilt_state=tilt_state,
            robot_status=ev["robot_status"],
            servo_status=ev["servo_status"],
            description=ev["description"],
            timestamp=ts,
        )


def _handle_command(action: str) -> None:
    current_grid = st.session_state["current_grid"]
    if st.session_state.get("demo_mode", False):
        demo = st.session_state["demo_state"]
        now = datetime.now()
        if action in {COMMAND_FORWARD, COMMAND_BACKWARD, COMMAND_LEFT, COMMAND_RIGHT}:
            demo["motor_status"] = "MOVING"
            demo["direction"] = action
        elif action == COMMAND_STOP:
            demo["motor_status"] = "STOPPED"
            demo["direction"] = "NONE"
        elif action == COMMAND_PROBE_UP:
            demo["servo_status"] = "RAISED"
            demo["servo_command_status"] = "ACK OK (DEMO)"
            demo["last_servo_op_time"] = now
        elif action == COMMAND_PROBE_DOWN:
            demo["servo_status"] = "LOWERED"
            demo["servo_command_status"] = "ACK OK (DEMO)"
            demo["last_servo_op_time"] = now

        append_event(
            st.session_state["event_log"],
            event_type="DEMO",
            grid_position=current_grid,
            tilt_state="DETECTED" if demo["tilt_detected"] else "CLEAR",
            robot_status=f"{demo['motor_status']} ({demo['direction']})",
            servo_status=demo["servo_status"],
            description=f"[DEMO] Executed command: {action}",
            timestamp=now,
        )
        return

    mgr: SerialManager = st.session_state["serial_manager"]
    ok, msg = mgr.send_command(action)
    snap = mgr.get_snapshot()
    pkt = snap["telemetry"]
    tilt_state = (
        ("DETECTED" if pkt.tilt_detected else "CLEAR")
        if pkt is not None
        else "UNKNOWN"
    )
    robot_status = (
        f"{pkt.motor_status} ({pkt.direction})" if pkt is not None else "DISCONNECTED"
    )
    servo_status = pkt.servo_status if pkt is not None else "UNKNOWN"
    ev_type = "SERVO" if action in SERVO_COMMANDS else "COMMAND"
    if not ok:
        ev_type = "ERROR"

    append_event(
        st.session_state["event_log"],
        event_type=ev_type,
        grid_position=current_grid,
        tilt_state=tilt_state,
        robot_status=robot_status,
        servo_status=servo_status,
        description=msg,
    )


def _handle_grid_select(coord: str) -> None:
    st.session_state["current_grid"] = coord
    select_grid_cell(st.session_state["grid_state"], coord)

    is_demo = st.session_state.get("demo_mode", False)
    if is_demo:
        demo = st.session_state["demo_state"]
        tilt_state = "DETECTED" if demo["tilt_detected"] else "CLEAR"
        robot_status = f"{demo['motor_status']} ({demo['direction']})"
        servo_status = demo["servo_status"]
    else:
        snap = st.session_state["serial_manager"].get_snapshot()
        pkt = snap["telemetry"]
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

    append_event(
        st.session_state["event_log"],
        event_type="GRID_SELECT",
        grid_position=coord,
        tilt_state=tilt_state,
        robot_status=robot_status,
        servo_status=servo_status,
        description=f"{'[DEMO] ' if is_demo else ''}Operator selected grid position {coord}.",
    )


def _render_header_and_connection() -> None:
    st.markdown(
        f"""
        <div class="sv-header">
            <div>
                <div class="sv-title">{APP_TITLE}</div>
                <div class="sv-subtitle">{APP_SUBTITLE}</div>
            </div>
            <div style="text-align:right;">
                <span class="sv-pill sv-pill-cyan">{APP_VERSION}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    mgr: SerialManager = st.session_state["serial_manager"]
    snap = mgr.get_snapshot()
    conn_state = snap["connection_state"]
    is_connected_or_recovering = conn_state in {
        "CONNECTED",
        "CONNECTING",
        "RECONNECTING",
        "TIMEOUT",
    }

    ports = SerialManager.list_ports()
    port_options = [p.device for p in ports]
    port_labels = {p.device: f"{p.device} — {p.description}" for p in ports}

    c1, c2, c3, c4, c5, c6, c7 = st.columns([2.2, 1.0, 1.1, 1.1, 1.1, 1.2, 1.1])

    with c1:
        if port_options:
            selected_port = st.selectbox(
                "ESP32 Serial Port",
                options=port_options,
                format_func=lambda x: port_labels.get(x, x),
                disabled=is_connected_or_recovering or st.session_state["demo_mode"],
                key="selected_serial_port",
            )
        else:
            selected_port = None
            st.selectbox(
                "ESP32 Serial Port",
                options=["No COM ports detected"],
                disabled=True,
                key="selected_serial_port_empty",
            )

    with c2:
        baud_rate = st.selectbox(
            "Baud Rate",
            options=SUPPORTED_BAUD_RATES,
            index=SUPPORTED_BAUD_RATES.index(DEFAULT_BAUD_RATE),
            disabled=is_connected_or_recovering or st.session_state["demo_mode"],
            key="selected_baud_rate",
        )

    with c3:
        st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
        if st.button("Refresh Ports", use_container_width=True, key="btn_refresh_ports"):
            st.rerun()

    with c4:
        st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
        if not is_connected_or_recovering:
            if st.button(
                "Connect ESP32",
                type="primary",
                use_container_width=True,
                disabled=(selected_port is None) or st.session_state["demo_mode"],
                key="btn_connect",
            ):
                auto_reconn = st.session_state.get("auto_reconnect_chk", True)
                ok, msg = mgr.connect(
                    selected_port, baud_rate=baud_rate, auto_reconnect=auto_reconn
                )
                _sync_serial_events()
                if not ok:
                    st.error(msg)
                st.rerun()
        else:
            if st.button(
                "Disconnect",
                use_container_width=True,
                key="btn_disconnect",
            ):
                mgr.disconnect()
                _sync_serial_events()
                st.rerun()

    with c5:
        st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
        st.checkbox(
            "Auto-Reconnect",
            value=True,
            disabled=is_connected_or_recovering,
            key="auto_reconnect_chk",
        )

    with c6:
        st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
        demo_on = st.toggle(
            "Demo Mode",
            value=st.session_state["demo_mode"],
            key="toggle_demo_mode",
            help="Preview dashboard layout with explicitly labelled DEMO sample state.",
        )
        if demo_on != st.session_state["demo_mode"]:
            st.session_state["demo_mode"] = demo_on
            if demo_on:
                if is_connected_or_recovering:
                    mgr.disconnect()
                _seed_demo_samples()
            else:
                _reset_session()
            st.rerun()

    with c7:
        st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
        if st.button("New Session", use_container_width=True, key="btn_new_session"):
            if st.session_state["demo_mode"]:
                _seed_demo_samples()
            else:
                _reset_session()
            st.rerun()

    if st.session_state["demo_mode"]:
        st.markdown(
            '<div class="sv-demo-banner"><strong>DEMO MODE ACTIVE:</strong> '
            "Displaying static sample interface states for UI preview. "
            "No live ESP32 hardware is connected.</div>",
            unsafe_allow_html=True,
        )


def _render_overview_panel(snap: dict[str, Any], is_demo: bool) -> None:
    badge = '<span class="sv-badge sv-badge-demo">DEMO</span>' if is_demo else ""
    st.markdown(
        f'<div class="sv-section-header">A. SYSTEM OVERVIEW PANEL {badge}</div>',
        unsafe_allow_html=True,
    )

    if is_demo:
        demo = st.session_state["demo_state"]
        conn_pill = '<span class="sv-pill sv-pill-amber">DEMO MODE</span>'
        port_str = "SIMULATED (SAMPLE)"
        sys_status = '<span class="sv-amber">DEMO PREVIEW</span>'
        move_str = f"{demo['motor_status']} ({demo['direction']})"
        uptime_str = format_uptime_ms(demo["uptime_ms"])
    else:
        state = snap["connection_state"]
        pkt = snap["telemetry"]
        if state == "CONNECTED":
            conn_pill = '<span class="sv-pill sv-pill-green">CONNECTED</span>'
            sys_status = '<span class="sv-emerald">ONLINE</span>'
        elif state in {"RECONNECTING", "CONNECTING"}:
            conn_pill = f'<span class="sv-pill sv-pill-amber">{state}</span>'
            sys_status = '<span class="sv-amber">RECOVERING</span>'
        elif state in {"TIMEOUT", "ERROR"}:
            conn_pill = f'<span class="sv-pill sv-pill-red">{state}</span>'
            sys_status = '<span class="sv-red">COMM LOSS — SAFE STOP</span>'
        else:
            conn_pill = '<span class="sv-pill sv-pill-muted">DISCONNECTED</span>'
            sys_status = '<span class="sv-muted">STANDBY</span>'

        port_str = (
            f"{snap['port']} @ {snap['baud_rate']} baud"
            if snap["port"] and state != "DISCONNECTED"
            else "Not Connected"
        )
        move_str = (
            f"{pkt.motor_status} ({pkt.direction})"
            if pkt is not None
            else "NO TELEMETRY"
        )
        uptime_str = format_uptime_ms(pkt.uptime_ms if pkt is not None else None)

    st.markdown(
        f"""
        <div class="sv-card">
            <div class="sv-kv-row">
                <div>
                    <span class="sv-label">ESP32 CONNECTION</span>
                    <div style="margin-top:4px;">{conn_pill}</div>
                </div>
                <div>
                    <span class="sv-label">SERIAL PORT &amp; BAUD</span>
                    <div class="sv-value">{port_str}</div>
                </div>
                <div>
                    <span class="sv-label">SYSTEM OPERATING STATUS</span>
                    <div class="sv-value">{sys_status}</div>
                </div>
                <div>
                    <span class="sv-label">ROBOT MOVEMENT STATUS</span>
                    <div class="sv-value">{move_str}</div>
                </div>
                <div>
                    <span class="sv-label">EXPERIMENT SESSION</span>
                    <div class="sv-value sv-cyan">{st.session_state['session_id']}</div>
                </div>
                <div>
                    <span class="sv-label">ESP32 UPTIME</span>
                    <div class="sv-value">{uptime_str}</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not is_demo and snap.get("last_error"):
        st.error(f"Hardware / Serial Status: {snap['last_error']}")


@st.fragment(run_every=UI_REFRESH_INTERVAL_SEC)
def _render_live_telemetry_workspace() -> None:
    _sync_serial_events()
    is_demo = st.session_state["demo_mode"]
    mgr: SerialManager = st.session_state["serial_manager"]
    snap = mgr.get_snapshot()

    _render_overview_panel(snap, is_demo)

    if is_demo:
        demo = st.session_state["demo_state"]
        controls_enabled = True
        motor_status = demo["motor_status"]
        direction = demo["direction"]
        tilt_state = "DETECTED" if demo["tilt_detected"] else "CLEAR"
        sensor_comm = "DEMO"
        servo_status = demo["servo_status"]
        servo_cmd_status = demo["servo_command_status"]
        last_servo_time = demo["last_servo_op_time"]
    else:
        pkt = snap["telemetry"]
        controls_enabled = snap["connection_state"] == "CONNECTED"
        motor_status = pkt.motor_status if pkt else "DISCONNECTED"
        direction = pkt.direction if pkt else "NONE"
        tilt_state = (
            ("DETECTED" if pkt.tilt_detected else "CLEAR") if pkt else "NO DATA"
        )
        sensor_comm = (
            "ACTIVE"
            if snap["connection_state"] == "CONNECTED" and pkt is not None
            else snap["connection_state"]
        )
        servo_status = pkt.servo_status if pkt else "UNKNOWN"
        servo_cmd_status = snap["servo_command_status"]
        last_servo_time = snap["last_servo_op_time"]

    left_col, right_col = st.columns([1.05, 1.35], gap="large")

    with left_col:
        render_robot_control_panel(
            controls_enabled=controls_enabled,
            is_demo=is_demo,
            motor_status=motor_status,
            direction=direction,
            on_command=_handle_command,
        )
        render_servo_probe_panel(
            controls_enabled=controls_enabled,
            is_demo=is_demo,
            servo_status=servo_status,
            servo_command_status=servo_cmd_status,
            last_servo_op_time=last_servo_time,
            on_command=_handle_command,
        )

    with right_col:
        render_sensor_monitor(
            tilt_state=tilt_state,
            latest_event_ts=st.session_state["latest_tilt_event_ts"],
            total_events=st.session_state["total_tilt_events"],
            comm_status=sensor_comm,
            tilt_history=st.session_state["tilt_history"],
            is_demo=is_demo,
        )
        render_grid_tracker(
            current_cell=st.session_state["current_grid"],
            grid_state=st.session_state["grid_state"],
            is_demo=is_demo,
            on_select=_handle_grid_select,
        )


@st.fragment(run_every=UI_REFRESH_INTERVAL_SEC)
def _render_live_event_table() -> None:
    _sync_serial_events()
    is_demo = st.session_state["demo_mode"]
    df = events_to_dataframe(st.session_state["event_log"])

    filtered_df = filter_events_df(
        df,
        event_types=st.session_state.get("log_filter_types", []),
        grid_positions=st.session_state.get("log_filter_grids", []),
        tilt_states=st.session_state.get("log_filter_tilts", []),
        search_text=st.session_state.get("log_filter_search", ""),
    )
    display_df = filtered_df.iloc[::-1].reset_index(drop=True)

    st.caption(
        f"Showing **{len(display_df)}** of **{len(df)}** logged events"
        + (" — **[DEMO DATA]**" if is_demo else "")
    )

    st.dataframe(
        display_df,
        use_container_width=True,
        height=270,
        hide_index=True,
        column_config={
            "Timestamp": st.column_config.TextColumn("Timestamp", width="medium"),
            "Event Type": st.column_config.TextColumn("Event Type", width="small"),
            "Grid Position": st.column_config.TextColumn("Grid", width="small"),
            "Tilt Sensor State": st.column_config.TextColumn("Tilt Sensor", width="small"),
            "Robot Status": st.column_config.TextColumn("Robot Status", width="medium"),
            "Servo State": st.column_config.TextColumn("Servo", width="small"),
            "Description": st.column_config.TextColumn("Description", width="large"),
        },
    )


def _render_event_log_section() -> None:
    st.markdown(
        '<div class="sv-section-header">F. EXPERIMENT EVENT LOG &amp; G. DATA EXPORT</div>',
        unsafe_allow_html=True,
    )

    df_all = events_to_dataframe(st.session_state["event_log"])

    fcol1, fcol2, fcol3, fcol4 = st.columns([1.3, 1.1, 1.1, 1.5])
    with fcol1:
        available_types = sorted(
            set(EVENT_TYPES) | set(df_all["Event Type"].dropna().unique().tolist())
        )
        st.multiselect(
            "Event Type",
            options=available_types,
            default=[],
            placeholder="All types",
            key="log_filter_types",
        )
    with fcol2:
        available_grids = sorted(df_all["Grid Position"].dropna().unique().tolist())
        st.multiselect(
            "Grid Position",
            options=available_grids,
            default=[],
            placeholder="All cells",
            key="log_filter_grids",
        )
    with fcol3:
        available_tilts = sorted(df_all["Tilt Sensor State"].dropna().unique().tolist())
        st.multiselect(
            "Tilt State",
            options=available_tilts,
            default=[],
            placeholder="All states",
            key="log_filter_tilts",
        )
    with fcol4:
        st.text_input(
            "Search Description",
            value="",
            placeholder="Filter text...",
            key="log_filter_search",
        )

    _render_live_event_table()

    # Export and Clear Log actions
    is_demo = st.session_state["demo_mode"]
    session_id = st.session_state["session_id"]
    csv_bytes = df_all.to_csv(index=False).encode("utf-8")
    filename = f"seismovision_{session_id}{'_DEMO' if is_demo else ''}.csv"

    ecol1, ecol2, ecol3, ecol4 = st.columns([1.4, 1.4, 1.2, 2.0])
    with ecol1:
        st.download_button(
            label="Export Session CSV",
            data=csv_bytes,
            file_name=filename,
            mime="text/csv",
            use_container_width=True,
            disabled=df_all.empty,
            key="btn_download_csv",
        )
    with ecol2:
        if st.button(
            "Save CSV to Sessions",
            use_container_width=True,
            disabled=df_all.empty,
            key="btn_save_session_disk",
        ):
            saved_path = save_session_csv(
                df_all, f"{session_id}{'_DEMO' if is_demo else ''}", SESSIONS_DIR
            )
            st.session_state["last_saved_csv"] = str(saved_path)
    with ecol3:
        if not st.session_state.get("confirm_clear_log", False):
            if st.button(
                "Clear Log",
                use_container_width=True,
                disabled=df_all.empty,
                key="btn_request_clear_log",
            ):
                st.session_state["confirm_clear_log"] = True
                st.rerun()
    with ecol4:
        if st.session_state.get("confirm_clear_log", False):
            c_yes, c_no = st.columns(2)
            with c_yes:
                if st.button(
                    "Confirm Clear",
                    type="primary",
                    use_container_width=True,
                    key="btn_confirm_clear_log",
                ):
                    st.session_state["confirm_clear_log"] = False
                    st.session_state["event_log"] = []
                    st.session_state["tilt_history"] = []
                    st.session_state["total_tilt_events"] = 0
                    st.session_state["latest_tilt_event_ts"] = None
                    st.rerun()
            with c_no:
                if st.button(
                    "Cancel",
                    use_container_width=True,
                    key="btn_cancel_clear_log",
                ):
                    st.session_state["confirm_clear_log"] = False
                    st.rerun()
        elif st.session_state.get("last_saved_csv"):
            st.caption(f"Saved: `{Path(st.session_state['last_saved_csv']).name}`")


def main() -> None:
    st.set_page_config(
        page_title=f"{APP_TITLE} — ESP32 Robotic Seismograph",
        page_icon="🛰️",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    _init_session_state()
    _render_header_and_connection()
    _render_live_telemetry_workspace()
    _render_event_log_section()

    # Keep keyboard state synchronized smoothly outside the 500ms fragment loop
    if st.session_state.get("demo_mode", False):
        DemoOrLiveReady = True
    else:
        DemoOrLiveReady = (
            st.session_state["serial_manager"].get_snapshot()["connection_state"]
            == "CONNECTED"
        )
    if DemoOrLiveReady and st.session_state.get("enable_keyboard_shortcuts", True):
        components.html(
            "<script>if(window.parent&&window.parent.document){window.parent.document.__svShortcutsActive=true;}</script>",
            height=0,
        )
    else:
        components.html(
            "<script>if(window.parent&&window.parent.document){window.parent.document.__svShortcutsActive=false;}</script>",
            height=0,
        )


if __name__ == "__main__":
    main()
