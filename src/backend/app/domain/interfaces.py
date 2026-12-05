"""What the registration and assignment services need from storage. app/repositories implements it with
SQLAlchemy; service tests can pass a test double instead."""
from typing import Protocol, Self
from uuid import UUID

from app.domain.records import Compartment, Locker, Parcel, ParcelSummary


class ParcelStore(Protocol):
    def exists_by_tracking_number(self, tracking_number: str) -> bool: ...

    def save(self, parcel: Parcel) -> bool:
        """False if a parcel with the same tracking number already exists."""
        ...

    def find_by_id(self, parcel_id: UUID) -> Parcel | None: ...

    def find_by_courier(self, courier_id: UUID, status: str | None = None) -> list[ParcelSummary]: ...

    def update_assignment(self, parcel_id: UUID, compartment_id: UUID) -> bool:
        """REGISTERED -> ASSIGNED. False if the parcel is no longer REGISTERED."""
        ...


class LockerStore(Protocol):
    def find_locker(self, locker_id: UUID) -> Locker | None: ...

    def find_all_lockers(self) -> list[Locker]: ...

    def find_compartment(self, compartment_id: UUID) -> Compartment | None: ...

    def find_all_compartments(self, locker_id: UUID) -> list[Compartment]: ...

    def reserve_compartment(self, locker_id: UUID, compartment_id: UUID) -> bool:
        """AVAILABLE -> RESERVED, only while the locker is ONLINE. False otherwise."""
        ...


class UnitOfWork(Protocol):
    """Changes made inside `with uow:` are committed together when the block ends, or rolled back if it raises."""

    @property
    def parcels(self) -> ParcelStore: ...

    @property
    def lockers(self) -> LockerStore: ...

    def __enter__(self) -> Self: ...

    def __exit__(self, exc_type, exc, traceback) -> None: ...
