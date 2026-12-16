"""Page 9: ABOUT PROJECT."""

from __future__ import annotations

import streamlit as st

from components.navigation import render_simulation_banner
from config import APP_NAME, APP_VERSION, LOGO_PATH

st.markdown("## ABOUT PROJECT")
render_simulation_banner()

c_logo, c_desc = st.columns([0.22, 0.78])
with c_logo:
    if LOGO_PATH.exists():
        st.image(str(LOGO_PATH), width=130)
with c_desc:
    st.markdown(f"### Project: {APP_NAME} (`v{APP_VERSION}`)")
    st.write(
        "SEISMOVISION is a laptop-based monitoring and control platform developed for an "
        "ESP32-powered robotic prototype. It receives real-time information from multiple "
        "sensors, visualizes tilt detection and obstacle distance, records sensor events "
        "and provides remote control of the robotic vehicle."
    )

st.markdown('<div class="sv-sec-title">HARDWARE COMPONENTS</div>', unsafe_allow_html=True)
st.markdown(
    """
- **ESP32 Development Board** — Central microcontroller and USB Serial telemetry bridge (Wi-Fi ready architecture)
- **L298N Motor Driver** — Dual H-bridge driver for differential drive control
- **DC Geared Motors** — Two-wheel robotic chassis propulsion with caster wheel
- **Digital Tilt Sensor** — Binary event detection (`0` = Normal, `1` = Tilt detected)
- **HC-SR04 Ultrasonic Sensor** — Forward obstacle distance measurement (cm)
- **IR Sensor** — Digital proximity / obstacle detection with configurable polarity
- **Optional SG90 Servo** — Mechanical probe raise/lower actuator (enable or disable in Settings)
"""
)

st.markdown('<div class="sv-sec-title">SCIENTIFIC SCOPE &amp; LIMITATIONS</div>', unsafe_allow_html=True)
st.warning(
    "This educational robotics prototype monitors **binary tilt events** and **nearby obstacles**. "
    "It does **not** include an accelerometer (such as ADXL345) and is **not** a calibrated "
    "scientific seismograph, underground mapper, or earthquake prediction system."
)
