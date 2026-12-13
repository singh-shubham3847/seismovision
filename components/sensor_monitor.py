"""Binary tilt sensor monitoring panel and event timeline chart."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import plotly.graph_objects as go
import streamlit as st


def render_sensor_monitor(
    *,
    tilt_state: str,
    latest_event_ts: datetime | None,
    total_events: int,
    comm_status: str,
    tilt_history: list[dict[str, Any]],
    is_demo: bool,
) -> None:
    """Render Panel C: Binary Tilt Sensor Monitoring Panel."""
    badge = '<span class="sv-badge sv-badge-demo">DEMO</span>' if is_demo else ""
    st.markdown(
        f'<div class="sv-section-header">C. SENSOR MONITORING PANEL {badge}</div>',
        unsafe_allow_html=True,
    )

    if tilt_state == "DETECTED":
        state_html = '<span class="sv-pill sv-pill-amber">DETECTED</span>'
    elif tilt_state == "CLEAR":
        state_html = '<span class="sv-pill sv-pill-green">CLEAR</span>'
    else:
        state_html = '<span class="sv-pill sv-pill-muted">NO DATA</span>'

    if comm_status == "ACTIVE":
        comm_class = "sv-emerald"
    elif comm_status in {"DEMO"}:
        comm_class = "sv-amber"
    elif comm_status in {"STALE", "RECONNECTING"}:
        comm_class = "sv-amber"
    else:
        comm_class = "sv-muted"

    latest_str = (
        latest_event_ts.strftime("%H:%M:%S")
        if latest_event_ts is not None
        else "No events"
    )

    st.markdown(
        f"""
        <div class="sv-card">
            <div class="sv-kv-row">
                <div>
                    <span class="sv-label">TILT SENSOR STATE</span>
                    <div style="margin-top:4px;">{state_html}</div>
                </div>
                <div>
                    <span class="sv-label">LATEST EVENT</span>
                    <div class="sv-value">{latest_str}</div>
                </div>
                <div>
                    <span class="sv-label">TOTAL DETECTED EVENTS</span>
                    <div class="sv-value sv-cyan">{total_events}</div>
                </div>
                <div>
                    <span class="sv-label">SENSOR COMM STATUS</span>
                    <div class="sv-value {comm_class}">{comm_status}</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.caption(
        "Binary tilt/event switch monitoring only (DETECTED / CLEAR). "
        "No accelerometer or vibration metrics are inferred."
    )

    if not tilt_history:
        st.markdown(
            '<div class="sv-empty-chart">No tilt state transitions recorded in this session yet.</div>',
            unsafe_allow_html=True,
        )
        return

    times = [item["timestamp"] for item in tilt_history]
    values = [1 if item["detected"] else 0 for item in tilt_history]
    labels = [
        f"{'DETECTED' if item['detected'] else 'CLEAR'} @ {item['grid']}"
        for item in tilt_history
    ]
    colors = ["#F59E0B" if item["detected"] else "#10B981" for item in tilt_history]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=times,
            y=values,
            mode="lines+markers",
            line={"shape": "hv", "color": "#06B6D4", "width": 2},
            marker={"size": 8, "color": colors},
            text=labels,
            hovertemplate="%{text}<br>%{x|%H:%M:%S}<extra></extra>",
            name="Tilt State",
        )
    )
    fig.update_layout(
        height=210,
        margin={"l": 12, "r": 12, "t": 18, "b": 16},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#0E141D",
        font={"color": "#9FB0C3", "size": 11},
        xaxis={
            "showgrid": True,
            "gridcolor": "#1E293B",
            "title": None,
        },
        yaxis={
            "tickvals": [0, 1],
            "ticktext": ["CLEAR", "DETECTED"],
            "range": [-0.25, 1.3],
            "showgrid": True,
            "gridcolor": "#1E293B",
            "title": None,
        },
        showlegend=False,
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
