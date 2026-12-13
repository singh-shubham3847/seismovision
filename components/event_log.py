"""Experiment event log and CSV export component."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from config import EVENT_TYPES, MAX_LOG_ENTRIES, SESSIONS_DIR

LOG_COLUMNS = [
    "Timestamp",
    "Event Type",
    "Grid Position",
    "Tilt Sensor State",
    "Robot Status",
    "Servo State",
    "Description",
]


def create_session_id(now: datetime | None = None) -> str:
    """Generate a human-readable experiment session identifier."""
    ts = now or datetime.now()
    return ts.strftime("SES-%Y%m%d-%H%M%S")


def append_event(
    log_entries: list[dict[str, Any]],
    *,
    event_type: str,
    grid_position: str,
    tilt_state: str,
    robot_status: str,
    description: str,
    servo_status: str = "UNKNOWN",
    timestamp: datetime | None = None,
) -> None:
    """Append a structured experiment event, keeping bounded history."""
    ts = timestamp or datetime.now()
    log_entries.append(
        {
            "Timestamp": ts.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            "Event Type": event_type,
            "Grid Position": grid_position or "--",
            "Tilt Sensor State": tilt_state or "UNKNOWN",
            "Robot Status": robot_status or "UNKNOWN",
            "Servo State": servo_status or "UNKNOWN",
            "Description": description,
        }
    )
    if len(log_entries) > MAX_LOG_ENTRIES:
        del log_entries[: len(log_entries) - MAX_LOG_ENTRIES]


def events_to_dataframe(log_entries: list[dict[str, Any]]) -> pd.DataFrame:
    """Convert event list into a normalized Pandas DataFrame."""
    if not log_entries:
        return pd.DataFrame(columns=LOG_COLUMNS)
    df = pd.DataFrame(log_entries)
    for col in LOG_COLUMNS:
        if col not in df.columns:
            df[col] = ""
    return df[LOG_COLUMNS]


def filter_events_df(
    df: pd.DataFrame,
    *,
    event_types: list[str] | None = None,
    grid_positions: list[str] | None = None,
    tilt_states: list[str] | None = None,
    search_text: str = "",
) -> pd.DataFrame:
    """Filter event DataFrame by type, grid cell, tilt state, and search text."""
    if df.empty:
        return df
    filtered = df.copy()
    if event_types:
        filtered = filtered[filtered["Event Type"].isin(event_types)]
    if grid_positions:
        filtered = filtered[filtered["Grid Position"].isin(grid_positions)]
    if tilt_states:
        filtered = filtered[filtered["Tilt Sensor State"].isin(tilt_states)]
    if search_text and search_text.strip():
        needle = search_text.strip().lower()
        mask = (
            filtered["Description"].astype(str).str.lower().str.contains(needle, na=False)
            | filtered["Robot Status"].astype(str).str.lower().str.contains(needle, na=False)
            | filtered["Event Type"].astype(str).str.lower().str.contains(needle, na=False)
        )
        filtered = filtered[mask]
    return filtered


def save_session_csv(
    df: pd.DataFrame,
    session_id: str,
    sessions_dir: Path = SESSIONS_DIR,
) -> Path:
    """Persist the session DataFrame to a CSV file inside data/sessions/."""
    sessions_dir.mkdir(parents=True, exist_ok=True)
    safe_id = "".join(c for c in session_id if c.isalnum() or c in {"-", "_"}) or "session"
    target = sessions_dir / f"seismovision_{safe_id}.csv"
    df.to_csv(target, index=False, encoding="utf-8")
    return target


def render_event_log_and_export(
    log_entries: list[dict[str, Any]],
    session_id: str,
    is_demo: bool,
    on_clear_log: Any,
) -> None:
    """Render Panel F (Event Log) and Panel G (Data Export)."""
    st.markdown(
        '<div class="sv-section-header">F. EXPERIMENT EVENT LOG &amp; G. DATA EXPORT</div>',
        unsafe_allow_html=True,
    )

    df = events_to_dataframe(log_entries)

    # Filter bar
    fcol1, fcol2, fcol3, fcol4 = st.columns([1.3, 1.1, 1.1, 1.5])
    with fcol1:
        available_types = sorted(
            set(EVENT_TYPES) | set(df["Event Type"].dropna().unique().tolist())
        )
        selected_types = st.multiselect(
            "Event Type",
            options=available_types,
            default=[],
            placeholder="All types",
            key="log_filter_types",
        )
    with fcol2:
        available_grids = sorted(
            df["Grid Position"].dropna().unique().tolist()
        )
        selected_grids = st.multiselect(
            "Grid Position",
            options=available_grids,
            default=[],
            placeholder="All cells",
            key="log_filter_grids",
        )
    with fcol3:
        available_tilts = sorted(
            df["Tilt Sensor State"].dropna().unique().tolist()
        )
        selected_tilts = st.multiselect(
            "Tilt State",
            options=available_tilts,
            default=[],
            placeholder="All states",
            key="log_filter_tilts",
        )
    with fcol4:
        search_text = st.text_input(
            "Search Description",
            value="",
            placeholder="Filter text...",
            key="log_filter_search",
        )

    filtered_df = filter_events_df(
        df,
        event_types=selected_types,
        grid_positions=selected_grids,
        tilt_states=selected_tilts,
        search_text=search_text,
    )

    # Display newest events at the top for live monitoring
    display_df = filtered_df.iloc[::-1].reset_index(drop=True)

    st.caption(
        f"Showing **{len(display_df)}** of **{len(df)}** logged events"
        + (" — **[DEMO DATA]**" if is_demo else "")
    )

    st.dataframe(
        display_df,
        use_container_width=True,
        height=290,
        hide_index=True,
        column_config={
            "Timestamp": st.column_config.TextColumn("Timestamp", width="medium"),
            "Event Type": st.column_config.TextColumn("Event Type", width="small"),
            "Grid Position": st.column_config.TextColumn("Grid", width="small"),
            "Tilt Sensor State": st.column_config.TextColumn("Tilt Sensor", width="small"),
            "Robot Status": st.column_config.TextColumn("Robot Status", width="medium"),
            "Servo State": st.column_config.TextColumn("Servo", width="small"),
            "Description": st.column_config.TextColumn("Description", width="large"),
        },
    )

    # Action row: Export CSV, Save to Disk, Clear Log with Confirmation
    ecol1, ecol2, ecol3, ecol4 = st.columns([1.4, 1.4, 1.2, 2.0])

    csv_bytes = df.to_csv(index=False).encode("utf-8")
    filename = f"seismovision_{session_id}{'_DEMO' if is_demo else ''}.csv"

    with ecol1:
        st.download_button(
            label="Export Session CSV",
            data=csv_bytes,
            file_name=filename,
            mime="text/csv",
            use_container_width=True,
            disabled=df.empty,
            key="btn_download_csv",
        )

    with ecol2:
        if st.button(
            "Save CSV to Sessions",
            use_container_width=True,
            disabled=df.empty,
            key="btn_save_session_disk",
        ):
            saved_path = save_session_csv(df, f"{session_id}{'_DEMO' if is_demo else ''}")
            st.session_state["last_saved_csv"] = str(saved_path)

    with ecol3:
        if not st.session_state.get("confirm_clear_log", False):
            if st.button(
                "Clear Log",
                use_container_width=True,
                disabled=df.empty,
                key="btn_request_clear_log",
            ):
                st.session_state["confirm_clear_log"] = True
                st.rerun()

    with ecol4:
        if st.session_state.get("confirm_clear_log", False):
            c_yes, c_no = st.columns(2)
            with c_yes:
                if st.button(
                    "Confirm Clear",
                    type="primary",
                    use_container_width=True,
                    key="btn_confirm_clear_log",
                ):
                    st.session_state["confirm_clear_log"] = False
                    on_clear_log()
                    st.rerun()
            with c_no:
                if st.button(
                    "Cancel",
                    use_container_width=True,
                    key="btn_cancel_clear_log",
                ):
                    st.session_state["confirm_clear_log"] = False
                    st.rerun()
        elif st.session_state.get("last_saved_csv"):
            st.caption(f"Saved: `{Path(st.session_state['last_saved_csv']).name}`")
