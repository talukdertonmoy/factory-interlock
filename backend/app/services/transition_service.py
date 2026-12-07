
import json
import uuid
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from ..models import (
    Junction,
    JunctionState,
    TransitionState,
    ControllerCommand,
)


# Implementation assumption: controller commands expire after 10 seconds.
CONTROLLER_TIMEOUT_SECONDS = 10


def now_utc():
    # Naive UTC is used consistently for SQLite DateTime columns.
    return datetime.utcnow()


def signals_for(direction, color):
    signals = {
        "NORTH": "RED",
        "SOUTH": "RED",
        "EAST": "RED",
        "WEST": "RED",
    }

    if direction == "NS":
        signals["NORTH"] = color
        signals["SOUTH"] = color
    elif direction == "EW":
        signals["EAST"] = color
        signals["WEST"] = color

    return signals


def issue_command(
    db: Session,
    junction_id: int,
    command_type: str,
    signals: dict,
):
    current_time = now_utc()

    command = ControllerCommand(
        command_id=str(uuid.uuid4()),
        junction_id=junction_id,
        command_type=command_type,
        requested_signals=json.dumps(signals),
        status="PENDING",
        created_at=current_time,
        timeout_at=current_time + timedelta(
            seconds=CONTROLLER_TIMEOUT_SECONDS
        ),
    )

    db.add(command)

    # Desired state changes when a command is issued.
    state = db.query(JunctionState).filter_by(
        junction_id=junction_id
    ).first()

    if not state:
        raise ValueError("Junction state not found")

    state.desired_signals = json.dumps(signals)

    return command


def mark_command_timeout(db: Session, command: ControllerCommand):
    """
    Mark an unacknowledged controller command as timed out.

    Actual signals are deliberately not modified because the
    controller has not confirmed execution.
    """

    if command.status != "PENDING":
        return False

    junction = db.query(Junction).filter_by(
        id=command.junction_id
    ).first()

    state = db.query(JunctionState).filter_by(
        junction_id=command.junction_id
    ).first()

    transition = db.query(TransitionState).filter_by(
        junction_id=command.junction_id
    ).first()

    command.status = "TIMEOUT"

    if junction:
        junction.mode = "DEGRADED"
        junction.controller_status = "ERROR"

    if state:
        state.phase = "DEGRADED"

    if transition:
        transition.stage = "DEGRADED"
        transition.due_at = None
        transition.updated_at = now_utc()

    return True


def expire_timed_out_commands(
    db: Session,
    junction_id: int = None,
):
    """
    Find pending commands whose deadlines have expired.

    Can be called for one junction or for all junctions.
    The caller is responsible for committing the transaction.
    """

    current_time = now_utc()

    query = db.query(ControllerCommand).filter(
        ControllerCommand.status == "PENDING",
        ControllerCommand.timeout_at.isnot(None),
        ControllerCommand.timeout_at <= current_time,
    )

    if junction_id is not None:
        query = query.filter(
            ControllerCommand.junction_id == junction_id
        )

    expired_commands = query.all()

    expired_ids = []

    for command in expired_commands:
        if mark_command_timeout(db, command):
            expired_ids.append(command.command_id)

    if expired_ids:
        db.commit()

    return {
        "expired_count": len(expired_ids),
        "expired_command_ids": expired_ids,
    }


def start_transition(db: Session, junction_id: int, target: str):
    if target not in ("NS", "EW"):
        raise ValueError("Target must be NS or EW")

    junction = db.query(Junction).filter_by(
        id=junction_id
    ).first()

    if not junction:
        raise ValueError("Junction not found")

    state = db.query(JunctionState).filter_by(
        junction_id=junction_id
    ).first()

    if not state:
        raise ValueError("Junction state not found")

    transition = db.query(TransitionState).filter_by(
        junction_id=junction_id
    ).first()

    if not transition:
        transition = TransitionState(
            junction_id=junction_id,
            stage="IDLE",
        )
        db.add(transition)
        db.flush()

    if transition.stage != "IDLE":
        raise RuntimeError("A transition is already in progress")

    actual = json.loads(state.actual_signals)

    # A direction already physically confirmed as GREEN needs no change.
    if (
        actual["NORTH"] == "GREEN"
        and target == "NS"
    ) or (
        actual["EAST"] == "GREEN"
        and target == "EW"
    ):
        return {
            "message": "Requested direction is already GREEN",
            "stage": "IDLE",
        }

    transition.target_direction = target
    transition.due_at = None
    transition.updated_at = now_utc()

    active = state.active_direction

    # If a direction is currently GREEN, begin with YELLOW.
    if state.phase == "GREEN" and active in ("NS", "EW"):
        signals = signals_for(active, "YELLOW")

        command = issue_command(
            db,
            junction_id,
            "SET_YELLOW",
            signals,
        )

        transition.stage = "WAIT_YELLOW_ACK"

    else:
        # Startup or already ALL_RED: explicitly request ALL_RED.
        signals = signals_for(None, "RED")

        command = issue_command(
            db,
            junction_id,
            "SET_ALL_RED",
            signals,
        )

        transition.stage = "WAIT_ALL_RED_ACK"

    db.commit()

    return {
        "message": "Transition command created; awaiting controller ACK",
        "command_id": command.command_id,
        "command_type": command.command_type,
        "stage": transition.stage,
        "desired_signals": signals,
        "actual_signals": actual,
    }


def acknowledge_command(
    db: Session,
    command_id: str,
    result: str,
):
    command = db.query(ControllerCommand).filter_by(
        command_id=command_id
    ).first()

    if not command:
        raise ValueError("Command not found")

    if command.status != "PENDING":
        raise RuntimeError("Command has already been processed")

    # Check deadline before accepting an ACK.
    if (
        command.timeout_at is not None
        and now_utc() >= command.timeout_at
    ):
        mark_command_timeout(db, command)
        db.commit()

        raise RuntimeError(
            "Controller acknowledgement arrived after command timeout"
        )

    if result not in ("ACK", "NACK", "OFFLINE"):
        raise ValueError(
            "Result must be ACK, NACK, or OFFLINE"
        )

    expected_stages = {
        "SET_YELLOW": "WAIT_YELLOW_ACK",
        "SET_ALL_RED": "WAIT_ALL_RED_ACK",
        "SET_GREEN": "WAIT_GREEN_ACK",
    }

    transition = db.query(TransitionState).filter_by(
        junction_id=command.junction_id
    ).first()

    if not transition:
        raise RuntimeError("Transition state not found")

    expected_stage = expected_stages.get(command.command_type)

    if expected_stage is None or transition.stage != expected_stage:
        raise RuntimeError(
            "Stale or unexpected controller acknowledgement"
        )

    junction = db.query(Junction).filter_by(
        id=command.junction_id
    ).first()

    state = db.query(JunctionState).filter_by(
        junction_id=command.junction_id
    ).first()

    if not junction or not state:
        raise RuntimeError("Junction state not found")

    # Handle controller failure.
    if result != "ACK":
        command.status = result

        junction.controller_status = (
            "OFFLINE" if result == "OFFLINE" else "ERROR"
        )

        junction.mode = "DEGRADED"
        state.phase = "DEGRADED"
        transition.stage = "DEGRADED"
        transition.due_at = None
        transition.updated_at = now_utc()

        # Do not modify actual_signals without controller ACK.
        db.commit()

        return {
            "message": "Controller did not confirm the command",
            "status": result,
            "mode": "DEGRADED",
        }

    # Only ACK updates actual signals.
    acknowledged_signals = json.loads(
        command.requested_signals
    )

    state.actual_signals = json.dumps(
        acknowledged_signals
    )

    command.status = "ACK"
    command.acknowledged_at = now_utc()

    junction.controller_status = "ONLINE"

    if command.command_type == "SET_YELLOW":
        state.phase = "YELLOW"
        transition.stage = "WAIT_YELLOW_CLEARANCE"
        transition.due_at = now_utc() + timedelta(seconds=5)

    elif command.command_type == "SET_ALL_RED":
        state.phase = "ALL_RED"
        transition.stage = "WAIT_ALL_RED_CLEARANCE"
        transition.due_at = now_utc() + timedelta(seconds=2)

    elif command.command_type == "SET_GREEN":
        target = transition.target_direction

        state.phase = "GREEN"
        state.active_direction = target

        transition.stage = "IDLE"
        transition.target_direction = None
        transition.due_at = None

    transition.updated_at = now_utc()

    db.commit()

    return {
        "message": "Controller ACK processed",
        "command_id": command_id,
        "actual_signals": acknowledged_signals,
        "phase": state.phase,
        "transition_stage": transition.stage,
    }


def advance_transition(db: Session, junction_id: int):
    transition = db.query(TransitionState).filter_by(
        junction_id=junction_id
    ).first()

    state = db.query(JunctionState).filter_by(
        junction_id=junction_id
    ).first()

    if not transition or not state:
        raise ValueError("Transition state not found")

    if transition.stage not in (
        "WAIT_YELLOW_CLEARANCE",
        "WAIT_ALL_RED_CLEARANCE",
    ):
        raise RuntimeError("Transition is not ready to advance")

    if not transition.due_at or now_utc() < transition.due_at:
        raise RuntimeError("Clearance timer has not expired")

    # After the 5-second yellow interval, request ALL_RED.
    if transition.stage == "WAIT_YELLOW_CLEARANCE":
        signals = signals_for(None, "RED")

        command = issue_command(
            db,
            junction_id,
            "SET_ALL_RED",
            signals,
        )

        transition.stage = "WAIT_ALL_RED_ACK"

    # After the 2-second all-red interval, request target GREEN.
    else:
        target = transition.target_direction

        if target not in ("NS", "EW"):
            raise RuntimeError("Missing transition target")

        signals = signals_for(target, "GREEN")

        command = issue_command(
            db,
            junction_id,
            "SET_GREEN",
            signals,
        )

        transition.stage = "WAIT_GREEN_ACK"

    transition.due_at = None
    transition.updated_at = now_utc()

    db.commit()

    return {
        "message": "Next transition command created",
        "command_id": command.command_id,
        "command_type": command.command_type,
        "stage": transition.stage,
        "desired_signals": signals,
        "actual_signals": json.loads(state.actual_signals),
    }
