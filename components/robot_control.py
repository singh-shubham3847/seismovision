"""Robot movement, emergency stop, and SG90 servo probe control panels."""

from __future__ import annotations

from datetime import datetime
from typing import Callable

import streamlit as st
import streamlit.components.v1 as components

from config import (
    COMMAND_BACKWARD,
    COMMAND_FORWARD,
    COMMAND_LEFT,
    COMMAND_PROBE_DOWN,
    COMMAND_PROBE_UP,
    COMMAND_RIGHT,
    COMMAND_STOP,
)


def _inject_keyboard_listener(enabled: bool) -> None:
    """Bind W/A/S/D/Space/Q/E keyboard shortcuts to dashboard control buttons."""
    if not enabled:
        return
    components.html(
        """
        <script>
        (function() {
            const parentDoc = window.parent.document;
            if (parentDoc.__svKeyHandlerInstalled) return;
            parentDoc.__svKeyHandlerInstalled = true;

            const keyToLabel = {
                "w": "FORWARD",
                "arrowup": "FORWARD",
                "s": "BACKWARD",
                "arrowdown": "BACKWARD",
                "a": "LEFT",
                "arrowleft": "LEFT",
                "d": "RIGHT",
                "arrowright": "RIGHT",
                " ": "STOP",
                "x": "STOP",
                "q": "PROBE UP",
                "e": "PROBE DOWN"
            };

            parentDoc.addEventListener("keydown", function(ev) {
                if (!parentDoc.__svShortcutsActive) return;
                const tag = (ev.target && ev.target.tagName) ? ev.target.tagName.toLowerCase() : "";
                if (tag === "input" || tag === "textarea" || tag === "select") return;
                if (ev.repeat) return;

                const mapped = keyToLabel[ev.key.toLowerCase()];
                if (!mapped) return;

                const buttons = parentDoc.querySelectorAll("button");
                for (const btn of buttons) {
                    const txt = (btn.innerText || "").toUpperCase();
                    if (txt.includes(mapped) && !btn.disabled) {
                        ev.preventDefault();
                        btn.click();
                        break;
                    }
                }
            });
        })();
        window.parent.document.__svShortcutsActive = true;
        </script>
        """,
        height=0,
    )


def _disable_keyboard_listener() -> None:
    components.html(
        """
        <script>
        if (window.parent && window.parent.document) {
            window.parent.document.__svShortcutsActive = false;
        }
        </script>
        """,
        height=0,
    )


def render_robot_control_panel(
    *,
    controls_enabled: bool,
    is_demo: bool,
    motor_status: str,
    direction: str,
    on_command: Callable[[str], None],
) -> None:
    """Render Panel B: Robot movement & STOP controls."""
    badge = '<span class="sv-badge sv-badge-demo">DEMO</span>' if is_demo else ""
    st.markdown(
        f'<div class="sv-section-header">B. ROBOT CONTROL PANEL {badge}</div>',
        unsafe_allow_html=True,
    )

    if not controls_enabled:
        st.info("Connect ESP32 via USB Serial (or enable Demo Mode) to activate controls.")

    # D-Pad Layout
    r1_c1, r1_c2, r1_c3 = st.columns(3, gap="small")
    with r1_c2:
        if st.button(
            "▲ FORWARD",
            key="cmd_forward",
            use_container_width=True,
            disabled=not controls_enabled,
            help="Shortcut: W or Up Arrow",
        ):
            on_command(COMMAND_FORWARD)

    r2_c1, r2_c2, r2_c3 = st.columns(3, gap="small")
    with r2_c1:
        if st.button(
            "◀ LEFT",
            key="cmd_left",
            use_container_width=True,
            disabled=not controls_enabled,
            help="Shortcut: A or Left Arrow",
        ):
            on_command(COMMAND_LEFT)
    with r2_c2:
        st.markdown('<div class="sv-stop-wrap">', unsafe_allow_html=True)
        if st.button(
            "■ STOP",
            key="cmd_stop",
            type="primary",
            use_container_width=True,
            disabled=not controls_enabled,
            help="Immediately halt both DC motors (Shortcut: Space or X)",
        ):
            on_command(COMMAND_STOP)
        st.markdown("</div>", unsafe_allow_html=True)
    with r2_c3:
        if st.button(
            "▶ RIGHT",
            key="cmd_right",
            use_container_width=True,
            disabled=not controls_enabled,
            help="Shortcut: D or Right Arrow",
        ):
            on_command(COMMAND_RIGHT)

    r3_c1, r3_c2, r3_c3 = st.columns(3, gap="small")
    with r3_c2:
        if st.button(
            "▼ BACKWARD",
            key="cmd_backward",
            use_container_width=True,
            disabled=not controls_enabled,
            help="Shortcut: S or Down Arrow",
        ):
            on_command(COMMAND_BACKWARD)

    # Probe quick controls right inside Robot Control Panel per brief 4.B
    p1, p2 = st.columns(2, gap="small")
    with p1:
        if st.button(
            "▲ PROBE UP",
            key="cmd_probe_up_ctrl",
            use_container_width=True,
            disabled=not controls_enabled,
            help="Raise SG90 probe (Shortcut: Q)",
        ):
            on_command(COMMAND_PROBE_UP)
    with p2:
        if st.button(
            "▼ PROBE DOWN",
            key="cmd_probe_down_ctrl",
            use_container_width=True,
            disabled=not controls_enabled,
            help="Lower SG90 probe (Shortcut: E)",
        ):
            on_command(COMMAND_PROBE_DOWN)

    st.caption(
        f"Active Motion: **{motor_status}** (`{direction}`)"
    )

    kb_enabled = st.checkbox(
        "Keyboard controls (W/A/S/D, Space = STOP, Q/E = Probe)",
        value=True,
        key="enable_keyboard_shortcuts",
        disabled=not controls_enabled,
    )
    if controls_enabled and kb_enabled:
        _inject_keyboard_listener(True)
    else:
        _disable_keyboard_listener()


def render_servo_probe_panel(
    *,
    controls_enabled: bool,
    is_demo: bool,
    servo_status: str,
    servo_command_status: str,
    last_servo_op_time: datetime | None,
    on_command: Callable[[str], None],
) -> None:
    """Render Panel E: SG90 Servo & Probe Panel."""
    badge = '<span class="sv-badge sv-badge-demo">DEMO</span>' if is_demo else ""
    st.markdown(
        f'<div class="sv-section-header">E. SERVO &amp; PROBE PANEL {badge}</div>',
        unsafe_allow_html=True,
    )

    status_class = "sv-emerald" if servo_status == "RAISED" else (
        "sv-cyan" if servo_status == "LOWERED" else "sv-muted"
    )
    last_ts = last_servo_op_time.strftime("%H:%M:%S") if last_servo_op_time else "--:--:--"

    st.markdown(
        f"""
        <div class="sv-card">
            <div class="sv-kv-row">
                <div>
                    <span class="sv-label">PROBE STATUS</span>
                    <div class="sv-value {status_class}">{servo_status}</div>
                </div>
                <div>
                    <span class="sv-label">SERVO COMMAND STATUS</span>
                    <div class="sv-value">{servo_command_status}</div>
                </div>
                <div>
                    <span class="sv-label">LAST OPERATION</span>
                    <div class="sv-value">{last_ts}</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns(2, gap="small")
    with c1:
        if st.button(
            "Raise Probe (SG90)",
            key="servo_panel_up",
            use_container_width=True,
            disabled=not controls_enabled,
        ):
            on_command(COMMAND_PROBE_UP)
    with c2:
        if st.button(
            "Lower Probe (SG90)",
            key="servo_panel_down",
            use_container_width=True,
            disabled=not controls_enabled,
        ):
            on_command(COMMAND_PROBE_DOWN)
