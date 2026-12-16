"""SEISMOVISION — Main Entry Point & Multipage Navigation."""

from __future__ import annotations

import streamlit as st

from components.navigation import inject_theme, render_sidebar_footer
from components.session_store import init_session_state
from config import APP_NAME, LOGO_PATH


def main() -> None:
    st.set_page_config(
        page_title=f"{APP_NAME} — Robotic Seismic Monitoring & Control",
        page_icon=str(LOGO_PATH) if LOGO_PATH.exists() else "🛰️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_theme()
    init_session_state(st.session_state)

    pages = [
        st.Page("pages/dashboard.py", title="MAIN DASHBOARD", icon=":material/dashboard:", default=True),
        st.Page("pages/tilt_analysis.py", title="TILT ANALYSIS", icon=":material/show_chart:"),
        st.Page("pages/distance_monitoring.py", title="DISTANCE MONITORING", icon=":material/radar:"),
        st.Page("pages/ir_monitoring.py", title="IR SENSOR MONITORING", icon=":material/sensors:"),
        st.Page("pages/robot_control.py", title="ROBOT CONTROL", icon=":material/gamepad:"),
        st.Page("pages/event_history.py", title="EVENT HISTORY", icon=":material/history:"),
        st.Page("pages/data_management.py", title="DATA MANAGEMENT", icon=":material/download:"),
        st.Page("pages/settings.py", title="SETTINGS", icon=":material/settings:"),
        st.Page("pages/about.py", title="ABOUT PROJECT", icon=":material/info:"),
    ]

    selected_page = st.navigation(pages, position="sidebar")

    # Ensure robot keyboard shortcuts never stay active outside ROBOT CONTROL
    if selected_page.title != "ROBOT CONTROL":
        st.iframe(
            "<script>if(window.parent&&window.parent.document){window.parent.document.__svRobotControlPage=false;}</script>",
            height=1,
        )

    render_sidebar_footer()
    selected_page.run()


if __name__ == "__main__":
    main()
