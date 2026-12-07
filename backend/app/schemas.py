
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class JunctionCreate(BaseModel):
    name: str = Field(min_length=2, max_length=50)


class JunctionResponse(BaseModel):
    id: int
    name: str
    mode: str
    controller_status: str
class TelemetryEvent(BaseModel):
    event_id: str = Field(min_length=1)
    junction_id: int = Field(gt=0)
    vehicle_id: str = Field(min_length=1)
    vehicle_type: Literal[
        "EMERGENCY",
        "TRUCK",
        "FORKLIFT",
        "EMPLOYEE_VEHICLE"
    ]
    direction: Literal["NS", "EW"]
    event_type: Literal[
        "VEHICLE_ARRIVED",
        "VEHICLE_CLEARED"
    ]
    sequence_no: int = Field(gt=0)
    timestamp: datetime