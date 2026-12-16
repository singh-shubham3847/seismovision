"""Page 2: TILT ANALYSIS."""

from __future__ import annotations

from datetime import datetime

import streamlit as st

from communication.connection_handler import ConnectionHandler
from communication.protocol import format_duration_sec
from components.event_table import render_tilt_timeline_table
from components.graphs import build_tilt_figure, render_empty_chart
from components.navigation import render_simulation_banner
from components.session_store import sync_active_telemetry
from config import TIME_WINDOW_OPTIONS, UI_REFRESH_INTERVAL_SEC

st.markdown("## TILT ANALYSIS")
render_simulation_banner()

# Controls outside the auto-refreshing fragment so dropdowns stay smooth
ctrl1, ctrl2, ctrl3, ctrl4 = st.columns([1.4, 1.0, 1.0, 1.2])
with ctrl1:
    selected_window_label = st.selectbox(
        "Time Window",
        options=list(TIME_WINDOW_OPTIONS.keys()),
        index=0,
        key="tilt_window_select",
    )
    window_seconds = TIME_WINDOW_OPTIONS[selected_window_label]

with ctrl2:
    st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
    paused = st.session_state.get("tilt_graph_paused", False)
    if st.button(
        "Resume Graph" if paused else "Pause Graph",
        use_container_width=True,
        key="btn_tilt_pause",
    ):
        st.session_state["tilt_graph_paused"] = not paused
        st.rerun()

with ctrl3:
    st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
    if st.button("Clear Graph", use_container_width=True, key="btn_tilt_clear"):
        st.session_state["tilt_graph_cleared_at"] = datetime.now()
        st.rerun()

with ctrl4:
    if st.session_state.get("simulation_mode", False):
        st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
        sim = st.session_state["sim_state"]
        if st.button(
            "Trigger Tilt (1)" if sim["tilt_state"] == 0 else "Reset Tilt (0)",
            use_container_width=True,
            key="tilt_page_sim_btn",
        ):
            sim["tilt_state"] = 1 if sim["tilt_state"] == 0 else 0
            st.rerun()


@st.fragment(run_every=UI_REFRESH_INTERVAL_SEC)
def _render_tilt_live() -> None:
    sync_active_telemetry(st.session_state)
    is_sim = st.session_state["simulation_mode"]
    handler: ConnectionHandler = st.session_state["connection_handler"]
    connected = handler.get_snapshot()["connection_state"] == "CONNECTED"
    pkt = st.session_state.get("latest_packet") if (connected or is_sim) else None

    # A. Live Tilt Status
    st.markdown('<div class="sv-sec-title">A. LIVE TILT STATUS</div>', unsafe_allow_html=True)
    if pkt is None or pkt.tilt_state is None:
        st.markdown(
            '<div class="sv-big-status sv-muted">'
            f'{"NO SENSOR DATA" if (connected or is_sim) else "NOT CONNECTED"}</div>',
            unsafe_allow_html=True,
        )
    elif pkt.tilt_state == 1:
        st.markdown(
            '<div class="sv-big-status sv-red">TILT DETECTED (1)</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="sv-big-status sv-green">NORMAL POSITION (0)</div>',
            unsafe_allow_html=True,
        )

    pol_label = "HIGH (1) = Tilt" if st.session_state.get("tilt_active_high", True) else "LOW (0) = Tilt"
    deb_ms = int(st.session_state.get("tilt_debounce_ms", 0))
    st.caption(f"Digital signal oscilloscope view | Polarity: **{pol_label}** | Extra Software Debounce: **{deb_ms} ms**")

    # B. Real-Time Tilt Graph
    st.markdown('<div class="sv-sec-title">B. REAL-TIME TILT GRAPH</div>', unsafe_allow_html=True)
    if st.session_state.get("tilt_graph_paused", False):
        st.caption("Graph updates **PAUSED** — historical telemetry continues recording in the background.")
        readings_snapshot = st.session_state.get("tilt_frozen_readings", [])
    else:
        readings_snapshot = list(st.session_state["readings"])
        st.session_state["tilt_frozen_readings"] = readings_snapshot

    fig = build_tilt_figure(
        readings_snapshot,
        window_seconds=window_seconds,
        cleared_at=st.session_state.get("tilt_graph_cleared_at"),
    )
    if fig is None:
        render_empty_chart(
            "No tilt readings in the selected time window yet. Connect the ESP32 or enable Simulation Mode."
        )
    else:
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

    # C. Tilt Event Counter
    st.markdown('<div class="sv-sec-title">C. TILT EVENT COUNTER &amp; DURATIONS</div>', unsafe_allow_html=True)
    latest_ts = st.session_state.get("latest_tilt_event_ts")
    latest_str = latest_ts.strftime("%H:%M:%S") if latest_ts else "None"
    since_str = (
        format_duration_sec((datetime.now() - latest_ts).total_seconds())
        if latest_ts
        else "--:--:--"
    )
    normal_dur = format_duration_sec(st.session_state["tilt_normal_duration_sec"])
    detect_dur = format_duration_sec(st.session_state["tilt_detected_duration_sec"])

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Total Tilt Events (0→1)", st.session_state["tilt_event_count"])
    m2.metric("Latest Tilt Event", latest_str)
    m3.metric("Time Since Last Event", since_str)
    m4.metric("Normal-State Duration", normal_dur)
    m5.metric("Detection-State Duration", detect_dur)

    # D. Event Timeline
    st.markdown('<div class="sv-sec-title">D. TILT EVENT TIMELINE</div>', unsafe_allow_html=True)
    render_tilt_timeline_table(st.session_state["event_log"])


_render_tilt_live()

# E. Graph Explanation
st.markdown('<div class="sv-sec-title">E. GRAPH EXPLANATION</div>', unsafe_allow_html=True)
st.info(
    "The graph represents the digital output of the tilt sensor. A value of 1 indicates "
    "tilt detection, while 0 indicates normal sensor state. It does not represent "
    "acceleration or seismic magnitude."
)
