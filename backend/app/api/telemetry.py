
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from .transitions import get_junction_lock

from ..database import get_db
from ..models import (
    Junction,
    VehicleEvent,
    VehicleSequence,
    VehicleQueue,
    AuditLog
)
from ..schemas import TelemetryEvent

router = APIRouter(
    prefix="/api/telemetry",
    tags=["Telemetry"]
)


@router.post("/events")
def receive_event(
    data: TelemetryEvent,
    db: Session = Depends(get_db)
):
    with get_junction_lock(data.junction_id):
        return process_telemetry_event(data, db)


def process_telemetry_event(
    data: TelemetryEvent,
    db: Session
):
    try:
        # Check junction.
        junction = db.query(Junction).filter(
            Junction.id == data.junction_id
        ).first()

        if not junction:
            raise HTTPException(
                status_code=404,
                detail="Junction not found"
            )

        # Prevent duplicate event processing.
        duplicate = db.query(VehicleEvent).filter(
            VehicleEvent.event_id == data.event_id
        ).first()

        if duplicate:
            raise HTTPException(
                status_code=409,
                detail="Duplicate event ID"
            )

        # Check sequence number for this vehicle.
        sequence = db.query(VehicleSequence).filter(
            VehicleSequence.junction_id == data.junction_id,
            VehicleSequence.vehicle_id == data.vehicle_id
        ).with_for_update().first()

        if sequence and data.sequence_no <= sequence.last_sequence_no:
            raise HTTPException(
                status_code=409,
                detail="Out-of-order or repeated sequence number"
            )

        # Find the vehicle in the queue.
        queued_vehicle = db.query(VehicleQueue).filter(
            VehicleQueue.junction_id == data.junction_id,
            VehicleQueue.vehicle_id == data.vehicle_id
        ).first()

        if data.event_type == "VEHICLE_ARRIVED":

            if queued_vehicle:
                raise HTTPException(
                    status_code=409,
                    detail="Vehicle is already in the queue"
                )

            db.add(VehicleQueue(
                junction_id=data.junction_id,
                vehicle_id=data.vehicle_id,
                vehicle_type=data.vehicle_type,
                direction=data.direction,
                arrived_at=data.timestamp
            ))

        elif data.event_type == "VEHICLE_CLEARED":

            if not queued_vehicle:
                raise HTTPException(
                    status_code=409,
                    detail="Cannot clear a vehicle that is not queued"
                )

            if queued_vehicle.direction != data.direction:
                raise HTTPException(
                    status_code=409,
                    detail="Vehicle direction does not match its queue"
                )

            db.delete(queued_vehicle)

        # Save the event.
        db.add(VehicleEvent(
            event_id=data.event_id,
            junction_id=data.junction_id,
            vehicle_id=data.vehicle_id,
            vehicle_type=data.vehicle_type,
            direction=data.direction,
            event_type=data.event_type,
            sequence_no=data.sequence_no,
            timestamp=data.timestamp
        ))

        # Update the last accepted sequence number.
        if sequence:
            sequence.last_sequence_no = data.sequence_no
        else:
            db.add(VehicleSequence(
                junction_id=data.junction_id,
                vehicle_id=data.vehicle_id,
                last_sequence_no=data.sequence_no
            ))

        db.add(AuditLog(
            junction_id=data.junction_id,
            event_type=data.event_type,
            description=(
                f"{data.vehicle_type} {data.vehicle_id} "
                f"{data.event_type} in {data.direction}"
            )
        ))

        db.commit()

        return {
            "message": "Telemetry event processed",
            "event_id": data.event_id,
            "event_type": data.event_type,
            "vehicle_id": data.vehicle_id,
            "status": "SUCCESS"
        }

    except HTTPException:
        db.rollback()
        raise

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Duplicate or conflicting event"
        )

    except Exception:
        db.rollback()
        raise


@router.get("/queues/{junction_id}")
def get_queues(
    junction_id: int,
    db: Session = Depends(get_db)
):
    junction = db.query(Junction).filter(
        Junction.id == junction_id
    ).first()

    if not junction:
        raise HTTPException(
            status_code=404,
            detail="Junction not found"
        )

    vehicles = db.query(VehicleQueue).filter(
        VehicleQueue.junction_id == junction_id
    ).all()

    result = {
        "NS": [],
        "EW": []
    }

    for vehicle in vehicles:
        result[vehicle.direction].append({
            "vehicle_id": vehicle.vehicle_id,
            "vehicle_type": vehicle.vehicle_type,
            "arrived_at": vehicle.arrived_at.isoformat()
        })

    return {
        "junction_id": junction_id,
        "queue_counts": {
            "NS": len(result["NS"]),
            "EW": len(result["EW"])
        },
        "queues": result
    }
