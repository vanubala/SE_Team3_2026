"""Compartment assignment (UC2, FR_04, NFR_04)."""
from dataclasses import replace
from uuid import UUID

from app.domain.enums import CompartmentStatus, LockerStatus, ParcelStatus, SizeCategory
from app.domain.records import Compartment, Locker, Parcel
from app.repositories.unit_of_work import UnitOfWork
from app.services.parcel_errors import (
    CompartmentNotFound,
    CompartmentTaken,
    CompartmentTooSmall,
    LockerNotFound,
    LockerUnavailable,
    NoCompartmentAvailable,
    ParcelNotFound,
    ParcelNotRegistered,
)
from app.services.sizes import SIZE_RANK, parse_size


def fitting_sizes(parcel_size: SizeCategory) -> list[SizeCategory]:
    return [size for size, rank in SIZE_RANK.items() if rank >= SIZE_RANK[parcel_size]]


def select_smallest_fitting_compartment(compartments: list[Compartment]) -> list[Compartment]:
    return sorted(compartments, key=lambda c: (SIZE_RANK[c.size_category], c.compartment_number))


class AssignmentService:
    def __init__(self, uow: UnitOfWork):
        self.uow = uow

    def get_available_and_recommended_compartments(
        self, locker_id: UUID, parcel_size: str
    ) -> tuple[Compartment, list[Compartment]]:
        """Returns the recommended compartment (the smallest AVAILABLE one that fits) and all compartments
        of the locker, ordered by number, so the UI can show the full cabinet. The locker must be ONLINE.
        Raises InvalidParcelData, LockerNotFound, LockerUnavailable or NoCompartmentAvailable."""
        size = parse_size(parcel_size)
        self._check_locker_in_service(locker_id)
        all_compartments = self.uow.lockers.find_all_compartments(locker_id)
        allowed_sizes = set(fitting_sizes(size))
        fitting_available = [
            c
            for c in all_compartments
            if c.status == CompartmentStatus.AVAILABLE and c.size_category in allowed_sizes
        ]
        if not fitting_available:
            raise NoCompartmentAvailable("No suitable compartment available at this locker")
        ordered_fitting = select_smallest_fitting_compartment(fitting_available)
        return ordered_fitting[0], all_compartments

    def get_locker(self, locker_id: UUID) -> Locker:
        """Returns the locker. Raises LockerNotFound."""
        locker = self.uow.lockers.find_locker(locker_id)
        if locker is None:
            raise LockerNotFound("Locker not found")
        return locker

    def list_lockers(self) -> list[Locker]:
        """Returns all lockers, ordered by name."""
        return self.uow.lockers.find_all_lockers()

    def assign_compartment(
        self, courier_id: UUID, parcel_id: UUID, locker_id: UUID, compartment_id: UUID
    ) -> tuple[Parcel, Compartment]:
        """Reserves the compartment and sets the parcel to ASSIGNED. Only the courier who registered the
        parcel can do this. Returns the parcel and the compartment.
        Raises ParcelNotFound (also for another courier's parcel), ParcelNotRegistered, LockerNotFound,
        LockerUnavailable, CompartmentNotFound, CompartmentTooSmall or CompartmentTaken.
        Nothing is changed when an error is raised."""
        with self.uow:
            parcel = self.uow.parcels.find_by_id(parcel_id)
            # Same error as for a missing parcel, so other couriers' parcel IDs are not revealed.
            if parcel is None or parcel.registered_by_courier_id != courier_id:
                raise ParcelNotFound("Parcel not found")
            if parcel.status != ParcelStatus.REGISTERED:
                raise ParcelNotRegistered("Parcel is not waiting for a compartment")
            self._check_locker_in_service(locker_id)
            compartment = self.uow.lockers.find_compartment(compartment_id)
            if compartment is None or compartment.locker_id != locker_id:
                raise CompartmentNotFound("Compartment not found at this locker")
            if SIZE_RANK[compartment.size_category] < SIZE_RANK[parcel.size_category]:
                raise CompartmentTooSmall("Compartment is too small for this parcel")
            if not self.uow.lockers.reserve_compartment(locker_id, compartment_id):
                # The compartment was taken or the locker went offline; check the locker again for the right error.
                self._check_locker_in_service(locker_id)
                raise CompartmentTaken("Compartment no longer available")
            if not self.uow.parcels.update_assignment(parcel_id, compartment_id):
                raise ParcelNotRegistered("Parcel is not waiting for a compartment")
        return (
            replace(parcel, status=ParcelStatus.ASSIGNED, compartment_id=compartment_id),
            replace(compartment, status=CompartmentStatus.RESERVED),
        )

    def _check_locker_in_service(self, locker_id: UUID) -> None:
        if self.get_locker(locker_id).operational_status != LockerStatus.ONLINE:
            raise LockerUnavailable("Locker is not in service")
