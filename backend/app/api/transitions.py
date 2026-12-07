
import asyncio
import threading

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    Junction,
    JunctionState,
    VehicleQueue,
    ControllerCommand,
)
from ..domain.scheduler import (
    calculate_direction_score,
    choose_direction,
)
from ..services.transition_service import (
    start_transition,
    advance_transition,
    acknowledge_command,
)


router = APIRouter(tags=["Transitions and Controller"])


# Single-process per-junction serialization.
_locks = {}
_locks_guard = threading.Lock()


def get_junction_lock(junction_id):
    with _locks_guard:
        if junction_id not in _locks:
            _locks[junction_id] = threading.Lock()

        return _locks[junction_id]


class ControllerAck(BaseModel):
    command_id: str
    result: str

    # Simulates communication delay before the controller responds.
    delay_seconds: float = Field(
        default=0,
        ge=0,
        le=120,
        description="Simulated controller response delay in seconds",
    )


@router.post("/api/junctions/{junction_id}/transition")
def request_automatic_transition(
    junction_id: int,
    db: Session = Depends(get_db),
):
    with get_junction_lock(junction_id):

        junction = db.query(Junction).filter_by(
            id=junction_id
        ).first()

        if not junction:
            raise HTTPException(404, "Junction not found")

        if junction.mode != "AUTOMATIC":
            raise HTTPException(
                409,
                f"Automatic scheduling is disabled in {junction.mode} mode.",
            )

        vehicles = db.query(VehicleQueue).filter_by(
            junction_id=junction_id
        ).all()

        ns = [v for v in vehicles if v.direction == "NS"]
        ew = [v for v in vehicles if v.direction == "EW"]

        selected = choose_direction(
            calculate_direction_score(ns),
            calculate_direction_score(ew),
        )

        if selected is None:
            raise HTTPException(
                409,
                "No waiting vehicles; no transition requested",
            )

        try:
            return start_transition(
                db,
                junction_id,
                selected,
            )

        except ValueError as exc:
            db.rollback()
            raise HTTPException(400, str(exc))

        except RuntimeError as exc:
            db.rollback()
            raise HTTPException(409, str(exc))


@router.post("/api/junctions/{junction_id}/advance")
def advance_junction_transition(
    junction_id: int,
    db: Session = Depends(get_db),
):
    with get_junction_lock(junction_id):

        try:
            return advance_transition(
                db,
                junction_id,
            )

        except ValueError as exc:
            db.rollback()
            raise HTTPException(404, str(exc))

        except RuntimeError as exc:
            db.rollback()
            raise HTTPException(409, str(exc))


@router.post("/api/controller/ack")
async def controller_ack(
    data: ControllerAck,
    db: Session = Depends(get_db),
):
    # Validate the requested controller response.
    if data.result not in ("ACK", "NACK", "OFFLINE"):
        raise HTTPException(
            422,
            "Result must be ACK, NACK, or OFFLINE",
        )

    # Simulate communication delay without blocking the event loop.
    if data.delay_seconds > 0:
        await asyncio.sleep(data.delay_seconds)

    # Look up the command after the delay.
    # It may have timed out while the simulated controller was waiting.
    command = db.query(ControllerCommand).filter_by(
        command_id=data.command_id
    ).first()

    if not command:
        raise HTTPException(404, "Command not found")

    with get_junction_lock(command.junction_id):

        try:
            result = acknowledge_command(
                db,
                data.command_id,
                data.result,
            )

            result["simulated_delay_seconds"] = data.delay_seconds

            return result

        except ValueError as exc:
            db.rollback()
            raise HTTPException(404, str(exc))

        except RuntimeError as exc:
            db.rollback()
            raise HTTPException(409, str(exc))
