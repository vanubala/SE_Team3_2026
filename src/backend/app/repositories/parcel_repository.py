"""Saving and loading parcels."""
from dataclasses import asdict
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import models
from app.domain.enums import ParcelStatus, SizeCategory
from app.domain.records import Parcel, ParcelSummary


def to_parcel(row: models.Parcel) -> Parcel:
    return Parcel(
        parcel_id=row.parcel_id,
        tracking_number=row.tracking_number,
        size_category=SizeCategory(row.size_category),
        status=ParcelStatus(row.status),
        registered_by_courier_id=row.registered_by_courier_id,
        recipient_contact=row.recipient_contact,
        registered_at=row.registered_at,
        expected_delivery=row.expected_delivery,
        preferred_locker_id=row.preferred_locker_id,
        compartment_id=row.compartment_id,
        notes=row.notes,
    )


class ParcelRepository:
    def __init__(self, session: Session):
        self.session = session

    def exists_by_tracking_number(self, tracking_number: str) -> bool:
        query = select(models.Parcel.parcel_id).where(models.Parcel.tracking_number == tracking_number)
        return self.session.scalar(query) is not None

    def save(self, parcel: Parcel) -> bool:
        """Adds the parcel to the session. Returns False if a parcel with the same tracking number already exists.
        Raises the database error for any other failure."""
        self.session.add(models.Parcel(**asdict(parcel)))
        try:
            self.session.flush()
        except IntegrityError:
            # After a failed INSERT, PostgreSQL rejects further queries until the transaction is rolled back.
            self.session.rollback()
            if self.exists_by_tracking_number(parcel.tracking_number):
                return False
            raise
        return True

    def find_by_id(self, parcel_id: UUID) -> Parcel | None:
        row = self.session.get(models.Parcel, parcel_id)
        return None if row is None else to_parcel(row)

    def find_by_courier(self, courier_id: UUID, status: str | None = None) -> list[ParcelSummary]:
        """Returns the courier's parcels, oldest first, each with its locker (the assigned one, or the preferred one
        before assignment) and its compartment number once assigned."""
        parcel, compartment, locker = models.Parcel, models.Compartment, models.Locker
        query = (
            select(parcel, compartment.compartment_number, locker.locker_id, locker.name)
            .outerjoin(compartment, parcel.compartment_id == compartment.compartment_id)
            .outerjoin(locker, locker.locker_id == func.coalesce(compartment.locker_id, parcel.preferred_locker_id))
            .where(parcel.registered_by_courier_id == courier_id)
        )
        if status is not None:
            query = query.where(parcel.status == status)

        rows = self.session.execute(query.order_by(parcel.registered_at, parcel.tracking_number)).all()
        return [
            ParcelSummary(
                **asdict(to_parcel(row)),
                locker_id=locker_id,
                locker_name=locker_name,
                compartment_number=compartment_number,
            )
            for row, compartment_number, locker_id, locker_name in rows
        ]

    def update_assignment(self, parcel_id: UUID, compartment_id: UUID) -> bool:
        # Only updates the parcel if it is still REGISTERED.
        result = self.session.execute(
            update(models.Parcel)
            .where(models.Parcel.parcel_id == parcel_id, models.Parcel.status == ParcelStatus.REGISTERED)
            .values(status=ParcelStatus.ASSIGNED, compartment_id=compartment_id)
            .execution_options(synchronize_session="fetch")
        )
        return result.rowcount == 1
