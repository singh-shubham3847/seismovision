"""Session state, telemetry ingestion, edge detection, and CSV export helpers."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from communication.connection_handler import ConnectionHandler
from communication.protocol import TelemetryPacket
from communication.serial_manager import SerialManager
from config import (
    COMMAND_BACKWARD,
    COMMAND_FORWARD,
    COMMAND_LEFT,
    COMMAND_PROBE_DOWN,
    COMMAND_PROBE_UP,
    COMMAND_RIGHT,
    COMMAND_STOP,
    DEFAULT_IR_ACTIVE_LOW,
    DEFAULT_TILT_ACTIVE_HIGH,
    DEFAULT_TILT_DEBOUNCE_MS,
    DEFAULT_ULTRASONIC_WARN_CM,
    MAX_EVENT_HISTORY,
    MAX_READING_HISTORY,
    SESSIONS_DIR,
    SERVO_COMMANDS,
)

READING_COLUMNS = [
    "timestamp",
    "tilt_state",
    "ultrasonic_distance_cm",
    "ir_state",
    "motor_status",
    "motor_direction",
    "servo_status",
]

EVENT_COLUMNS = [
    "Time",
    "Sensor",
    "Category",
    "Event",
    "Status",
    "Tilt State",
    "Distance (cm)",
    "IR State",
    "Motor",
    "Servo",
    "Details",
]


def create_session_id(now: datetime | None = None) -> str:
    ts = now or datetime.now()
    return ts.strftime("SES-%Y%m%d-%H%M%S")


def is_ir_obstacle(ir_state: int | None, ir_active_low: bool) -> bool | None:
    """Interpret digital IR state (0/1) using configured polarity."""
    if ir_state is None:
        return None
    return (ir_state == 0) if ir_active_low else (ir_state == 1)


def init_session_state(state: Any) -> None:
    """Initialize all SEISMOVISION keys inside Streamlit session_state (or dict)."""
    if "connection_handler" not in state:
        state["connection_handler"] = ConnectionHandler(SerialManager())
    if "simulation_mode" not in state:
        state["simulation_mode"] = False
    if "servo_enabled" not in state:
        state["servo_enabled"] = True
    if "ir_active_low" not in state:
        state["ir_active_low"] = DEFAULT_IR_ACTIVE_LOW
    if "tilt_active_high" not in state:
        state["tilt_active_high"] = DEFAULT_TILT_ACTIVE_HIGH
    if "tilt_debounce_ms" not in state:
        state["tilt_debounce_ms"] = DEFAULT_TILT_DEBOUNCE_MS
    if "uno_plain_tilt_mode" not in state:
        state["uno_plain_tilt_mode"] = False
    if "ultrasonic_warn_cm" not in state:
        state["ultrasonic_warn_cm"] = DEFAULT_ULTRASONIC_WARN_CM

    if "session_id" not in state:
        reset_session_data(state)
    if "sim_state" not in state:
        state["sim_state"] = _initial_sim_state()


def _initial_sim_state() -> dict[str, Any]:
    return {
        "tilt_state": 0,
        "distance_cm": 68.4,
        "ir_state": 1,  # 1 = Clear when ir_active_low=True
        "motor_status": "STOPPED",
        "motor_direction": "NONE",
        "servo_status": "RAISED",
        "sim_started_at": datetime.now(),
        "auto_stream": True,
        "step_counter": 0,
        "last_tick_at": None,
    }


def reset_session_data(state: Any, log_init_event: bool = True) -> None:
    """Reset recorded readings, counters, and event history for a clean session."""
    now = datetime.now()
    state["session_id"] = create_session_id(now)
    state["session_start"] = now
    state["readings"] = []
    state["event_log"] = []
    state["latest_packet"] = None

    # Tilt counters & durations
    state["prev_tilt_state"] = None
    state["raw_tilt_candidate"] = None
    state["raw_tilt_candidate_since"] = None
    state["tilt_event_count"] = 0
    state["latest_tilt_event_ts"] = None
    state["tilt_normal_duration_sec"] = 0.0
    state["tilt_detected_duration_sec"] = 0.0
    state["last_tilt_sample_ts"] = None

    # IR & Ultrasonic counters
    state["prev_ir_detected"] = None
    state["ir_event_count"] = 0
    state["latest_ir_event_ts"] = None
    state["prev_us_obstacle"] = None
    state["us_obstacle_count"] = 0

    # Graph controls
    state["tilt_graph_paused"] = False
    state["tilt_graph_cleared_at"] = None
    state["dist_graph_paused"] = False
    state["dist_graph_cleared_at"] = None
    state["confirm_clear_log"] = False
    state["last_saved_export"] = None

    if log_init_event:
        is_sim = bool(state.get("simulation_mode", False))
        append_event_record(
            state["event_log"],
            sensor="System",
            category="System",
            event="Session Started",
            status="Info",
            details=(
                f"[SIMULATION MODE] Session {state['session_id']} initialized."
                if is_sim
                else f"Session {state['session_id']} initialized."
            ),
            timestamp=now,
        )


def append_event_record(
    event_log: list[dict[str, Any]],
    *,
    sensor: str,
    category: str,
    event: str,
    status: str,
    details: str,
    tilt_state: int | None = None,
    distance_cm: float | None = None,
    ir_state: int | None = None,
    motor: str = "",
    servo: str = "",
    timestamp: datetime | None = None,
) -> None:
    """Append a structured row to the session event log."""
    ts = timestamp or datetime.now()
    event_log.append(
        {
            "Time": ts.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            "Sensor": sensor,
            "Category": category,
            "Event": event,
            "Status": status,
            "Tilt State": "" if tilt_state is None else str(tilt_state),
            "Distance (cm)": "" if distance_cm is None else f"{distance_cm:.1f}",
            "IR State": "" if ir_state is None else str(ir_state),
            "Motor": motor,
            "Servo": servo,
            "Details": details,
        }
    )
    if len(event_log) > MAX_EVENT_HISTORY:
        del event_log[: len(event_log) - MAX_EVENT_HISTORY]


def _apply_tilt_polarity_and_debounce(
    state: Any, raw_tilt: int | None, received_at: datetime
) -> int | None:
    """Normalize tilt polarity (0/1) and suppress bounce shorter than tilt_debounce_ms."""
    if raw_tilt is None:
        return None
    active_high = bool(state.get("tilt_active_high", DEFAULT_TILT_ACTIVE_HIGH))
    normalized = raw_tilt if active_high else (1 - raw_tilt)

    prev = state.get("prev_tilt_state")
    debounce_ms = int(state.get("tilt_debounce_ms", DEFAULT_TILT_DEBOUNCE_MS))

    if prev is None or debounce_ms <= 0 or normalized == prev:
        state["raw_tilt_candidate"] = normalized
        state["raw_tilt_candidate_since"] = None
        return normalized

    candidate = state.get("raw_tilt_candidate")
    candidate_since: datetime | None = state.get("raw_tilt_candidate_since")
    if candidate != normalized or candidate_since is None:
        state["raw_tilt_candidate"] = normalized
        state["raw_tilt_candidate_since"] = received_at
        return prev

    elapsed_ms = (received_at - candidate_since).total_seconds() * 1000.0
    if elapsed_ms >= debounce_ms:
        state["raw_tilt_candidate_since"] = None
        return normalized
    return prev


def ingest_telemetry_packet(state: Any, pkt: TelemetryPacket) -> None:
    """Record a validated TelemetryPacket and compute edge-triggered events."""
    servo_enabled = bool(state.get("servo_enabled", True))
    effective_servo = pkt.servo_status if servo_enabled else "DISABLED"
    stable_tilt = _apply_tilt_polarity_and_debounce(
        state, pkt.tilt_state, pkt.received_at
    )

    state["latest_packet"] = TelemetryPacket(
        tilt_state=stable_tilt,
        distance_cm=pkt.distance_cm,
        ir_state=pkt.ir_state,
        motor_status=pkt.motor_status,
        motor_direction=pkt.motor_direction,
        servo_status=effective_servo,
        uptime_ms=pkt.uptime_ms,
        received_at=pkt.received_at,
    )
    state["readings"].append(
        {
            "timestamp": pkt.received_at,
            "tilt_state": stable_tilt,
            "ultrasonic_distance_cm": pkt.distance_cm,
            "ir_state": pkt.ir_state,
            "motor_status": pkt.motor_status,
            "motor_direction": pkt.motor_direction,
            "servo_status": effective_servo,
        }
    )
    if len(state["readings"]) > MAX_READING_HISTORY:
        del state["readings"][: len(state["readings"]) - MAX_READING_HISTORY]

    motor_summary = f"{pkt.motor_status} ({pkt.motor_direction})"

    # 1. Tilt edge detection (count ONLY 0 -> 1 transitions) and durations
    if stable_tilt is not None:
        last_ts = state.get("last_tilt_sample_ts")
        prev_tilt = state.get("prev_tilt_state")
        if last_ts is not None and prev_tilt in (0, 1):
            dt = (pkt.received_at - last_ts).total_seconds()
            if 0.0 < dt <= 5.0:
                if prev_tilt == 1:
                    state["tilt_detected_duration_sec"] += dt
                else:
                    state["tilt_normal_duration_sec"] += dt

        state["last_tilt_sample_ts"] = pkt.received_at
        if prev_tilt in (None, 0) and stable_tilt == 1:
            state["tilt_event_count"] += 1
            state["latest_tilt_event_ts"] = pkt.received_at
            append_event_record(
                state["event_log"],
                sensor="Tilt",
                category="Tilt events",
                event="Tilt detected",
                status="Warning",
                tilt_state=stable_tilt,
                distance_cm=pkt.distance_cm,
                ir_state=pkt.ir_state,
                motor=motor_summary,
                servo=effective_servo,
                details="Tilt sensor transitioned from 0 (Normal Position) to 1 (Tilt Detected).",
                timestamp=pkt.received_at,
            )
        elif prev_tilt == 1 and stable_tilt == 0:
            append_event_record(
                state["event_log"],
                sensor="Tilt",
                category="Tilt events",
                event="Normal position restored",
                status="Normal",
                tilt_state=stable_tilt,
                distance_cm=pkt.distance_cm,
                ir_state=pkt.ir_state,
                motor=motor_summary,
                servo=effective_servo,
                details="Tilt sensor returned to 0 (Normal Position).",
                timestamp=pkt.received_at,
            )
        state["prev_tilt_state"] = stable_tilt

    # 2. IR obstacle edge detection (using configurable polarity)
    ir_active_low = bool(state.get("ir_active_low", DEFAULT_IR_ACTIVE_LOW))
    ir_detected = is_ir_obstacle(pkt.ir_state, ir_active_low)
    if ir_detected is not None:
        prev_ir = state.get("prev_ir_detected")
        if (prev_ir is False or prev_ir is None) and ir_detected is True:
            state["ir_event_count"] += 1
            state["latest_ir_event_ts"] = pkt.received_at
            append_event_record(
                state["event_log"],
                sensor="IR",
                category="Obstacle events",
                event="IR obstacle detected",
                status="Warning",
                tilt_state=pkt.tilt_state,
                distance_cm=pkt.distance_cm,
                ir_state=pkt.ir_state,
                motor=motor_summary,
                servo=effective_servo,
                details=f"IR digital state={pkt.ir_state} interpreted as obstacle detected.",
                timestamp=pkt.received_at,
            )
        elif prev_ir is True and ir_detected is False:
            append_event_record(
                state["event_log"],
                sensor="IR",
                category="Obstacle events",
                event="IR path clear",
                status="Normal",
                tilt_state=pkt.tilt_state,
                distance_cm=pkt.distance_cm,
                ir_state=pkt.ir_state,
                motor=motor_summary,
                servo=effective_servo,
                details=f"IR digital state={pkt.ir_state} interpreted as clear.",
                timestamp=pkt.received_at,
            )
        state["prev_ir_detected"] = ir_detected

    # 3. Ultrasonic obstacle threshold transition
    warn_cm = float(state.get("ultrasonic_warn_cm", DEFAULT_ULTRASONIC_WARN_CM))
    if pkt.distance_cm is not None:
        us_obstacle = pkt.distance_cm <= warn_cm
        prev_us = state.get("prev_us_obstacle")
        if (prev_us is False or prev_us is None) and us_obstacle is True:
            state["us_obstacle_count"] += 1
            append_event_record(
                state["event_log"],
                sensor="Ultrasonic",
                category="Obstacle events",
                event="Ultrasonic obstacle",
                status="Warning",
                tilt_state=pkt.tilt_state,
                distance_cm=pkt.distance_cm,
                ir_state=pkt.ir_state,
                motor=motor_summary,
                servo=effective_servo,
                details=f"Distance {pkt.distance_cm:.1f} cm <= {warn_cm:.1f} cm threshold.",
                timestamp=pkt.received_at,
            )
        state["prev_us_obstacle"] = us_obstacle


def sync_active_telemetry(state: Any) -> None:
    """Drain live serial packets/events OR advance Simulation Mode when active."""
    if state.get("simulation_mode", False):
        _advance_simulation_if_due(state)
        return

    handler: ConnectionHandler = state["connection_handler"]
    for pkt in handler.drain_telemetry():
        ingest_telemetry_packet(state, pkt)

    for ev in handler.drain_events():
        ev_type = ev["event_type"]
        if ev_type in {"ERROR", "SAFETY_STOP"}:
            cat = "System errors"
            status = "Alert" if ev_type == "SAFETY_STOP" else "Error"
            sensor = "Motor" if ev_type == "SAFETY_STOP" else "System"
        elif ev_type == "SERVO":
            cat = "Motor events"
            status = "Info"
            sensor = "Servo"
        else:
            cat = "System"
            status = "Info"
            sensor = "System"

        append_event_record(
            state["event_log"],
            sensor=sensor,
            category=cat,
            event=ev_type.replace("_", " ").title(),
            status=status,
            details=ev["description"],
            timestamp=ev["timestamp"],
        )


def _advance_simulation_if_due(state: Any) -> None:
    """Generate deterministic SIMULATION MODE telemetry ticks at ~1 Hz."""
    sim = state["sim_state"]
    if not sim.get("auto_stream", True):
        return
    now = datetime.now()
    last_tick = sim.get("last_tick_at")
    if last_tick is not None and (now - last_tick).total_seconds() < 0.9:
        return

    sim["last_tick_at"] = now
    sim["step_counter"] += 1
    step = sim["step_counter"]

    # Deterministic smooth wave for distance in simulation preview
    base_dist = 52.0 + 18.0 * math.sin(step * 0.35)
    sim["distance_cm"] = round(max(12.0, base_dist), 1)
    uptime_ms = int((now - sim["sim_started_at"]).total_seconds() * 1000)
    servo_status = sim["servo_status"] if state.get("servo_enabled", True) else "DISABLED"

    pkt = TelemetryPacket(
        tilt_state=sim["tilt_state"],
        distance_cm=sim["distance_cm"],
        ir_state=sim["ir_state"],
        motor_status=sim["motor_status"],
        motor_direction=sim["motor_direction"],
        servo_status=servo_status,
        uptime_ms=max(0, uptime_ms),
        received_at=now,
    )
    ingest_telemetry_packet(state, pkt)


def dispatch_robot_command(state: Any, action: str) -> tuple[bool, str]:
    """Send a robot/servo command to ESP32 or update SIMULATION MODE state."""
    normalized = action.strip().upper()
    if state.get("simulation_mode", False):
        sim = state["sim_state"]
        now = datetime.now()
        if normalized in {COMMAND_FORWARD, COMMAND_BACKWARD, COMMAND_LEFT, COMMAND_RIGHT}:
            sim["motor_status"] = "RUNNING"
            sim["motor_direction"] = normalized
        elif normalized == COMMAND_STOP:
            sim["motor_status"] = "STOPPED"
            sim["motor_direction"] = "NONE"
        elif normalized == COMMAND_PROBE_UP:
            sim["servo_status"] = "RAISED"
        elif normalized == COMMAND_PROBE_DOWN:
            sim["servo_status"] = "LOWERED"

        cat = "Motor events"
        sensor = "Servo" if normalized in SERVO_COMMANDS else "Motor"
        append_event_record(
            state["event_log"],
            sensor=sensor,
            category=cat,
            event=f"Command: {normalized}",
            status="Info",
            tilt_state=sim["tilt_state"],
            distance_cm=sim["distance_cm"],
            ir_state=sim["ir_state"],
            motor=f"{sim['motor_status']} ({sim['motor_direction']})",
            servo=sim["servo_status"] if state.get("servo_enabled", True) else "DISABLED",
            details=f"[SIMULATION MODE] Executed {normalized}.",
            timestamp=now,
        )
        return True, f"[SIMULATION] {normalized} executed."

    handler: ConnectionHandler = state["connection_handler"]
    ok, msg = handler.send_command(normalized)
    pkt: TelemetryPacket | None = state.get("latest_packet")
    sensor = "Servo" if normalized in SERVO_COMMANDS else "Motor"
    append_event_record(
        state["event_log"],
        sensor=sensor,
        category="Motor events" if ok else "System errors",
        event=f"Command: {normalized}" if ok else f"Command Failed: {normalized}",
        status="Info" if ok else "Error",
        tilt_state=pkt.tilt_state if pkt else None,
        distance_cm=pkt.distance_cm if pkt else None,
        ir_state=pkt.ir_state if pkt else None,
        motor=f"{pkt.motor_status} ({pkt.motor_direction})" if pkt else "DISCONNECTED",
        servo=pkt.servo_status if pkt else "UNKNOWN",
        details=msg,
    )
    return ok, msg


def readings_to_dataframe(readings: list[dict[str, Any]]) -> pd.DataFrame:
    """Convert recorded telemetry list into a DataFrame with exact CSV columns."""
    if not readings:
        return pd.DataFrame(columns=READING_COLUMNS)
    df = pd.DataFrame(readings)
    df["timestamp"] = pd.to_datetime(df["timestamp"]).dt.strftime(
        "%Y-%m-%d %H:%M:%S.%f"
    ).str[:-3]
    for col in READING_COLUMNS:
        if col not in df.columns:
            df[col] = None
    return df[READING_COLUMNS]


def events_to_dataframe(event_log: list[dict[str, Any]]) -> pd.DataFrame:
    """Convert event log list into a Pandas DataFrame."""
    if not event_log:
        return pd.DataFrame(columns=EVENT_COLUMNS)
    df = pd.DataFrame(event_log)
    for col in EVENT_COLUMNS:
        if col not in df.columns:
            df[col] = ""
    return df[EVENT_COLUMNS]


def save_dataframe_csv(
    df: pd.DataFrame,
    filename: str,
    sessions_dir: Path = SESSIONS_DIR,
) -> Path:
    """Save DataFrame to data/sessions/ with missing values left empty."""
    sessions_dir.mkdir(parents=True, exist_ok=True)
    target = sessions_dir / filename
    df.to_csv(target, index=False, encoding="utf-8", na_rep="")
    return target
