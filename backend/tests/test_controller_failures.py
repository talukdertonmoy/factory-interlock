
import json
import uuid

from fastapi.testclient import TestClient

from app.main import app
from app.database import SessionLocal
from app.models import Junction, JunctionState, TransitionState
from app.services.transition_service import start_transition


def create_test_transition():
    """Create a junction with NS GREEN and request EW."""
    db = SessionLocal()

    try:
        junction = Junction(
            name=f"Controller Failure Test {uuid.uuid4().hex[:8]}",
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
                "NORTH": "GREEN",
                "SOUTH": "GREEN",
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
            target_direction=None,
            stage="IDLE",
            due_at=None,
        )

        db.add(state)
        db.add(transition)
        db.commit()

        result = start_transition(db, junction_id, "EW")

        return junction_id, result["command_id"]

    finally:
        db.close()


def get_junction_state(junction_id):
    db = SessionLocal()

    try:
        junction = db.query(Junction).filter_by(id=junction_id).first()
        state = db.query(JunctionState).filter_by(
            junction_id=junction_id
        ).first()
        transition = db.query(TransitionState).filter_by(
            junction_id=junction_id
        ).first()

        return {
            "mode": junction.mode,
            "controller_status": junction.controller_status,
            "phase": state.phase,
            "desired_signals": json.loads(state.desired_signals),
            "actual_signals": json.loads(state.actual_signals),
            "stage": transition.stage,
        }

    finally:
        db.close()


def test_controller_nack_degrades_junction():
    with TestClient(app) as client:
        junction_id, command_id = create_test_transition()

        response = client.post(
            "/api/controller/ack",
            json={
                "command_id": command_id,
                "result": "NACK",
            },
        )

    assert response.status_code == 200

    state = get_junction_state(junction_id)

    assert state["mode"] == "DEGRADED"
    assert state["controller_status"] == "ERROR"
    assert state["phase"] == "DEGRADED"
    assert state["stage"] == "DEGRADED"

    # Actual state must not change when the controller rejects a command.
    assert state["actual_signals"]["NORTH"] == "GREEN"

    # Desired state records the requested transition.
    assert state["desired_signals"]["NORTH"] == "YELLOW"


def test_controller_offline_degrades_junction():
    with TestClient(app) as client:
        junction_id, command_id = create_test_transition()

        response = client.post(
            "/api/controller/ack",
            json={
                "command_id": command_id,
                "result": "OFFLINE",
            },
        )

    assert response.status_code == 200

    state = get_junction_state(junction_id)

    assert state["mode"] == "DEGRADED"
    assert state["controller_status"] == "OFFLINE"
    assert state["phase"] == "DEGRADED"
    assert state["stage"] == "DEGRADED"

    # Actual state remains unchanged because no ACK was received.
    assert state["actual_signals"]["NORTH"] == "GREEN"


def test_repeated_acknowledgement_is_rejected():
    with TestClient(app) as client:
        junction_id, command_id = create_test_transition()

        payload = {
            "command_id": command_id,
            "result": "ACK",
        }

        first_response = client.post(
            "/api/controller/ack",
            json=payload,
        )

        second_response = client.post(
            "/api/controller/ack",
            json=payload,
        )

    assert first_response.status_code == 200
    assert second_response.status_code == 409

    state = get_junction_state(junction_id)

    assert state["phase"] == "YELLOW"
    assert state["actual_signals"]["NORTH"] == "YELLOW"
    assert state["stage"] == "WAIT_YELLOW_CLEARANCE"


def test_stale_acknowledgement_is_rejected():
    with TestClient(app) as client:
        junction_id, command_id = create_test_transition()

        # Simulate a command whose transition is no longer active.
        db = SessionLocal()

        try:
            transition = db.query(TransitionState).filter_by(
                junction_id=junction_id
            ).first()

            transition.stage = "IDLE"
            db.commit()

        finally:
            db.close()

        response = client.post(
            "/api/controller/ack",
            json={
                "command_id": command_id,
                "result": "ACK",
            },
        )

    assert response.status_code == 409

    state = get_junction_state(junction_id)

    # A stale ACK must not change the actual controller state.
    assert state["actual_signals"]["NORTH"] == "GREEN"
    assert state["phase"] == "GREEN"
    assert state["stage"] == "IDLE"
