
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    Junction,
    JunctionState,
    TransitionState,
    VehicleQueue,
    AuditLog,
)
from ..services.transition_service import start_transition
from .transitions import get_junction_lock


router = APIRouter(
    prefix="/api/junctions",
    tags=["Operator Commands"],
)


class JunctionCommand(BaseModel):
    command: str
    direction: str | None = None


def write_audit(db, junction_id, event_type, description):
    db.add(
        AuditLog(
            junction_id=junction_id,
            event_type=event_type,
            description=description,
        )
    )


@router.post("/{junction_id}/commands")
def execute_operator_command(
    junction_id: int,
    data: JunctionCommand,
    db: Session = Depends(get_db),
):
    allowed_commands = (
        "MANUAL_GREEN_REQUEST",
        "RETURN_TO_AUTOMATIC",
        "EMERGENCY_PREEMPT",
    )

    if data.command not in allowed_commands:
        raise HTTPException(
            422,
            "Unsupported command. Use MANUAL_GREEN_REQUEST, "
            "RETURN_TO_AUTOMATIC, or EMERGENCY_PREEMPT.",
        )

    if data.command == "MANUAL_GREEN_REQUEST":
        if data.direction not in ("NS", "EW"):
            raise HTTPException(
                422,
                "Manual requests require direction NS or EW.",
            )

    elif data.direction is not None:
        raise HTTPException(
            422,
            "Do not provide direction for this command.",
        )

    with get_junction_lock(junction_id):

        junction = db.query(Junction).filter_by(
            id=junction_id
        ).first()

        if not junction:
            raise HTTPException(404, "Junction not found")

        transition = db.query(TransitionState).filter_by(
            junction_id=junction_id
        ).first()

        active_transition = (
            transition is not None
            and transition.stage != "IDLE"
        )

        if junction.mode == "DEGRADED":
            raise HTTPException(
                409,
                "Junction is DEGRADED. Operator commands are disabled.",
            )

        # -------------------------------------------------
        # RETURN TO AUTOMATIC
        # -------------------------------------------------

        if data.command == "RETURN_TO_AUTOMATIC":

            if active_transition:
                raise HTTPException(
                    409,
                    "Cannot change operating mode while a transition "
                    "is in progress.",
                )

            if junction.mode == "EMERGENCY":
                active_emergency = db.query(VehicleQueue).filter_by(
                    junction_id=junction_id,
                    vehicle_type="EMERGENCY",
                ).first()

                if active_emergency:
                    raise HTTPException(
                        409,
                        "Clear the emergency vehicle before returning "
                        "to automatic mode.",
                    )

            junction.mode = "AUTOMATIC"

            write_audit(
                db,
                junction_id,
                "RETURN_TO_AUTOMATIC",
                "Operator returned junction to automatic mode.",
            )

            db.commit()

            return {
                "message": "Junction returned to automatic mode",
                "junction_id": junction_id,
                "mode": junction.mode,
            }

        # -------------------------------------------------
        # MANUAL GREEN REQUEST
        # -------------------------------------------------

        if data.command == "MANUAL_GREEN_REQUEST":

            if active_transition:
                raise HTTPException(
                    409,
                    "A transition is already in progress. "
                    "Wait for it to finish before requesting manual control.",
                )

            if junction.mode == "EMERGENCY":
                raise HTTPException(
                    409,
                    "Manual control is unavailable during emergency mode.",
                )

            junction.mode = "MANUAL"

            write_audit(
                db,
                junction_id,
                "MANUAL_GREEN_REQUEST",
                f"Operator requested {data.direction} movement.",
            )

            try:
                result = start_transition(
                    db,
                    junction_id,
                    data.direction,
                )

                db.commit()

                return {
                    **result,
                    "mode": "MANUAL",
                }

            except (ValueError, RuntimeError) as exc:
                db.rollback()
                raise HTTPException(409, str(exc))

        # -------------------------------------------------
        # EMERGENCY PREEMPTION
        # -------------------------------------------------

        emergency_vehicle = db.query(VehicleQueue).filter_by(
            junction_id=junction_id,
            vehicle_type="EMERGENCY",
        ).order_by(
            VehicleQueue.arrived_at.asc()
        ).first()

        if not emergency_vehicle:
            raise HTTPException(
                409,
                "No emergency vehicle is currently queued.",
            )

        emergency_direction = emergency_vehicle.direction

        # A GREEN command has already been issued.
        # Its execution cannot safely be assumed cancelled.
        if (
            active_transition
            and transition.stage == "WAIT_GREEN_ACK"
        ):
            raise HTTPException(
                409,
                "A GREEN controller command is already awaiting ACK. "
                "Wait for its ACK or timeout, then retry emergency preemption.",
            )

        supported_active_stages = (
            "WAIT_YELLOW_ACK",
            "WAIT_YELLOW_CLEARANCE",
            "WAIT_ALL_RED_ACK",
            "WAIT_ALL_RED_CLEARANCE",
        )

        if (
            active_transition
            and transition.stage not in supported_active_stages
        ):
            raise HTTPException(
                409,
                f"Emergency preemption cannot proceed from stage "
                f"{transition.stage}.",
            )

        junction.mode = "EMERGENCY"

        write_audit(
            db,
            junction_id,
            "EMERGENCY_PREEMPT",
            (
                f"Emergency preemption requested for "
                f"{emergency_direction}; vehicle "
                f"{emergency_vehicle.vehicle_id}."
            ),
        )

        try:

            # If a safe transition is already underway, redirect
            # its target while preserving the existing clearance.
            if active_transition:

                transition.target_direction = emergency_direction
                transition.updated_at = datetime.utcnow()

                db.commit()

                return {
                    "message": (
                        "Emergency preemption accepted. "
                        "The current safety clearance will finish "
                        "before GREEN is requested for the emergency direction."
                    ),
                    "junction_id": junction_id,
                    "mode": "EMERGENCY",
                    "emergency_vehicle_id": emergency_vehicle.vehicle_id,
                    "emergency_direction": emergency_direction,
                    "stage": transition.stage,
                    "target_direction": transition.target_direction,
                }

            # No transition is active; start a new safe sequence.
            result = start_transition(
                db,
                junction_id,
                emergency_direction,
            )

            db.commit()

            return {
                **result,
                "mode": "EMERGENCY",
                "emergency_vehicle_id": emergency_vehicle.vehicle_id,
                "emergency_direction": emergency_direction,
            }

        except (ValueError, RuntimeError) as exc:
            db.rollback()
            raise HTTPException(409, str(exc))