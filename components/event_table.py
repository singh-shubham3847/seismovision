"""Searchable and filterable event log and tilt timeline tables."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from components.session_store import events_to_dataframe

CATEGORY_FILTERS = [
    "All events",
    "Tilt events",
    "Obstacle events",
    "Motor events",
    "System errors",
]


def filter_event_dataframe(
    df: pd.DataFrame,
    *,
    category_filter: str = "All events",
    search_text: str = "",
) -> pd.DataFrame:
    """Filter event DataFrame by category and free-text search."""
    if df.empty:
        return df
    out = df.copy()
    if category_filter and category_filter != "All events":
        out = out[out["Category"] == category_filter]
    if search_text and search_text.strip():
        needle = search_text.strip().lower()
        mask = (
            out["Event"].astype(str).str.lower().str.contains(needle, na=False)
            | out["Sensor"].astype(str).str.lower().str.contains(needle, na=False)
            | out["Details"].astype(str).str.lower().str.contains(needle, na=False)
        )
        out = out[mask]
    return out


def render_tilt_timeline_table(event_log: list[dict[str, Any]]) -> None:
    """Section 5.D: Chronological Tilt Event Timeline (Time | Sensor | Event | Status)."""
    df = events_to_dataframe(event_log)
    if df.empty:
        st.info("No tilt events recorded in this session yet.")
        return
    tilt_df = df[df["Sensor"] == "Tilt"][["Time", "Sensor", "Event", "Status"]]
    if tilt_df.empty:
        st.info("No tilt events recorded in this session yet.")
        return
    st.dataframe(
        tilt_df.iloc[::-1].reset_index(drop=True),
        use_container_width=True,
        height=230,
        hide_index=True,
    )
