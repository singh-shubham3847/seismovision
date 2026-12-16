"""Page 5: ROBOT CONTROL & OPTIONAL SERVO CONTROL."""

from __future__ import annotations

import streamlit as st

from communication.connection_handler import ConnectionHandler
from components.navigation import render_simulation_banner
from components.session_store import dispatch_robot_command, sync_active_telemetry
from config import (
    COMMAND_BACKWARD,
    COMMAND_FORWARD,
    COMMAND_LEFT,
    COMMAND_PROBE_DOWN,
    COMMAND_PROBE_UP,
    COMMAND_RIGHT,
    COMMAND_STOP,
    UI_REFRESH_INTERVAL_SEC,
)

st.markdown("## ROBOT CONTROL")
render_simulation_banner()

st.warning(
    "**Safety Warning:** Always test the robotic vehicle in an open, flat, and "
    "supervised area. Keep hands clear of rotating wheels and test with wheels "
    "lifted first."
)


def _install_robot_keyboard_handler(active: bool) -> None:
    """Install W/A/S/D/Space shortcuts that ONLY fire when Robot Control page is active."""
    flag = "true" if active else "false"
    st.iframe(
        f"""
        <script>
        (function() {{
            const parentDoc = window.parent.document;
            parentDoc.__svRobotControlPage = {flag};
            if (parentDoc.__svControlKeyHooked) return;
            parentDoc.__svControlKeyHooked = true;

            const keyMap = {{
                "w": "FORWARD",
                "s": "BACKWARD",
                "a": "LEFT",
                "d": "RIGHT",
                " ": "STOP"
            }};

            parentDoc.addEventListener("keydown", function(ev) {{
                if (!parentDoc.__svRobotControlPage) return;
                const tag = (ev.target && ev.target.tagName) ? ev.target.tagName.toLowerCase() : "";
                if (tag === "input" || tag === "textarea" || tag === "select") return;
                if (ev.repeat) return;

                const targetText = keyMap[ev.key.toLowerCase()];
                if (!targetText) return;

                const buttons = parentDoc.querySelectorAll("button");
                for (const btn of buttons) {{
                    const txt = (btn.innerText || "").trim().toUpperCase();
                    if (txt.includes(targetText) && !btn.disabled) {{
                        ev.preventDefault();
                        btn.click();
                        break;
                    }}
                }}
            }});
        }})();
        </script>
        """,
        height=1,
    )


@st.fragment(run_every=UI_REFRESH_INTERVAL_SEC)
def _render_control_live() -> None:
    sync_active_telemetry(st.session_state)
    is_sim = st.session_state["simulation_mode"]
    handler: ConnectionHandler = st.session_state["connection_handler"]
    snap = handler.get_snapshot()
    connected = snap["connection_state"] == "CONNECTED"
    controls_enabled = connected or is_sim
    pkt = st.session_state.get("latest_packet") if controls_enabled else None

    motor_status = pkt.motor_status if pkt else ("NOT CONNECTED" if not is_sim else "STOPPED")
    motor_dir = pkt.motor_direction if pkt else "NONE"
    servo_status = pkt.servo_status if pkt else ("NOT CONNECTED" if not is_sim else "RAISED")

    if not controls_enabled:
        st.error("ESP32 is NOT CONNECTED. Movement commands are disabled for safety.")

    left_pane, right_pane = st.columns([1.25, 1.0], gap="large")

    with left_pane:
        st.markdown('<div class="sv-sec-title">DIRECTIONAL MOTOR CONTROL</div>', unsafe_allow_html=True)

        r1c1, r1c2, r1c3 = st.columns(3, gap="small")
        with r1c2:
            if st.button(
                "▲ FORWARD",
                key="rc_forward",
                use_container_width=True,
                disabled=not controls_enabled,
                help="Move forward (Shortcut: W)",
            ):
                dispatch_robot_command(st.session_state, COMMAND_FORWARD)

        r2c1, r2c2, r2c3 = st.columns(3, gap="small")
        with r2c1:
            if st.button(
                "◀ LEFT",
                key="rc_left",
                use_container_width=True,
                disabled=not controls_enabled,
                help="Turn left (Shortcut: A)",
            ):
                dispatch_robot_command(st.session_state, COMMAND_LEFT)
        with r2c2:
            st.markdown('<div class="sv-stop-wrap">', unsafe_allow_html=True)
            if st.button(
                "■ STOP",
                key="rc_stop",
                type="primary",
                use_container_width=True,
                disabled=not controls_enabled,
                help="Emergency STOP (Shortcut: Space)",
            ):
                dispatch_robot_command(st.session_state, COMMAND_STOP)
            st.markdown("</div>", unsafe_allow_html=True)
        with r2c3:
            if st.button(
                "▶ RIGHT",
                key="rc_right",
                use_container_width=True,
                disabled=not controls_enabled,
                help="Turn right (Shortcut: D)",
            ):
                dispatch_robot_command(st.session_state, COMMAND_RIGHT)

        r3c1, r3c2, r3c3 = st.columns(3, gap="small")
        with r3c2:
            if st.button(
                "▼ BACKWARD",
                key="rc_backward",
                use_container_width=True,
                disabled=not controls_enabled,
                help="Move backward (Shortcut: S)",
            ):
                dispatch_robot_command(st.session_state, COMMAND_BACKWARD)

    with right_pane:
        st.markdown('<div class="sv-sec-title">MOTOR &amp; COMMAND TELEMETRY</div>', unsafe_allow_html=True)
        last_cmd = snap.get("last_command") or "None"
        st.markdown(
            f"""
            <div class="sv-card">
                <div class="sv-kv-grid">
                    <div><div class="sv-card-title">Motor Status</div><div class="sv-metric-val">{motor_status}</div></div>
                    <div><div class="sv-card-title">Commanded Direction</div><div class="sv-metric-val">{motor_dir}</div></div>
                    <div><div class="sv-card-title">Last Sent Command</div><div class="sv-metric-val">{last_cmd}</div></div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Section 9: Optional SG90 Servo Control (hidden if disabled in Settings)
        if st.session_state.get("servo_enabled", True):
            st.markdown('<div class="sv-sec-title">SG90 SERVO PROBE CONTROL</div>', unsafe_allow_html=True)
            raised_pill = (
                '<span class="sv-pill sv-green">PROBE RAISED ●</span>'
                if servo_status == "RAISED"
                else '<span class="sv-pill sv-muted">PROBE RAISED</span>'
            )
            lowered_pill = (
                '<span class="sv-pill sv-blue">PROBE LOWERED ●</span>'
                if servo_status == "LOWERED"
                else '<span class="sv-pill sv-muted">PROBE LOWERED</span>'
            )
            st.markdown(
                f"""
                <div class="sv-card">
                    <div class="sv-card-title">Servo Status: <b>{servo_status}</b></div>
                    <div style="margin-top:6px;">{raised_pill} &nbsp; {lowered_pill}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            sc1, sc2 = st.columns(2, gap="small")
            with sc1:
                if st.button(
                    "PROBE UP",
                    key="rc_probe_up",
                    use_container_width=True,
                    disabled=not controls_enabled,
                ):
                    dispatch_robot_command(st.session_state, COMMAND_PROBE_UP)
            with sc2:
                if st.button(
                    "PROBE DOWN",
                    key="rc_probe_down",
                    use_container_width=True,
                    disabled=not controls_enabled,
                ):
                    dispatch_robot_command(st.session_state, COMMAND_PROBE_DOWN)


_render_control_live()

kb_on = st.checkbox(
    "Enable Keyboard Controls (W = Forward, S = Backward, A = Left, D = Right, Space = Stop)",
    value=True,
    key="rc_keyboard_toggle",
)
is_sim_now = st.session_state["simulation_mode"]
is_conn_now = st.session_state["connection_handler"].get_snapshot()["connection_state"] == "CONNECTED"
_install_robot_keyboard_handler(bool(kb_on and (is_sim_now or is_conn_now)))
