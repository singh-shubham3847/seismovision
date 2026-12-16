"""Page 7: DATA MANAGEMENT."""

from __future__ import annotations

from datetime import datetime

import streamlit as st

from communication.protocol import format_duration_sec
from components.navigation import render_simulation_banner
from components.session_store import (
    events_to_dataframe,
    readings_to_dataframe,
    save_dataframe_csv,
    sync_active_telemetry,
)
from config import SESSIONS_DIR

st.markdown("## DATA MANAGEMENT")
render_simulation_banner()
sync_active_telemetry(st.session_state)

session_id = st.session_state["session_id"]
session_start: datetime = st.session_state["session_start"]
duration_sec = (datetime.now() - session_start).total_seconds()
is_sim = st.session_state.get("simulation_mode", False)
suffix = "_SIMULATION" if is_sim else ""

df_readings = readings_to_dataframe(st.session_state["readings"])
df_events = events_to_dataframe(st.session_state["event_log"])

m1, m2, m3, m4 = st.columns(4)
m1.metric("Total Recorded Readings", len(df_readings))
m2.metric("Total Logged Events", len(df_events))
m3.metric("Session Start Time", session_start.strftime("%Y-%m-%d %H:%M:%S"))
m4.metric("Total Session Duration", format_duration_sec(duration_sec))

st.markdown('<div class="sv-sec-title">EXPORT SESSION DATA (CSV)</div>', unsafe_allow_html=True)
st.caption(
    "Sensor CSV columns: `timestamp`, `tilt_state`, `ultrasonic_distance_cm`, "
    "`ir_state`, `motor_status`, `motor_direction`, `servo_status`. "
    "Missing readings remain empty (never replaced with invented values)."
)

e1, e2, e3 = st.columns(3)
with e1:
    st.download_button(
        "Export Sensor Readings CSV",
        data=df_readings.to_csv(index=False, na_rep="").encode("utf-8"),
        file_name=f"seismovision_readings_{session_id}{suffix}.csv",
        mime="text/csv",
        use_container_width=True,
        disabled=df_readings.empty,
        key="dm_dl_readings",
    )
with e2:
    st.download_button(
        "Export Event History CSV",
        data=df_events.to_csv(index=False, na_rep="").encode("utf-8"),
        file_name=f"seismovision_events_{session_id}{suffix}.csv",
        mime="text/csv",
        use_container_width=True,
        disabled=df_events.empty,
        key="dm_dl_events",
    )
with e3:
    if st.button(
        "Save Session Files to Disk",
        use_container_width=True,
        disabled=df_readings.empty and df_events.empty,
        key="dm_save_disk",
    ):
        saved_files = []
        if not df_readings.empty:
            p1 = save_dataframe_csv(
                df_readings, f"seismovision_readings_{session_id}{suffix}.csv", SESSIONS_DIR
            )
            saved_files.append(p1.name)
        if not df_events.empty:
            p2 = save_dataframe_csv(
                df_events, f"seismovision_events_{session_id}{suffix}.csv", SESSIONS_DIR
            )
            saved_files.append(p2.name)
        st.session_state["last_saved_export"] = ", ".join(saved_files)

if st.session_state.get("last_saved_export"):
    st.success(f"Saved to `data/sessions/`: {st.session_state['last_saved_export']}")

st.markdown('<div class="sv-sec-title">RECENT SENSOR READINGS PREVIEW</div>', unsafe_allow_html=True)
if df_readings.empty:
    st.info("No sensor readings recorded in this session yet.")
else:
    st.dataframe(
        df_readings.iloc[::-1].head(50).reset_index(drop=True),
        use_container_width=True,
        height=260,
        hide_index=True,
    )
