"""Header, sensor status cards, and live system overview components."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import streamlit as st

from communication.protocol import TelemetryPacket, format_duration_sec, format_uptime_ms
from components.session_store import is_ir_obstacle
from config import APP_NAME, APP_TAGLINE, APP_VERSION, DEFAULT_ULTRASONIC_WARN_CM


def render_system_header(snap: dict[str, Any], is_sim: bool) -> None:
    """Section 4.A: System Header."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    session_sec = (datetime.now() - st.session_state["session_start"]).total_seconds()
    session_uptime = format_duration_sec(session_sec)

    if is_sim:
        sys_pill = '<span class="sv-pill sv-orange">SIMULATION MODE</span>'
        conn_pill = '<span class="sv-pill sv-orange">SIMULATED LINK</span>'
    else:
        state = snap["connection_state"]
        if state == "CONNECTED":
            sys_pill = '<span class="sv-pill sv-green">SYSTEM ONLINE</span>'
            conn_pill = f'<span class="sv-pill sv-green">CONNECTED ({snap["port"]})</span>'
        elif state in {"RECONNECTING", "CONNECTING"}:
            sys_pill = '<span class="sv-pill sv-orange">RECOVERING</span>'
            conn_pill = f'<span class="sv-pill sv-orange">{state}</span>'
        elif state in {"TIMEOUT", "ERROR"}:
            sys_pill = '<span class="sv-pill sv-red">COMM LOSS</span>'
            conn_pill = f'<span class="sv-pill sv-red">{state}</span>'
        else:
            sys_pill = '<span class="sv-pill sv-muted">STANDBY</span>'
            conn_pill = '<span class="sv-pill sv-muted">NOT CONNECTED</span>'

    st.markdown(
        f"""
        <div class="sv-banner">
            <div>
                <div class="sv-brand">{APP_NAME}</div>
                <div class="sv-sub">{APP_TAGLINE}</div>
            </div>
            <div style="text-align:right;">
                <div>{sys_pill} &nbsp; {conn_pill}</div>
                <div class="sv-sub" style="margin-top:5px;">
                    {now_str} &nbsp;|&nbsp; v{APP_VERSION} &nbsp;|&nbsp; Session Uptime: <code>{session_uptime}</code>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _status_pill(label: str, variant: str) -> str:
    return f'<span class="sv-pill sv-{variant}">{label}</span>'


def render_sensor_status_cards(
    pkt: TelemetryPacket | None,
    connected: bool,
    is_sim: bool,
) -> None:
    """Section 4.B: Interactive Sensor Status Cards."""
    st.markdown('<div class="sv-sec-title">B. SENSOR &amp; ACTUATOR STATUS CARDS</div>', unsafe_allow_html=True)

    servo_enabled = bool(st.session_state.get("servo_enabled", True))
    ir_active_low = bool(st.session_state.get("ir_active_low", True))
    warn_cm = float(st.session_state.get("ultrasonic_warn_cm", DEFAULT_ULTRASONIC_WARN_CM))

    comm_label = "SIMULATION" if is_sim else ("ACTIVE" if connected and pkt else "NOT CONNECTED")
    last_ts = pkt.received_at.strftime("%H:%M:%S") if pkt else "--:--:--"

    # Card data definitions
    cards: list[dict[str, str]] = []

    # 1. Tilt Sensor
    if not (connected or is_sim) or pkt is None or pkt.tilt_state is None:
        tilt_pill = _status_pill("NOT CONNECTED" if not (connected or is_sim) else "NO DATA", "muted")
        tilt_reading = "NOT CONNECTED" if not (connected or is_sim) else "Waiting..."
    elif pkt.tilt_state == 1:
        tilt_pill = _status_pill("TILT DETECTED", "orange")
        tilt_reading = "1 (Tilt Detected)"
    else:
        tilt_pill = _status_pill("NORMAL", "green")
        tilt_reading = "0 (Normal)"
    cards.append(
        {
            "name": "1. Tilt Sensor",
            "pill": tilt_pill,
            "reading": tilt_reading,
            "comm": comm_label,
            "updated": last_ts,
        }
    )

    # 2. Ultrasonic Sensor
    if not (connected or is_sim):
        us_pill = _status_pill("NOT CONNECTED", "muted")
        us_reading = "NOT CONNECTED"
    elif pkt is None or pkt.distance_cm is None:
        us_pill = _status_pill("NO READING / TIMEOUT", "orange")
        us_reading = "Unavailable"
    elif pkt.distance_cm <= warn_cm:
        us_pill = _status_pill("OBSTACLE NEAR", "red")
        us_reading = f"{pkt.distance_cm:.1f} cm"
    else:
        us_pill = _status_pill("CLEAR", "green")
        us_reading = f"{pkt.distance_cm:.1f} cm"
    cards.append(
        {
            "name": "2. Ultrasonic Sensor (HC-SR04)",
            "pill": us_pill,
            "reading": us_reading,
            "comm": comm_label,
            "updated": last_ts,
        }
    )

    # 3. IR Sensor
    ir_detected = is_ir_obstacle(pkt.ir_state if pkt else None, ir_active_low)
    if not (connected or is_sim) or pkt is None or ir_detected is None:
        ir_pill = _status_pill("NOT CONNECTED" if not (connected or is_sim) else "NO DATA", "muted")
        ir_reading = "NOT CONNECTED" if not (connected or is_sim) else "Unavailable"
    elif ir_detected:
        ir_pill = _status_pill("OBSTACLE DETECTED", "orange")
        ir_reading = f"Digital {pkt.ir_state} (Detected)"
    else:
        ir_pill = _status_pill("CLEAR", "green")
        ir_reading = f"Digital {pkt.ir_state} (Clear)"
    cards.append(
        {
            "name": "3. IR Obstacle Sensor",
            "pill": ir_pill,
            "reading": ir_reading,
            "comm": comm_label,
            "updated": last_ts,
        }
    )

    # 4. Motor System
    if not (connected or is_sim) or pkt is None:
        m_pill = _status_pill("NOT CONNECTED", "muted")
        m_reading = "NOT CONNECTED"
    elif pkt.motor_status == "RUNNING":
        m_pill = _status_pill("RUNNING", "blue")
        m_reading = f"RUNNING — {pkt.motor_direction}"
    else:
        m_pill = _status_pill("STOPPED", "green")
        m_reading = f"{pkt.motor_status} ({pkt.motor_direction})"
    cards.append(
        {
            "name": "4. Motor System (L298N)",
            "pill": m_pill,
            "reading": m_reading,
            "comm": comm_label,
            "updated": last_ts,
        }
    )

    # 5. Optional Servo System
    if servo_enabled:
        if not (connected or is_sim) or pkt is None:
            s_pill = _status_pill("NOT CONNECTED", "muted")
            s_reading = "NOT CONNECTED"
        elif pkt.servo_status == "LOWERED":
            s_pill = _status_pill("LOWERED", "blue")
            s_reading = "Probe Lowered"
        elif pkt.servo_status == "RAISED":
            s_pill = _status_pill("RAISED", "green")
            s_reading = "Probe Raised"
        else:
            s_pill = _status_pill(pkt.servo_status, "muted")
            s_reading = pkt.servo_status
        cards.append(
            {
                "name": "5. Servo System (SG90)",
                "pill": s_pill,
                "reading": s_reading,
                "comm": comm_label,
                "updated": last_ts,
            }
        )

    cols = st.columns(len(cards), gap="small")
    for idx, card in enumerate(cards):
        with cols[idx]:
            st.markdown(
                f"""
                <div class="sv-card">
                    <div class="sv-card-title">{card['name']}</div>
                    <div style="margin-bottom:0.45rem;">{card['pill']}</div>
                    <div class="sv-metric-val">{card['reading']}</div>
                    <div class="sv-metric-sub">
                        Link: <b>{card['comm']}</b><br/>
                        Updated: <code>{card['updated']}</code>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_live_system_overview(
    snap: dict[str, Any],
    pkt: TelemetryPacket | None,
    connected: bool,
    is_sim: bool,
) -> None:
    """Section 4.C: Live System Overview."""
    st.markdown('<div class="sv-sec-title">C. LIVE SYSTEM OVERVIEW</div>', unsafe_allow_html=True)

    if is_sim:
        esp_conn = "SIMULATION MODE"
        serial_comm = "Simulated Stream"
    else:
        esp_conn = snap["connection_state"] if snap["connection_state"] != "DISCONNECTED" else "NOT CONNECTED"
        serial_comm = (
            f"{snap['port']} @ {snap['baud_rate']} baud"
            if connected and snap["port"]
            else "NOT CONNECTED"
        )

    if (connected or is_sim) and pkt is not None:
        available = []
        if pkt.tilt_state is not None:
            available.append("Tilt")
        if pkt.distance_cm is not None:
            available.append("Ultrasonic")
        if pkt.ir_state is not None:
            available.append("IR")
        sensor_avail = ", ".join(available) if available else "None"
        move_status = f"{pkt.motor_status} ({pkt.motor_direction})"
        esp_uptime = format_uptime_ms(pkt.uptime_ms)
    else:
        sensor_avail = "NOT CONNECTED"
        move_status = "NOT CONNECTED"
        esp_uptime = "--:--:--"

    total_tilt = st.session_state["tilt_event_count"]
    total_obstacles = st.session_state["ir_event_count"] + st.session_state["us_obstacle_count"]

    st.markdown(
        f"""
        <div class="sv-card">
            <div class="sv-kv-grid">
                <div><div class="sv-card-title">ESP32 Connection</div><div class="sv-metric-val">{esp_conn}</div></div>
                <div><div class="sv-card-title">Serial Comm</div><div class="sv-metric-val">{serial_comm}</div></div>
                <div><div class="sv-card-title">Sensors Available</div><div class="sv-metric-val">{sensor_avail}</div></div>
                <div><div class="sv-card-title">Robot Movement</div><div class="sv-metric-val">{move_status}</div></div>
                <div><div class="sv-card-title">Tilt Events</div><div class="sv-metric-val">{total_tilt}</div></div>
                <div><div class="sv-card-title">Obstacle Detections</div><div class="sv-metric-val">{total_obstacles}</div></div>
                <div><div class="sv-card-title">ESP32 Uptime</div><div class="sv-metric-val">{esp_uptime}</div></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
