"""Page 3: DISTANCE MONITORING (HC-SR04 Ultrasonic Sensor)."""

from __future__ import annotations

from datetime import datetime

import streamlit as st

from communication.connection_handler import ConnectionHandler
from components.graphs import build_distance_figure, render_empty_chart
from components.navigation import render_simulation_banner
from components.session_store import sync_active_telemetry
from config import DEFAULT_ULTRASONIC_WARN_CM, TIME_WINDOW_OPTIONS, UI_REFRESH_INTERVAL_SEC

st.markdown("## DISTANCE MONITORING")
render_simulation_banner()

c1, c2, c3, c4 = st.columns([1.4, 1.0, 1.0, 1.2])
with c1:
    win_label = st.selectbox(
        "Time Window",
        options=list(TIME_WINDOW_OPTIONS.keys()),
        index=0,
        key="dist_window_select",
    )
    window_seconds = TIME_WINDOW_OPTIONS[win_label]
with c2:
    st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
    paused = st.session_state.get("dist_graph_paused", False)
    if st.button(
        "Resume Graph" if paused else "Pause Graph",
        use_container_width=True,
        key="btn_dist_pause",
    ):
        st.session_state["dist_graph_paused"] = not paused
        st.rerun()
with c3:
    st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
    if st.button("Clear Graph", use_container_width=True, key="btn_dist_clear"):
        st.session_state["dist_graph_cleared_at"] = datetime.now()
        st.rerun()
with c4:
    warn_cm = st.number_input(
        "Obstacle Alert Threshold (cm)",
        min_value=5.0,
        max_value=200.0,
        value=float(st.session_state.get("ultrasonic_warn_cm", DEFAULT_ULTRASONIC_WARN_CM)),
        step=5.0,
        key="dist_thresh_input",
    )
    st.session_state["ultrasonic_warn_cm"] = float(warn_cm)


@st.fragment(run_every=UI_REFRESH_INTERVAL_SEC)
def _render_distance_live() -> None:
    sync_active_telemetry(st.session_state)
    is_sim = st.session_state["simulation_mode"]
    handler: ConnectionHandler = st.session_state["connection_handler"]
    connected = handler.get_snapshot()["connection_state"] == "CONNECTED"
    pkt = st.session_state.get("latest_packet") if (connected or is_sim) else None
    thresh = float(st.session_state["ultrasonic_warn_cm"])

    valid_dists = [
        r["ultrasonic_distance_cm"]
        for r in st.session_state["readings"]
        if r.get("ultrasonic_distance_cm") is not None
    ]

    if not (connected or is_sim):
        live_str = "NOT CONNECTED"
        obs_status = "NOT CONNECTED"
    elif pkt is None or pkt.distance_cm is None:
        live_str = "Timeout / Invalid"
        obs_status = "NO READING"
    else:
        live_str = f"{pkt.distance_cm:.1f} cm"
        obs_status = "OBSTACLE NEAR" if pkt.distance_cm <= thresh else "CLEAR"

    min_str = f"{min(valid_dists):.1f} cm" if valid_dists else "--"
    max_str = f"{max(valid_dists):.1f} cm" if valid_dists else "--"
    avg_str = f"{(sum(valid_dists) / len(valid_dists)):.1f} cm" if valid_dists else "--"

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Live Distance", live_str)
    m2.metric("Obstacle Status", obs_status)
    m3.metric("Min Recorded", min_str)
    m4.metric("Max Recorded", max_str)
    m5.metric("Session Average", avg_str)

    st.markdown('<div class="sv-sec-title">REAL-TIME ULTRASONIC DISTANCE GRAPH</div>', unsafe_allow_html=True)
    if st.session_state.get("dist_graph_paused", False):
        st.caption("Graph updates **PAUSED** — readings continue logging in the background.")
        readings_snap = st.session_state.get("dist_frozen_readings", [])
    else:
        readings_snap = list(st.session_state["readings"])
        st.session_state["dist_frozen_readings"] = readings_snap

    fig = build_distance_figure(
        readings_snap,
        window_seconds=window_seconds,
        warn_cm=thresh,
        cleared_at=st.session_state.get("dist_graph_cleared_at"),
    )
    if fig is None:
        render_empty_chart(
            "No valid HC-SR04 distance readings available in the selected time window."
        )
    else:
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


_render_distance_live()
