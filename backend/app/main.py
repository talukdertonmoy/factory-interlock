
import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.scheduling import router as scheduling_router
from .api.junctions import router as junction_router
from .api.telemetry import router as telemetry_router
from .api.transitions import (
    router as transition_router,
    get_junction_lock,
)
from .api.commands import router as commands_router

from .database import engine, Base, SessionLocal
from . import models

from .models import (
    Junction,
    JunctionState,
    TransitionState,
    ControllerCommand,
    AuditLog,
)

from .services.transition_service import (
    advance_transition,
    expire_timed_out_commands,
)


Base.metadata.create_all(bind=engine)


def recover_interrupted_transitions():
    """
    Recover unfinished transitions after a server restart.

    Never assume a pending controller command was executed.
    Unfinished junctions are placed in DEGRADED mode.
    """

    db = SessionLocal()

    try:
        transitions = db.query(TransitionState).all()

        for transition in transitions:
            junction_id = transition.junction_id

            pending_commands = db.query(ControllerCommand).filter_by(
                junction_id=junction_id,
                status="PENDING",
            ).all()

            if transition.stage == "IDLE" and not pending_commands:
                continue

            junction = db.query(Junction).filter_by(
                id=junction_id
            ).first()

            state = db.query(JunctionState).filter_by(
                junction_id=junction_id
            ).first()

            if not junction or not state:
                continue

            junction.mode = "DEGRADED"
            junction.controller_status = "OFFLINE"

            state.phase = "DEGRADED"

            transition.stage = "DEGRADED"
            transition.due_at = None
            transition.updated_at = datetime.utcnow()

            for command in pending_commands:
                command.status = "INTERRUPTED_BY_RESTART"

            db.add(
                AuditLog(
                    junction_id=junction_id,
                    event_type="CRASH_RECOVERY",
                    description=(
                        "Server restarted during an unfinished "
                        "transition. Junction placed in DEGRADED "
                        "mode. Controller verification required."
                    ),
                )
            )

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


async def background_transition_monitor():
    """
    Background worker responsible for:

    1. Detecting expired controller commands.
    2. Advancing expired YELLOW clearance periods.
    3. Advancing expired ALL_RED clearance periods.

    It never blocks HTTP request handlers.
    """

    while True:
        db = SessionLocal()

        try:
            # -------------------------------------------------
            # 1. Process controller timeouts first.
            # -------------------------------------------------

            expired_rows = db.query(
                ControllerCommand.junction_id
            ).filter(
                ControllerCommand.status == "PENDING",
                ControllerCommand.timeout_at.isnot(None),
                ControllerCommand.timeout_at <= datetime.utcnow(),
            ).distinct().all()

            expired_junction_ids = [
                row[0] for row in expired_rows
            ]

            for junction_id in expired_junction_ids:
                with get_junction_lock(junction_id):
                    try:
                        expire_timed_out_commands(
                            db,
                            junction_id=junction_id,
                        )
                    except Exception as error:
                        db.rollback()
                        print(
                            "Controller timeout processing error "
                            f"for junction {junction_id}: {error}"
                        )

            # -------------------------------------------------
            # 2. Find transitions whose clearance has expired.
            # -------------------------------------------------

            due_rows = db.query(
                TransitionState.junction_id
            ).filter(
                TransitionState.stage.in_([
                    "WAIT_YELLOW_CLEARANCE",
                    "WAIT_ALL_RED_CLEARANCE",
                ]),
                TransitionState.due_at.isnot(None),
                TransitionState.due_at <= datetime.utcnow(),
            ).all()

            due_junction_ids = [
                row[0] for row in due_rows
            ]

            # -------------------------------------------------
            # 3. Advance each junction under its own lock.
            # -------------------------------------------------

            for junction_id in due_junction_ids:
                with get_junction_lock(junction_id):
                    try:
                        advance_transition(db, junction_id)

                    except (ValueError, RuntimeError):
                        # The transition may have changed between
                        # the initial query and acquiring the lock.
                        db.rollback()

                    except Exception as error:
                        db.rollback()
                        print(
                            "Transition progression error "
                            f"for junction {junction_id}: {error}"
                        )

        except Exception as error:
            db.rollback()
            print(f"Background transition monitor error: {error}")

        finally:
            db.close()

        # Check deadlines approximately every 200 milliseconds.
        await asyncio.sleep(0.2)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Recover interrupted transitions before accepting requests.
    recover_interrupted_transitions()

    # Start background monitoring.
    monitor_task = asyncio.create_task(
        background_transition_monitor()
    )

    yield

    # Stop background monitoring during application shutdown.
    monitor_task.cancel()

    try:
        await monitor_task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="Factory Floor Traffic & Bay Interlock System",
    description="Factory traffic management and safety API",
    version="1.0.0",
    lifespan=lifespan,
)



# Allow the deployed operator console to call this API.
_default_cors = "http://127.0.0.1:5173,http://localhost:5173"
allowed_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_ORIGINS", _default_cors).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(junction_router)
app.include_router(telemetry_router)
app.include_router(scheduling_router)
app.include_router(transition_router)
app.include_router(commands_router)


@app.get("/")
def home():
    return {
        "message": "Factory Interlock System API is running",
        "status": "online",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "database": "connected",
    }
