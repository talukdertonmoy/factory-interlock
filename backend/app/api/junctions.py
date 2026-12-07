
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from ..database import get_db
from ..models import Junction, JunctionState, AuditLog
from ..schemas import JunctionCreate
from fastapi import APIRouter, Depends, HTTPException, Query

router = APIRouter(prefix="/api/junctions", tags=["Junctions"])


@router.post("/")
def create_junction(
    data: JunctionCreate,
    db: Session = Depends(get_db)
):
    junction = Junction(
        name=data.name,
        mode="AUTOMATIC",
        controller_status="ONLINE"
    )

    db.add(junction)

    try:
        db.flush()

        state = JunctionState(
            junction_id=junction.id,
            phase="ALL_RED",
            active_direction="NONE",
            desired_signals='{"NORTH":"RED","SOUTH":"RED","EAST":"RED","WEST":"RED"}',
            actual_signals='{"NORTH":"RED","SOUTH":"RED","EAST":"RED","WEST":"RED"}'
        )

        audit = AuditLog(
            junction_id=junction.id,
            event_type="JUNCTION_CREATED",
            description=f"Junction {junction.name} created"
        )

        db.add(state)
        db.add(audit)
        db.commit()
        db.refresh(junction)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A junction with this name already exists"
        )

    return {
        "message": "Junction created successfully",
        "junction": {
            "id": junction.id,
            "name": junction.name,
            "mode": junction.mode,
            "controller_status": junction.controller_status
        }
    }


@router.get("/")
def list_junctions(db: Session = Depends(get_db)):
    junctions = db.query(Junction).order_by(Junction.id).all()

    return [
        {
            "id": j.id,
            "name": j.name,
            "mode": j.mode,
            "controller_status": j.controller_status
        }
        for j in junctions
    ]


@router.get("/{junction_id}")
def get_junction(
    junction_id: int,
    db: Session = Depends(get_db)
):
    junction = db.query(Junction).filter(
        Junction.id == junction_id
    ).first()

    if not junction:
        raise HTTPException(status_code=404, detail="Junction not found")

    state = db.query(JunctionState).filter(
        JunctionState.junction_id == junction_id
    ).first()

    return {
        "id": junction.id,
        "name": junction.name,
        "mode": junction.mode,
        "controller_status": junction.controller_status,
        "state": {
            "phase": state.phase,
            "active_direction": state.active_direction,
            "desired_signals": state.desired_signals,
            "actual_signals": state.actual_signals
        } if state else None
    }
@router.get("/{junction_id}/history")
def get_junction_history(
    junction_id: int,
    event_type: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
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

    query = db.query(AuditLog).filter(
        AuditLog.junction_id == junction_id
    )

    if event_type:
        query = query.filter(
            AuditLog.event_type == event_type
        )

    total = query.count()

    records = query.order_by(
        AuditLog.created_at.desc(),
        AuditLog.id.desc()
    ).offset(offset).limit(limit).all()

    return {
        "junction_id": junction_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "history": [
            {
                "id": record.id,
                "event_type": record.event_type,
                "description": record.description,
                "created_at": (
                    record.created_at.isoformat()
                    if record.created_at else None
                )
            }
            for record in records
        ]
    }