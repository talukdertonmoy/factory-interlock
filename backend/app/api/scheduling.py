
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Junction, VehicleQueue
from ..domain.scheduler import (
    calculate_direction_score,
    choose_direction
)

router = APIRouter(
    prefix="/api/junctions",
    tags=["Scheduling"]
)


@router.get("/{junction_id}/schedule")
def get_schedule(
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

    ns_vehicles = [
        v for v in vehicles if v.direction == "NS"
    ]

    ew_vehicles = [
        v for v in vehicles if v.direction == "EW"
    ]

    ns_score = calculate_direction_score(ns_vehicles)
    ew_score = calculate_direction_score(ew_vehicles)

    selected = choose_direction(ns_score, ew_score)

    return {
        "junction_id": junction_id,
        "scores": {
            "NS": ns_score,
            "EW": ew_score
        },
        "selected_direction": selected,
        "formula": "3Q + 5P + 0.1W + 2S",
        "message": (
            "No waiting vehicles"
            if selected is None
            else f"{selected} has scheduling priority"
        )
    }
