"""Page 6: EVENT HISTORY."""

from __future__ import annotations

import streamlit as st

from components.event_table import CATEGORY_FILTERS, filter_event_dataframe
from components.navigation import render_simulation_banner
from components.session_store import (
    events_to_dataframe,
    readings_to_dataframe,
    reset_session_data,
    sync_active_telemetry,
)
from config import UI_REFRESH_INTERVAL_SEC

st.markdown("## EVENT HISTORY")
render_simulation_banner()

f1, f2 = st.columns([1.2, 2.0])
with f1:
    selected_cat = st.selectbox(
        "Event Filter",
        options=CATEGORY_FILTERS,
        index=0,
        key="eh_category_filter",
    )
with f2:
    search_query = st.text_input(
        "Search Events",
        value="",
        placeholder="Search by sensor, event, or details...",
        key="eh_search_query",
    )


@st.fragment(run_every=UI_REFRESH_INTERVAL_SEC)
def _render_events_live() -> None:
    sync_active_telemetry(st.session_state)
    df = events_to_dataframe(st.session_state["event_log"])
    filtered = filter_event_dataframe(
        df,
        category_filter=selected_cat,
        search_text=search_query,
    )
    is_sim = st.session_state.get("simulation_mode", False)
    st.caption(
        f"Showing **{len(filtered)}** of **{len(df)}** events"
        + (" — **[SIMULATION MODE]**" if is_sim else "")
    )
    st.dataframe(
        filtered.iloc[::-1].reset_index(drop=True),
        use_container_width=True,
        height=340,
        hide_index=True,
    )


_render_events_live()

# Export & Clear Controls
df_events = events_to_dataframe(st.session_state["event_log"])
df_readings = readings_to_dataframe(st.session_state["readings"])
suffix = "_SIMULATION" if st.session_state.get("simulation_mode", False) else ""
sid = st.session_state["session_id"]

c1, c2, c3, c4 = st.columns([1.3, 1.5, 1.1, 1.8])
with c1:
    st.download_button(
        "Export Event Log CSV",
        data=df_events.to_csv(index=False, na_rep="").encode("utf-8"),
        file_name=f"seismovision_events_{sid}{suffix}.csv",
        mime="text/csv",
        use_container_width=True,
        disabled=df_events.empty,
        key="eh_dl_events",
    )
with c2:
    st.download_button(
        "Download Sensor Readings CSV",
        data=df_readings.to_csv(index=False, na_rep="").encode("utf-8"),
        file_name=f"seismovision_readings_{sid}{suffix}.csv",
        mime="text/csv",
        use_container_width=True,
        disabled=df_readings.empty,
        key="eh_dl_readings",
    )
with c3:
    if not st.session_state.get("confirm_clear_log", False):
        if st.button(
            "Clear Session Log",
            use_container_width=True,
            disabled=df_events.empty and df_readings.empty,
            key="eh_req_clear",
        ):
            st.session_state["confirm_clear_log"] = True
            st.rerun()
with c4:
    if st.session_state.get("confirm_clear_log", False):
        ycol, ncol = st.columns(2)
        with ycol:
            if st.button("Confirm Clear", type="primary", use_container_width=True, key="eh_yes_clear"):
                st.session_state["confirm_clear_log"] = False
                reset_session_data(st.session_state, log_init_event=False)
                st.rerun()
        with ncol:
            if st.button("Cancel", use_container_width=True, key="eh_no_clear"):
                st.session_state["confirm_clear_log"] = False
                st.rerun()
