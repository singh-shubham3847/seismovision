"""Real-time Plotly charts for Tilt digital state and Ultrasonic distance."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import plotly.graph_objects as go
import streamlit as st


def build_tilt_figure(
    readings: list[dict[str, Any]],
    *,
    window_seconds: int = 60,
    cleared_at: datetime | None = None,
) -> go.Figure | None:
    """Create oscilloscope-style Plotly step graph of digital tilt state (0/1)."""
    now = datetime.now()
    cutoff = now - timedelta(seconds=window_seconds)
    if cleared_at is not None and cleared_at > cutoff:
        cutoff = cleared_at

    points = [
        r
        for r in readings
        if r.get("tilt_state") in (0, 1) and r["timestamp"] >= cutoff
    ]
    if not points:
        return None

    times = [p["timestamp"] for p in points]
    values = [p["tilt_state"] for p in points]
    colors = ["#F59E0B" if v == 1 else "#10B981" for v in values]
    labels = ["1 — TILT DETECTED" if v == 1 else "0 — NORMAL POSITION" for v in values]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=times,
            y=values,
            mode="lines+markers",
            line={"shape": "hv", "color": "#38BDF8", "width": 2.6},
            fill="tozeroy",
            fillcolor="rgba(56, 189, 248, 0.14)",
            marker={"size": 7, "color": colors, "line": {"width": 1, "color": "#0E131B"}},
            text=labels,
            hovertemplate="<b>%{text}</b><br>Timestamp: %{x|%H:%M:%S.%L}<extra></extra>",
            name="Digital Tilt Signal",
        )
    )
    fig.add_hline(y=0, line_color="#10B981", line_width=1, opacity=0.45)
    fig.add_hline(y=1, line_color="#F59E0B", line_width=1, line_dash="dot", opacity=0.45)
    fig.update_layout(
        height=320,
        margin={"l": 16, "r": 16, "t": 22, "b": 24},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#0A0F16",
        font={"color": "#D1D5DB", "size": 12},
        xaxis={
            "title": "Time (seconds)",
            "range": [max(cutoff, times[0]), max(now, times[-1])],
            "showgrid": True,
            "gridcolor": "#1E293B",
            "zeroline": False,
        },
        yaxis={
            "title": "Digital Logic State",
            "tickvals": [0, 1],
            "ticktext": ["0 (Normal Position)", "1 (Tilt Detected)"],
            "range": [-0.18, 1.25],
            "showgrid": True,
            "gridcolor": "#1E293B",
            "zeroline": False,
        },
        showlegend=False,
    )
    return fig


def build_distance_figure(
    readings: list[dict[str, Any]],
    *,
    window_seconds: int = 60,
    warn_cm: float = 25.0,
    cleared_at: datetime | None = None,
) -> go.Figure | None:
    """Create Plotly real-time line chart of HC-SR04 ultrasonic distance (cm)."""
    now = datetime.now()
    cutoff = now - timedelta(seconds=window_seconds)
    if cleared_at is not None and cleared_at > cutoff:
        cutoff = cleared_at

    points = [
        r
        for r in readings
        if r.get("ultrasonic_distance_cm") is not None and r["timestamp"] >= cutoff
    ]
    if not points:
        return None

    times = [p["timestamp"] for p in points]
    dists = [p["ultrasonic_distance_cm"] for p in points]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=times,
            y=dists,
            mode="lines+markers",
            line={"color": "#38BDF8", "width": 2.2},
            marker={
                "size": 6,
                "color": ["#EF4444" if d <= warn_cm else "#38BDF8" for d in dists],
            },
            hovertemplate="Distance: <b>%{y:.1f} cm</b><br>Time: %{x|%H:%M:%S}<extra></extra>",
            name="Distance (cm)",
        )
    )
    fig.add_hline(
        y=warn_cm,
        line_dash="dash",
        line_color="#F59E0B",
        annotation_text=f"Obstacle Threshold ({warn_cm:.0f} cm)",
        annotation_position="top left",
    )
    fig.update_layout(
        height=310,
        margin={"l": 16, "r": 16, "t": 22, "b": 24},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#0E131B",
        font={"color": "#D1D5DB", "size": 12},
        xaxis={
            "title": "Time",
            "range": [max(cutoff, times[0]), max(now, times[-1])],
            "showgrid": True,
            "gridcolor": "#1F2937",
        },
        yaxis={
            "title": "Distance (cm)",
            "rangemode": "tozero",
            "showgrid": True,
            "gridcolor": "#1F2937",
        },
        showlegend=False,
    )
    return fig


def render_empty_chart(message: str) -> None:
    st.markdown(f'<div class="sv-empty-box">{message}</div>', unsafe_allow_html=True)
