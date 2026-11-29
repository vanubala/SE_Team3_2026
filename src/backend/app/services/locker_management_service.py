"""Business rules for UC5: locker monitoring (FR_09) and status changes (FR_10). No HTTP code here."""
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import UUID

from app.db.models import Compartment, CompartmentStatus, Locker, LockerStatus, SizeCategory
from app.repositories.locker_repository import LockerRepository


class LockerManagementError(Exception):
    pass


class LockerNotFound(LockerManagementError):
    pass


class CompartmentNotFound(LockerManagementError):
    pass


class CompartmentStatusConflict(LockerManagementError):
    pass


class InvalidCompartmentStatus(LockerManagementError):
    pass


@dataclass(frozen=True)
class Occupancy:
    total: int
    available: int
    reserved: int
    occupied: int
    maintenance: int
    occupancy_rate: float
    available_by_size: dict[str, int]


@dataclass(frozen=True)
class LockerOverview:
    locker: Locker
    occupancy: Occupancy


@dataclass(frozen=True)
class StatusChange:
    target_id: UUID
    status: str
    warning: str | None = None


class LockerManagementService:
    def __init__(self, repository: LockerRepository):
        self.repository = repository

    def get_overview(self) -> list[LockerOverview]:
        """Every locker with its occupancy figures (FR_09)."""
        return [
            LockerOverview(locker, occupancy_of(locker.compartments))
            for locker in self.repository.find_all_with_compartments()
        ]

    def change_compartment_status(self, compartment_id: UUID, status: CompartmentStatus) -> StatusChange:
        """Blocks a compartment or restores it to service (FR_10)."""
        # RESERVED and OCCUPIED come from parcel operations, never from an administrator.
        if status not in (CompartmentStatus.AVAILABLE, CompartmentStatus.MAINTENANCE):
            raise InvalidCompartmentStatus("Status must be AVAILABLE or MAINTENANCE.")

        with self._transaction():
            compartment = self.repository.get_compartment_for_update(compartment_id)
            if compartment is None:
                raise CompartmentNotFound(f"Compartment {compartment_id} does not exist.")
            version = compartment.version

            has_parcel = self.repository.has_active_parcel(compartment_id)
            if status == CompartmentStatus.AVAILABLE and has_parcel:
                raise CompartmentStatusConflict(
                    f"Compartment {compartment.compartment_number} still has an active parcel. "
                    "Resolve the parcel before making it AVAILABLE."
                )
            warning = None
            if status == CompartmentStatus.MAINTENANCE and has_parcel:
                warning = "This compartment still has an active parcel. No new parcel can be assigned to it."

            if compartment.status != status and not self.repository.set_compartment_status(
                compartment_id, status, version
            ):
                raise CompartmentStatusConflict(
                    "The compartment was changed by someone else. Reload it and try again."
                )
        return StatusChange(compartment_id, status.value, warning)

    def change_locker_status(self, locker_id: UUID, status: LockerStatus) -> StatusChange:
        """Takes a whole locker out of service or restores it (FR_10).

        Compartment statuses are left as they are, so restoring a locker does not
        restore compartments that are individually in MAINTENANCE.
        """
        with self._transaction():
            if self.repository.get_locker_for_update(locker_id) is None:
                raise LockerNotFound(f"Locker {locker_id} does not exist.")
            warning = None
            if status != LockerStatus.ONLINE:
                parcels = self.repository.count_active_parcels(locker_id)
                if parcels:
                    warning = (
                        f"This locker still has {parcels} active parcel(s). No new parcels can be assigned to it."
                    )
            self.repository.set_locker_status(locker_id, status)
        return StatusChange(locker_id, status.value, warning)

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        session = self.repository.session
        try:
            yield
            session.commit()
        except Exception:
            session.rollback()
            raise


def occupancy_of(compartments: list[Compartment]) -> Occupancy:
    """Counts per status. The occupancy rate is the share of RESERVED and OCCUPIED compartments."""
    total = len(compartments)
    counts = Counter(c.status for c in compartments)
    free_sizes = Counter(c.size_category for c in compartments if c.status == CompartmentStatus.AVAILABLE)
    in_use = counts[CompartmentStatus.RESERVED] + counts[CompartmentStatus.OCCUPIED]
    return Occupancy(
        total=total,
        available=counts[CompartmentStatus.AVAILABLE],
        reserved=counts[CompartmentStatus.RESERVED],
        occupied=counts[CompartmentStatus.OCCUPIED],
        maintenance=counts[CompartmentStatus.MAINTENANCE],
        occupancy_rate=round(100 * in_use / total, 1) if total else 0.0,
        available_by_size={size.value: free_sizes[size] for size in SizeCategory},
    )
