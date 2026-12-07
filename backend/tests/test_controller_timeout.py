
import json
from datetime import timedelta

from app.database import SessionLocal
from app.models import (
    Junction,
    JunctionState,
    TransitionState,
    ControllerCommand,
)
from app.services.transition_service import (
    now_utc,
    expire_timed_out_commands,
)


def create_expired_command():
    db = SessionLocal()

    try:
        junction = Junction(
            name=f"Timeout Test {now_utc().timestamp()}",
            mode="AUTOMATIC",
            controller_status="ONLINE",
        )

        db.add(junction)
        db.flush()

        junction_id = junction.id

        state = JunctionState(
            junction_id=junction_id,
            phase="GREEN",
            active_direction="NS",
            desired_signals=json.dumps({
                "NORTH": "YELLOW",
                "SOUTH": "YELLOW",
                "EAST": "RED",
                "WEST": "RED",
            }),
            actual_signals=json.dumps({
                "NORTH": "GREEN",
                "SOUTH": "GREEN",
                "EAST": "RED",
                "WEST": "RED",
            }),
        )

        transition = TransitionState(
            junction_id=junction_id,
            target_direction="EW",
            stage="WAIT_YELLOW_ACK",
            due_at=None,
        )

        command = ControllerCommand(
            command_id=f"timeout-{junction_id}",
            junction_id=junction_id,
            command_type="SET_YELLOW",
            requested_signals=state.desired_signals,
            status="PENDING",
            created_at=now_utc() - timedelta(seconds=20),
            timeout_at=now_utc() - timedelta(seconds=10),
        )

        db.add_all([state, transition, command])
        db.commit()

        return junction_id, command.command_id

    finally:
        db.close()


def test_expired_command_is_marked_timeout():
    junction_id, command_id = create_expired_command()

    db = SessionLocal()

    try:
        result = expire_timed_out_commands(db, junction_id)

        command = db.query(ControllerCommand).filter_by(
            command_id=command_id
        ).first()

        assert result["expired_count"] == 1
        assert command.status == "TIMEOUT"

    finally:
        db.close()


def test_expired_command_degrades_junction():
    junction_id, _ = create_expired_command()

    db = SessionLocal()

    try:
        expire_timed_out_commands(db, junction_id)

        junction = db.query(Junction).filter_by(
            id=junction_id
        ).first()

        state = db.query(JunctionState).filter_by(
            junction_id=junction_id
        ).first()

        transition = db.query(TransitionState).filter_by(
            junction_id=junction_id
        ).first()

        assert junction.mode == "DEGRADED"
        assert junction.controller_status == "ERROR"
        assert state.phase == "DEGRADED"
        assert transition.stage == "DEGRADED"

    finally:
        db.close()


def test_timeout_does_not_change_actual_signals():
    junction_id, _ = create_expired_command()

    db = SessionLocal()

    try:
        state = db.query(JunctionState).filter_by(
            junction_id=junction_id
        ).first()

        original_actual = json.loads(state.actual_signals)

        expire_timed_out_commands(db, junction_id)

        db.refresh(state)

        assert json.loads(state.actual_signals) == original_actual

    finally:
        db.close()
