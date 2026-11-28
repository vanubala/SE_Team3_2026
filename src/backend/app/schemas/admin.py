"""Request and response bodies of the administrator locker routes (Schemas-Endpoints.md section 2.6)."""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.db.models import CompartmentStatus, LockerStatus, SizeCategory


class RequestBody(BaseModel):
    # camelCase names only; unknown fields are rejected.
    model_config = ConfigDict(alias_generator=to_camel, extra="forbid")


class ResponseBody(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class CompartmentStatusIn(RequestBody):
    status: Literal["AVAILABLE", "MAINTENANCE"]


class LockerStatusIn(RequestBody):
    operational_status: LockerStatus


class CompartmentStatusOut(ResponseBody):
    compartment_id: UUID
    status: CompartmentStatus
    warning: str | None = None


class LockerStatusOut(ResponseBody):
    locker_id: UUID
    operational_status: LockerStatus
    warning: str | None = None


class OccupancyOut(ResponseBody):
    total: int
    available: int
    reserved: int
    occupied: int
    maintenance: int
    occupancy_rate: float
    available_by_size: dict[SizeCategory, int]


class AdminCompartmentOut(ResponseBody):
    compartment_id: UUID
    number: int
    size: SizeCategory
    status: CompartmentStatus


class AdminLockerOut(ResponseBody):
    locker_id: UUID
    name: str
    address: str
    opening_hours: str
    operational_status: LockerStatus
    occupancy: OccupancyOut
    compartments: list[AdminCompartmentOut]
