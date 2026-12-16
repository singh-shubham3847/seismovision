"""Shared aerospace/industrial dark UI styling and sidebar status navigation."""

from __future__ import annotations

import streamlit as st

from communication.connection_handler import ConnectionHandler
from components.session_store import reset_session_data
from config import APP_NAME, APP_VERSION, LOGO_PATH


INDUSTRIAL_DARK_CSS = """
<style>
    .block-container {
        padding-top: 1.0rem;
        padding-bottom: 1.5rem;
        max-width: 1440px;
    }
    section[data-testid="stSidebar"] {
        background-color: #0D1117;
        border-right: 1px solid #1F2937;
    }
    .sv-banner {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 0.75rem 1.1rem;
        background: #11161F;
        border: 1px solid #223044;
        border-radius: 8px;
        margin-bottom: 0.9rem;
    }
    .sv-brand {
        font-size: 1.35rem;
        font-weight: 700;
        letter-spacing: 0.08em;
        color: #F3F4F6;
    }
    .sv-sub {
        font-size: 0.80rem;
        color: #9CA3AF;
        margin-top: 2px;
    }
    .sv-sec-title {
        font-size: 0.76rem;
        font-weight: 700;
        letter-spacing: 0.10em;
        color: #93C5FD;
        border-bottom: 1px solid #1F2937;
        padding-bottom: 0.35rem;
        margin: 0.7rem 0 0.7rem 0;
        text-transform: uppercase;
    }
    .sv-card {
        background: #121822;
        border: 1px solid #223044;
        border-radius: 8px;
        padding: 0.8rem 0.95rem;
        margin-bottom: 0.65rem;
    }
    .sv-card-title {
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.08em;
        color: #9CA3AF;
        text-transform: uppercase;
        margin-bottom: 0.35rem;
    }
    .sv-metric-val {
        font-family: "Consolas", "Courier New", monospace;
        font-size: 1.15rem;
        font-weight: 700;
        color: #F3F4F6;
    }
    .sv-metric-sub {
        font-size: 0.74rem;
        color: #9CA3AF;
        margin-top: 0.25rem;
    }
    .sv-kv-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(145px, 1fr));
        gap: 0.75rem;
        align-items: center;
    }
    .sv-pill {
        display: inline-block;
        padding: 0.18rem 0.6rem;
        border-radius: 4px;
        font-family: "Consolas", "Courier New", monospace;
        font-size: 0.76rem;
        font-weight: 700;
        letter-spacing: 0.04em;
    }
    .sv-green { background: rgba(16, 185, 129, 0.14); color: #34D399; border: 1px solid rgba(16, 185, 129, 0.45); }
    .sv-orange { background: rgba(245, 158, 11, 0.16); color: #FBBF24; border: 1px solid rgba(245, 158, 11, 0.50); }
    .sv-red { background: rgba(239, 68, 68, 0.16); color: #F87171; border: 1px solid rgba(239, 68, 68, 0.50); }
    .sv-blue { background: rgba(59, 130, 246, 0.16); color: #60A5FA; border: 1px solid rgba(59, 130, 246, 0.45); }
    .sv-muted { background: rgba(156, 163, 175, 0.12); color: #9CA3AF; border: 1px solid rgba(156, 163, 175, 0.30); }

    .sv-sim-banner {
        background: rgba(245, 158, 11, 0.12);
        border: 1px solid rgba(245, 158, 11, 0.5);
        color: #FCD34D;
        padding: 0.5rem 0.9rem;
        border-radius: 6px;
        font-size: 0.84rem;
        margin-bottom: 0.8rem;
    }
    .sv-big-status {
        border-radius: 8px;
        padding: 1.05rem 1.2rem;
        text-align: center;
        font-family: "Consolas", "Courier New", monospace;
        font-size: 1.55rem;
        font-weight: 800;
        letter-spacing: 0.08em;
        margin-bottom: 0.7rem;
    }
    .sv-stop-wrap button {
        background-color: #DC2626 !important;
        border-color: #EF4444 !important;
        color: #FFFFFF !important;
        font-weight: 800 !important;
    }
    .sv-stop-wrap button:hover {
        background-color: #B91C1C !important;
        border-color: #F87171 !important;
    }
    .sv-empty-box {
        background: #0E131B;
        border: 1px dashed #253245;
        border-radius: 8px;
        padding: 2.0rem 1rem;
        text-align: center;
        color: #9CA3AF;
        font-size: 0.86rem;
    }
</style>
"""


def inject_theme() -> None:
    st.markdown(INDUSTRIAL_DARK_CSS, unsafe_allow_html=True)


def _on_sidebar_sim_change() -> None:
    new_val = bool(st.session_state.get("sidebar_sim_toggle", False))
    st.session_state["simulation_mode"] = new_val
    st.session_state["set_sim_toggle"] = new_val
    handler: ConnectionHandler = st.session_state["connection_handler"]
    if new_val and handler.get_snapshot()["connection_state"] != "DISCONNECTED":
        handler.disconnect()
    reset_session_data(st.session_state)


def render_sidebar_footer() -> None:
    """Render persistent connection & simulation status controls in the sidebar."""
    with st.sidebar:
        st.divider()
        if LOGO_PATH.exists():
            col_img, col_txt = st.columns([0.35, 0.65])
            with col_img:
                st.image(str(LOGO_PATH), width=48)
            with col_txt:
                st.markdown(f"**{APP_NAME}**\n\nv{APP_VERSION}")
        else:
            st.markdown(f"**{APP_NAME}** `v{APP_VERSION}`")

        handler: ConnectionHandler = st.session_state["connection_handler"]
        snap = handler.get_snapshot()
        is_sim = bool(st.session_state["simulation_mode"])

        if is_sim:
            st.warning("SIMULATION MODE ACTIVE")
        elif snap["connection_state"] == "CONNECTED":
            st.success(f"ESP32: {snap['port']} ({snap['baud_rate']})")
        elif snap["connection_state"] in {"RECONNECTING", "CONNECTING"}:
            st.warning(f"ESP32: {snap['connection_state']}")
        elif snap["connection_state"] in {"TIMEOUT", "ERROR"}:
            st.error(f"ESP32: {snap['connection_state']}")
        else:
            st.info("ESP32: NOT CONNECTED")

        st.session_state["sidebar_sim_toggle"] = is_sim
        st.toggle(
            "Simulation Mode",
            key="sidebar_sim_toggle",
            on_change=_on_sidebar_sim_change,
            help="Use simulated sensor streams for offline testing. Never mixes with real hardware data.",
        )

        st.caption(f"Session: `{st.session_state['session_id']}`")


def render_simulation_banner() -> None:
    """Display unmistakable warning banner whenever Simulation Mode is enabled."""
    if st.session_state.get("simulation_mode", False):
        st.markdown(
            '<div class="sv-sim-banner"><strong>SIMULATION MODE:</strong> '
            "Displaying simulated telemetry for testing and exhibition preview. "
            "No live ESP32 hardware data is shown.</div>",
            unsafe_allow_html=True,
        )
