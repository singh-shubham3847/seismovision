"""5x5 manual grid position tracking component (A1..E5)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

import streamlit as st

from config import GRID_COLS, GRID_COORDINATES, GRID_ROWS


def init_grid_state() -> dict[str, dict[str, Any]]:
    """Initialize metadata dictionary for all 25 manual grid cells."""
    return {
        coord: {
            "visits": 0,
            "tilt_events": 0,
            "last_selected": None,
            "last_tilt_at": None,
        }
        for coord in GRID_COORDINATES
    }


def select_grid_cell(
    grid_state: dict[str, dict[str, Any]],
    cell: str,
    timestamp: datetime | None = None,
) -> None:
    """Record manual operator selection of a grid cell."""
    if cell not in grid_state:
        raise ValueError(f"Invalid grid coordinate '{cell}'.")
    ts = timestamp or datetime.now()
    entry = grid_state[cell]
    entry["visits"] += 1
    entry["last_selected"] = ts.strftime("%H:%M:%S")


def record_grid_tilt_event(
    grid_state: dict[str, dict[str, Any]],
    cell: str,
    timestamp: datetime | None = None,
) -> None:
    """Increment tilt event counter and timestamp for the specified grid cell."""
    if cell not in grid_state:
        return
    ts = timestamp or datetime.now()
    entry = grid_state[cell]
    entry["tilt_events"] += 1
    entry["last_tilt_at"] = ts.strftime("%H:%M:%S")


def render_grid_tracker(
    current_cell: str,
    grid_state: dict[str, dict[str, Any]],
    is_demo: bool,
    on_select: Callable[[str], None],
) -> None:
    """Render Panel D: 5x5 manual grid monitoring panel."""
    badge = '<span class="sv-badge sv-badge-demo">DEMO</span>' if is_demo else ""
    st.markdown(
        f'<div class="sv-section-header">D. GRID MONITORING PANEL (5 × 5) {badge}</div>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Manual operator grid selection (A1–E5). The robot does **not** use autonomous positioning."
    )

    for row in GRID_ROWS:
        cols = st.columns(len(GRID_COLS), gap="small")
        for idx, col_num in enumerate(GRID_COLS):
            coord = f"{row}{col_num}"
            info = grid_state.get(coord, {})
            tilt_count = info.get("tilt_events", 0)
            is_selected = coord == current_cell
            label = f"{coord}"
            if is_selected and tilt_count > 0:
                label = f"[{coord}] !{tilt_count}"
            elif is_selected:
                label = f"[{coord}]"
            elif tilt_count > 0:
                label = f"{coord} ({tilt_count})"

            with cols[idx]:
                if st.button(
                    label,
                    key=f"grid_btn_{coord}",
                    type="primary" if is_selected else "secondary",
                    use_container_width=True,
                    help=(
                        f"Cell {coord} | Visits: {info.get('visits', 0)} | "
                        f"Tilt Events: {tilt_count}"
                    ),
                ):
                    on_select(coord)
                    st.rerun()

    cell_info = grid_state.get(current_cell, {})
    last_sel = cell_info.get("last_selected") or "--:--:--"
    last_tilt = cell_info.get("last_tilt_at") or "None"
    st.markdown(
        f"""
        <div class="sv-card sv-grid-summary">
            <div class="sv-kv-row">
                <div><span class="sv-label">SELECTED CELL</span><div class="sv-value sv-cyan">{current_cell}</div></div>
                <div><span class="sv-label">VISITS</span><div class="sv-value">{cell_info.get('visits', 0)}</div></div>
                <div><span class="sv-label">TILT EVENTS</span><div class="sv-value">{cell_info.get('tilt_events', 0)}</div></div>
                <div><span class="sv-label">LAST SELECTED</span><div class="sv-value">{last_sel}</div></div>
                <div><span class="sv-label">LAST TILT AT CELL</span><div class="sv-value">{last_tilt}</div></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
