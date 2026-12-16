"""Page 4: IR SENSOR MONITORING."""

from __future__ import annotations

import streamlit as st

from communication.connection_handler import ConnectionHandler
from components.navigation import render_simulation_banner
from components.session_store import (
    events_to_dataframe,
    is_ir_obstacle,
    sync_active_telemetry,
)
from config import DEFAULT_IR_ACTIVE_LOW, UI_REFRESH_INTERVAL_SEC

st.markdown("## IR SENSOR MONITORING")
render_simulation_banner()

c1, c2 = st.columns([2.0, 1.0])
with c1:
    polarity_options = [
        "Active-LOW (0 = Obstacle Detected, 1 = Clear)",
        "Active-HIGH (1 = Obstacle Detected, 0 = Clear)",
    ]
    current_idx = 0 if st.session_state.get("ir_active_low", DEFAULT_IR_ACTIVE_LOW) else 1
    chosen = st.radio(
        "IR Module Output Logic Polarity",
        options=polarity_options,
        index=current_idx,
        horizontal=True,
        key="ir_polarity_radio",
        help="Configure according to your IR sensor module hardware output.",
    )
    st.session_state["ir_active_low"] = chosen.startswith("Active-LOW")

with c2:
    if st.session_state.get("simulation_mode", False):
        st.markdown("<div style='height:1.45rem'></div>", unsafe_allow_html=True)
        sim = st.session_state["sim_state"]
        if st.button("Toggle Simulated IR Output", use_container_width=True, key="ir_sim_toggle_btn"):
            sim["ir_state"] = 0 if sim["ir_state"] == 1 else 1
            st.rerun()


@st.fragment(run_every=UI_REFRESH_INTERVAL_SEC)
def _render_ir_live() -> None:
    sync_active_telemetry(st.session_state)
    is_sim = st.session_state["simulation_mode"]
    handler: ConnectionHandler = st.session_state["connection_handler"]
    connected = handler.get_snapshot()["connection_state"] == "CONNECTED"
    pkt = st.session_state.get("latest_packet") if (connected or is_sim) else None

    ir_active_low = bool(st.session_state["ir_active_low"])
    ir_raw = pkt.ir_state if pkt else None
    detected = is_ir_obstacle(ir_raw, ir_active_low)

    if not (connected or is_sim):
        st.markdown('<div class="sv-big-status sv-muted">NOT CONNECTED</div>', unsafe_allow_html=True)
        raw_disp = "NOT CONNECTED"
        state_disp = "NOT CONNECTED"
    elif detected is None:
        st.markdown('<div class="sv-big-status sv-muted">NO IR DATA</div>', unsafe_allow_html=True)
        raw_disp = "Unavailable"
        state_disp = "Unavailable"
    elif detected:
        st.markdown('<div class="sv-big-status sv-orange">OBSTACLE DETECTED</div>', unsafe_allow_html=True)
        raw_disp = f"{ir_raw}"
        state_disp = "Obstacle Detected"
    else:
        st.markdown('<div class="sv-big-status sv-green">PATH CLEAR (NOT DETECTED)</div>', unsafe_allow_html=True)
        raw_disp = f"{ir_raw}"
        state_disp = "Not Detected"

    last_ts = st.session_state.get("latest_ir_event_ts")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Digital Output (Raw)", raw_disp)
    m2.metric("Interpreted Status", state_disp)
    m3.metric("Total Detection Events", st.session_state["ir_event_count"])
    m4.metric("Last Detection Time", last_ts.strftime("%H:%M:%S") if last_ts else "None")

    st.markdown('<div class="sv-sec-title">LIVE IR EVENT HISTORY</div>', unsafe_allow_html=True)
    df = events_to_dataframe(st.session_state["event_log"])
    ir_df = df[df["Sensor"] == "IR"][["Time", "Event", "IR State", "Status", "Details"]] if not df.empty else df
    if ir_df.empty:
        st.info("No IR obstacle transitions recorded in this session yet.")
    else:
        st.dataframe(ir_df.iloc[::-1].reset_index(drop=True), use_container_width=True, height=260, hide_index=True)


_render_ir_live()
