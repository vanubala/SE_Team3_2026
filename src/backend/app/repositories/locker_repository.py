"""Lockers and compartments: reading, reserving, and the status changes of UC3 to UC5.

Methods never commit: the calling service owns the transaction, so a compartment
change and a parcel change succeed or fail together (NFR_04).
"""
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.db.models import Compartment, Locker, Parcel
from app.domain import records
from app.domain.enums import CompartmentStatus, LockerStatus, ParcelStatus, SizeCategory

# Parcels that still hold their compartment. An EXPIRED parcel stays inside until a
# courier retrieves it, so it blocks restoring the compartment to AVAILABLE.
ACTIVE_PARCEL_STATUSES = (ParcelStatus.ASSIGNED, ParcelStatus.READY_FOR_PICKUP, ParcelStatus.EXPIRED)


def to_locker(row: Locker) -> records.Locker:
    return records.Locker(
        locker_id=row.locker_id,
        name=row.name,
        address=row.address,
        opening_hours=row.opening_hours,
        operational_status=LockerStatus(row.operational_status),
    )


def to_compartment(row: Compartment) -> records.Compartment:
    return records.Compartment(
        compartment_id=row.compartment_id,
        locker_id=row.locker_id,
        compartment_number=row.compartment_number,
        size_category=SizeCategory(row.size_category),
        status=CompartmentStatus(row.status),
    )


class LockerRepository:
    def __init__(self, session: Session):
        self.session = session

    # Reading (UC2, UC5) ----------------------------------------------------------
    # find_locker, find_all_lockers, find_compartment and find_all_compartments return records for registration
    # and assignment; find_all_with_compartments returns ORM objects for the admin module.

    def find_locker(self, locker_id: UUID) -> records.Locker | None:
        # populate_existing: read the row again, so a status change committed in the meantime is seen.
        row = self.session.get(Locker, locker_id, populate_existing=True)
        return None if row is None else to_locker(row)

    def find_all_lockers(self) -> list[records.Locker]:
        query = select(Locker).order_by(Locker.name, Locker.locker_id)
        return [to_locker(row) for row in self.session.scalars(query)]

    def find_all_with_compartments(self) -> list[Locker]:
        """Every locker with its compartments, in two queries whatever the number of lockers."""
        query = select(Locker).options(selectinload(Locker.compartments)).order_by(Locker.name, Locker.locker_id)
        return list(self.session.scalars(query))

    def find_compartment(self, compartment_id: UUID) -> records.Compartment | None:
        row = self.session.get(Compartment, compartment_id)
        return None if row is None else to_compartment(row)

    def find_all_compartments(self, locker_id: UUID) -> list[records.Compartment]:
        query = (
            select(Compartment)
            .where(Compartment.locker_id == locker_id)
            .order_by(Compartment.compartment_number)
        )
        return [to_compartment(row) for row in self.session.scalars(query)]

    def has_active_parcel(self, compartment_id: UUID) -> bool:
        query = select(Parcel.parcel_id).where(
            Parcel.compartment_id == compartment_id,
            Parcel.status.in_(ACTIVE_PARCEL_STATUSES),
        )
        return self.session.scalar(query.limit(1)) is not None

    def count_active_parcels(self, locker_id: UUID) -> int:
        query = (
            select(func.count())
            .select_from(Parcel)
            .join(Compartment, Parcel.compartment_id == Compartment.compartment_id)
            .where(Compartment.locker_id == locker_id, Parcel.status.in_(ACTIVE_PARCEL_STATUSES))
        )
        return self.session.scalar(query)

    # Row locks -------------------------------------------------------------------

    def get_locker_for_update(self, locker_id: UUID) -> Locker | None:
        return self.session.scalar(
            select(Locker)
            .where(Locker.locker_id == locker_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    def get_compartment_for_update(self, compartment_id: UUID) -> Compartment | None:
        return self.session.scalar(
            select(Compartment)
            .where(Compartment.compartment_id == compartment_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    # Parcel lifecycle (UC2 to UC4) ---------------------------------------------------

    def reserve_compartment(self, locker_id: UUID, compartment_id: UUID) -> bool:
        """AVAILABLE -> RESERVED, only while the locker is ONLINE."""
        # Shared lock on the locker row, so the locker cannot be set offline during the reservation.
        locker_status = self.session.scalar(
            select(Locker.operational_status).where(Locker.locker_id == locker_id).with_for_update(read=True)
        )
        if locker_status != LockerStatus.ONLINE:
            return False
        return self._transition(
            compartment_id, CompartmentStatus.AVAILABLE, CompartmentStatus.RESERVED, locker_id=locker_id
        )

    def occupy_compartment(self, compartment_id: UUID) -> bool:
        """RESERVED -> OCCUPIED. False if the compartment was put in MAINTENANCE meanwhile."""
        return self._transition(compartment_id, CompartmentStatus.RESERVED, CompartmentStatus.OCCUPIED)

    def release_compartment(self, compartment_id: UUID) -> bool:
        """OCCUPIED -> AVAILABLE. False for a compartment in MAINTENANCE, which stays there."""
        return self._transition(compartment_id, CompartmentStatus.OCCUPIED, CompartmentStatus.AVAILABLE)

    # Administration (UC5) --------------------------------------------------------

    def set_locker_status(self, locker_id: UUID, status: LockerStatus) -> None:
        self.session.execute(
            update(Locker).where(Locker.locker_id == locker_id).values(operational_status=status)
        )

    def set_compartment_status(self, compartment_id: UUID, status: CompartmentStatus, expected_version: int) -> bool:
        """False means another transaction changed the compartment since it was read."""
        result = self.session.execute(
            update(Compartment)
            .where(Compartment.compartment_id == compartment_id, Compartment.version == expected_version)
            .values(status=status, version=Compartment.version + 1)
        )
        return result.rowcount == 1

    def _transition(
        self,
        compartment_id: UUID,
        current: CompartmentStatus,
        new: CompartmentStatus,
        locker_id: UUID | None = None,
    ) -> bool:
        # Only updates the compartment if it is still in `current`. version is the optimistic-locking counter.
        query = update(Compartment).where(
            Compartment.compartment_id == compartment_id,
            Compartment.status == current,
        )
        if locker_id is not None:
            query = query.where(Compartment.locker_id == locker_id)
        result = self.session.execute(query.values(status=new, version=Compartment.version + 1))
        return result.rowcount == 1
