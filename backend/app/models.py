
from sqlalchemy import UniqueConstraint
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.sql import func
from .database import Base
from sqlalchemy import Boolean

class Junction(Base):
    __tablename__ = "junctions"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True)
    mode = Column(String, default="AUTOMATIC")
    controller_status = Column(String, default="ONLINE")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class JunctionState(Base):
    __tablename__ = "junction_states"

    id = Column(Integer, primary_key=True, index=True)

    junction_id = Column(
        Integer,
        ForeignKey("junctions.id"),
        unique=True,
        nullable=False
    )

    phase = Column(String, default="ALL_RED")
    active_direction = Column(String, default="NONE")

    desired_signals = Column(Text, default='{"NORTH":"RED","SOUTH":"RED","EAST":"RED","WEST":"RED"}')
    actual_signals = Column(Text, default='{"NORTH":"RED","SOUTH":"RED","EAST":"RED","WEST":"RED"}')


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    junction_id = Column(Integer, ForeignKey("junctions.id"))
    event_type = Column(String, nullable=False)
    description = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class VehicleEvent(Base):
    __tablename__ = "vehicle_events"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String, unique=True, nullable=False, index=True)
    junction_id = Column(Integer, ForeignKey("junctions.id"), nullable=False)
    vehicle_id = Column(String, nullable=False)
    vehicle_type = Column(String, nullable=False)
    direction = Column(String, nullable=False)
    event_type = Column(String, nullable=False)
    sequence_no = Column(Integer, nullable=False)
    timestamp = Column(DateTime(timezone=True), nullable=False)


class VehicleSequence(Base):
    __tablename__ = "vehicle_sequences"

    id = Column(Integer, primary_key=True, index=True)
    junction_id = Column(Integer, ForeignKey("junctions.id"), nullable=False)
    vehicle_id = Column(String, nullable=False)
    last_sequence_no = Column(Integer, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "junction_id",
            "vehicle_id",
            name="uq_vehicle_sequence"
        ),
    )


class VehicleQueue(Base):
    __tablename__ = "vehicle_queues"

    id = Column(Integer, primary_key=True, index=True)
    junction_id = Column(Integer, ForeignKey("junctions.id"), nullable=False)
    vehicle_id = Column(String, nullable=False)
    vehicle_type = Column(String, nullable=False)
    direction = Column(String, nullable=False)
    arrived_at = Column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "junction_id",
            "vehicle_id",
            name="uq_vehicle_queue"
        ),
    )


class TransitionState(Base):
    __tablename__ = "transition_states"

    id = Column(Integer, primary_key=True, index=True)
    junction_id = Column(
        Integer,
        ForeignKey("junctions.id"),
        unique=True,
        nullable=False
    )

    target_direction = Column(String, nullable=True)
    stage = Column(String, default="IDLE")
    due_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, nullable=True)



class ControllerCommand(Base):
    __tablename__ = "controller_commands"

    id = Column(Integer, primary_key=True, index=True)
    command_id = Column(String, unique=True, nullable=False)
    junction_id = Column(Integer, ForeignKey("junctions.id"), nullable=False)

    command_type = Column(String, nullable=False)
    requested_signals = Column(Text, nullable=False)
    status = Column(String, default="PENDING")
    created_at = Column(DateTime, nullable=False)
    acknowledged_at = Column(DateTime, nullable=True)
    timeout_at = Column(DateTime, nullable=True)

