"""Page 8: CONNECTION & HARDWARE SETTINGS."""

from __future__ import annotations

import streamlit as st

from communication.connection_handler import ConnectionHandler
from communication.serial_manager import SerialManager
from components.navigation import render_simulation_banner
from components.session_store import (
    append_event_record,
    reset_session_data,
    sync_active_telemetry,
)
from config import (
    DEFAULT_BAUD_RATE,
    DEFAULT_IR_ACTIVE_LOW,
    DEFAULT_TILT_ACTIVE_HIGH,
    DEFAULT_TILT_DEBOUNCE_MS,
    DEFAULT_ULTRASONIC_WARN_CM,
    SUPPORTED_BAUD_RATES,
)

st.markdown("## SETTINGS & CONNECTION DIAGNOSTICS")
render_simulation_banner()
sync_active_telemetry(st.session_state)

handler: ConnectionHandler = st.session_state["connection_handler"]
snap = handler.get_snapshot()
conn_state = snap["connection_state"]
is_active = conn_state in {"CONNECTED", "CONNECTING", "RECONNECTING", "TIMEOUT"}
is_sim = st.session_state["simulation_mode"]

# ---------------------------------------------------------------------------
# 1. USB Serial Connection Settings
# ---------------------------------------------------------------------------
st.markdown('<div class="sv-sec-title">USB SERIAL COMMUNICATION SETTINGS</div>', unsafe_allow_html=True)

mode_options = [
    "ESP32 JSON Telemetry (115200 baud)",
    "Arduino Uno Tilt Test (9600 baud — JSON or HIGH/LOW)",
]
mode_idx = 1 if st.session_state.get("uno_plain_tilt_mode", False) else 0
chosen_mode = st.radio(
    "Controller / Protocol Mode",
    options=mode_options,
    index=mode_idx,
    horizontal=True,
    disabled=is_active or is_sim,
    key="set_protocol_mode",
)
is_uno_mode = chosen_mode.startswith("Arduino Uno")
st.session_state["uno_plain_tilt_mode"] = is_uno_mode
if hasattr(handler.transport, "set_plain_tilt_mode"):
    handler.transport.set_plain_tilt_mode(is_uno_mode)

ports = SerialManager.list_ports()
port_options = [p.device for p in ports]
port_labels = {p.device: f"{p.device} — {p.description}" for p in ports}

c1, c2, c3, c4 = st.columns([2.2, 1.0, 1.0, 1.1])
with c1:
    if port_options:
        selected_port = st.selectbox(
            "COM Port",
            options=port_options,
            format_func=lambda x: port_labels.get(x, x),
            disabled=is_active or is_sim,
            key="set_com_port",
        )
    else:
        selected_port = None
        st.selectbox(
            "COM Port",
            options=["No COM ports detected"],
            disabled=True,
            key="set_com_port_none",
        )

with c2:
    default_baud = 9600 if is_uno_mode else DEFAULT_BAUD_RATE
    baud_rate = st.selectbox(
        "Baud Rate",
        options=SUPPORTED_BAUD_RATES,
        index=SUPPORTED_BAUD_RATES.index(default_baud),
        disabled=is_active or is_sim,
        key="set_baud_rate",
    )

with c3:
    st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
    if st.button("Refresh COM Ports", use_container_width=True, key="set_refresh_ports"):
        st.rerun()

with c4:
    st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
    if not is_active:
        if st.button(
            "Connect",
            type="primary",
            use_container_width=True,
            disabled=(selected_port is None) or is_sim,
            key="set_connect_btn",
        ):
            auto_reconn = st.session_state.get("set_auto_reconn", True)
            with st.spinner(f"Connecting to {selected_port}..."):
                ok, msg = handler.connect(
                    port=selected_port,
                    baud_rate=baud_rate,
                    auto_reconnect=auto_reconn,
                    allow_plain_tilt=is_uno_mode,
                )
            sync_active_telemetry(st.session_state)
            if ok:
                st.success(msg)
            else:
                st.error(msg)
            st.rerun()
    else:
        if st.button("Disconnect", use_container_width=True, key="set_disconnect_btn"):
            handler.disconnect()
            sync_active_telemetry(st.session_state)
            st.rerun()

r1, r2 = st.columns([1.2, 2.0])
with r1:
    st.checkbox(
        "Auto-Reconnect on Connection Loss",
        value=True,
        disabled=is_active,
        key="set_auto_reconn",
    )
with r2:
    if is_sim:
        st.warning("Serial connection is locked while Simulation Mode is enabled.")
    elif conn_state == "CONNECTED":
        st.success(f"Status: **CONNECTED** to `{snap['port']}` at `{snap['baud_rate']}` baud.")
    elif conn_state in {"RECONNECTING", "CONNECTING"}:
        st.warning(f"Status: **{conn_state}** (`{snap['port']}`)")
    elif conn_state in {"TIMEOUT", "ERROR"}:
        st.error(f"Status: **{conn_state}** — {snap.get('last_error') or 'Check USB cable and COM port.'}")
    else:
        st.info("Status: **NOT CONNECTED** — Plug in ESP32 via USB, click Refresh COM Ports, and Connect.")

# ---------------------------------------------------------------------------
# 2. Hardware & Sensor Configuration
# ---------------------------------------------------------------------------
st.markdown('<div class="sv-sec-title">HARDWARE &amp; SENSOR CONFIGURATION</div>', unsafe_allow_html=True)
h1, h2, h3 = st.columns(3)
with h1:
    servo_on = st.toggle(
        "Enable SG90 Servo Support",
        value=bool(st.session_state.get("servo_enabled", True)),
        key="set_servo_toggle",
        help="Disable if no SG90 servo is installed on your prototype.",
    )
    st.session_state["servo_enabled"] = servo_on

with h2:
    ir_low = st.selectbox(
        "IR Sensor Logic Polarity",
        options=[
            "Active-LOW (0 = Obstacle Detected)",
            "Active-HIGH (1 = Obstacle Detected)",
        ],
        index=0 if st.session_state.get("ir_active_low", DEFAULT_IR_ACTIVE_LOW) else 1,
        key="set_ir_polarity",
    )
    st.session_state["ir_active_low"] = ir_low.startswith("Active-LOW")

with h3:
    warn_cm = st.number_input(
        "Ultrasonic Obstacle Threshold (cm)",
        min_value=5.0,
        max_value=200.0,
        value=float(st.session_state.get("ultrasonic_warn_cm", DEFAULT_ULTRASONIC_WARN_CM)),
        step=5.0,
        key="set_warn_cm",
    )
    st.session_state["ultrasonic_warn_cm"] = float(warn_cm)

t1, t2 = st.columns(2)
with t1:
    tilt_pol = st.selectbox(
        "Tilt Sensor Polarity",
        options=[
            "Active-HIGH (1 / HIGH = Tilt Detected)",
            "Active-LOW (0 / LOW = Tilt Detected)",
        ],
        index=0 if st.session_state.get("tilt_active_high", DEFAULT_TILT_ACTIVE_HIGH) else 1,
        key="set_tilt_polarity",
    )
    st.session_state["tilt_active_high"] = tilt_pol.startswith("Active-HIGH")

with t2:
    deb_ms = st.slider(
        "Tilt Software Debounce (ms)",
        min_value=0,
        max_value=300,
        value=int(st.session_state.get("tilt_debounce_ms", DEFAULT_TILT_DEBOUNCE_MS)),
        step=10,
        key="set_tilt_debounce",
        help="Suppresses brief mechanical contact bounce shorter than this duration.",
    )
    st.session_state["tilt_debounce_ms"] = int(deb_ms)

# ---------------------------------------------------------------------------
# 3. Simulation Mode Controls (Clearly Separated from Real Hardware)
# ---------------------------------------------------------------------------
def _on_settings_sim_change() -> None:
    new_val = bool(st.session_state.get("set_sim_toggle", False))
    st.session_state["simulation_mode"] = new_val
    st.session_state["sidebar_sim_toggle"] = new_val
    if new_val and handler.get_snapshot()["connection_state"] != "DISCONNECTED":
        handler.disconnect()
    reset_session_data(st.session_state)


st.markdown('<div class="sv-sec-title">SIMULATION MODE (OFFLINE TESTING)</div>', unsafe_allow_html=True)
st.session_state["set_sim_toggle"] = is_sim
st.toggle(
    "Enable SIMULATION MODE",
    key="set_sim_toggle",
    on_change=_on_settings_sim_change,
    help="Tests all graphs, alerts, controls, and CSV exports without ESP32 hardware.",
)

if st.session_state["simulation_mode"]:
    sim = st.session_state["sim_state"]
    sc1, sc2, sc3, sc4 = st.columns(4)
    with sc1:
        if st.button(
            "Set Tilt = 1 (Detected)" if sim["tilt_state"] == 0 else "Set Tilt = 0 (Normal)",
            use_container_width=True,
            key="set_sim_tilt",
        ):
            sim["tilt_state"] = 1 if sim["tilt_state"] == 0 else 0
            st.rerun()
    with sc2:
        if st.button("Toggle IR Digital State", use_container_width=True, key="set_sim_ir"):
            sim["ir_state"] = 0 if sim["ir_state"] == 1 else 1
            st.rerun()
    with sc3:
        if st.button("Simulate Ultrasonic Timeout (None)", use_container_width=True, key="set_sim_null_us"):
            append_event_record(
                st.session_state["event_log"],
                sensor="Ultrasonic",
                category="System errors",
                event="Sensor Timeout",
                status="Warning",
                details="[SIMULATION MODE] Simulated HC-SR04 timeout (distance_cm=null).",
            )
            st.rerun()
    with sc4:
        sim["auto_stream"] = st.checkbox(
            "Auto-Stream Telemetry (1 Hz)",
            value=sim["auto_stream"],
            key="set_sim_autostream",
        )

# ---------------------------------------------------------------------------
# 4. Connection Diagnostics
# ---------------------------------------------------------------------------
st.markdown('<div class="sv-sec-title">CONNECTION DIAGNOSTICS &amp; TRANSPORT ARCHITECTURE</div>', unsafe_allow_html=True)
diag = snap["diagnostics"]
d1, d2, d3, d4, d5 = st.columns(5)
d1.metric("Transport", diag.transport_name)
d2.metric("Packets Received", diag.packets_received)
d3.metric("Invalid JSON Packets", diag.invalid_json_count)
d4.metric("Timeouts Detected", diag.timeout_count)
d5.metric("Commands Sent / Throttled", f"{diag.commands_sent} / {diag.commands_throttled}")

if diag.last_raw_line:
    st.caption("Last Raw Packet Received from ESP32:")
    st.code(diag.last_raw_line, language="json")
if diag.last_error:
    st.error(f"Latest Diagnostic Error: {diag.last_error}")

st.info(
    "**Future Wi-Fi Support:** SEISMOVISION abstracts communication through `BaseTransport` "
    "and `ConnectionHandler` (`communication/connection_handler.py`), allowing a Wi-Fi "
    "(TCP/WebSocket) transport to replace USB Serial without changing any dashboard page."
)
