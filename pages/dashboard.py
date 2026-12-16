"""Page 1: MAIN DASHBOARD."""

from __future__ import annotations

import streamlit as st

from communication.connection_handler import ConnectionHandler
from components.navigation import render_simulation_banner
from components.session_store import sync_active_telemetry
from components.status_cards import (
    render_live_system_overview,
    render_sensor_status_cards,
    render_system_header,
)
from config import UI_REFRESH_INTERVAL_SEC


@st.fragment(run_every=UI_REFRESH_INTERVAL_SEC)
def _render_dashboard_live() -> None:
    sync_active_telemetry(st.session_state)
    is_sim = st.session_state["simulation_mode"]
    handler: ConnectionHandler = st.session_state["connection_handler"]
    snap = handler.get_snapshot()
    connected = snap["connection_state"] == "CONNECTED"
    pkt = st.session_state.get("latest_packet") if (connected or is_sim) else None

    render_system_header(snap, is_sim)
    render_simulation_banner()
    render_sensor_status_cards(pkt, connected, is_sim)
    render_live_system_overview(snap, pkt, connected, is_sim)

    if not is_sim and snap.get("last_error"):
        st.error(f"Communication Notice: {snap['last_error']}")


_render_dashboard_live()

if st.session_state.get("simulation_mode", False):
    st.markdown('<div class="sv-sec-title">SIMULATION QUICK TRIGGERS</div>', unsafe_allow_html=True)
    sim = st.session_state["sim_state"]
    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button(
            "Simulate Tilt (1)" if sim["tilt_state"] == 0 else "Clear Tilt (0)",
            use_container_width=True,
            key="dash_sim_tilt",
        ):
            sim["tilt_state"] = 1 if sim["tilt_state"] == 0 else 0
            st.rerun()
    with c2:
        if st.button(
            "Toggle IR Obstacle",
            use_container_width=True,
            key="dash_sim_ir",
        ):
            sim["ir_state"] = 0 if sim["ir_state"] == 1 else 1
            st.rerun()
    with c3:
        st.checkbox("Auto-stream simulated telemetry", key="dash_sim_stream", value=sim["auto_stream"])
        sim["auto_stream"] = st.session_state["dash_sim_stream"]
elif st.session_state["connection_handler"].get_snapshot()["connection_state"] != "CONNECTED":
    st.info(
        "Connect your ESP32 in **SETTINGS** (sidebar) to stream real-time hardware telemetry, "
        "or enable **Simulation Mode** in the sidebar to preview the dashboard offline."
    )
