"""Plain data that the repositories return to the services, so the services do not depend on SQLAlchemy."""
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.domain.enums import CompartmentStatus, LockerStatus, ParcelStatus, SizeCategory


@dataclass(frozen=True, kw_only=True)
class Locker:
    locker_id: UUID
    name: str
    address: str
    opening_hours: str
    operational_status: LockerStatus


@dataclass(frozen=True, kw_only=True)
class Compartment:
    compartment_id: UUID
    locker_id: UUID
    compartment_number: int
    size_category: SizeCategory
    status: CompartmentStatus


@dataclass(frozen=True, kw_only=True)
class Parcel:
    parcel_id: UUID
    tracking_number: str
    size_category: SizeCategory
    status: ParcelStatus
    registered_by_courier_id: UUID
    recipient_contact: str
    registered_at: datetime
    expected_delivery: datetime | None = None
    preferred_locker_id: UUID | None = None
    compartment_id: UUID | None = None
    notes: str | None = None


@dataclass(frozen=True, kw_only=True)
class ParcelSummary(Parcel):
    """A parcel in the courier's list, with its locker: the assigned one, or the preferred one before
    assignment."""

    locker_id: UUID | None = None
    locker_name: str | None = None
    compartment_number: int | None = None
