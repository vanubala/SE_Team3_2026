"""Data access for guest pickup (UC4). The service decides when to commit."""
from datetime import datetime
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session
from app.db.models import (Compartment, Locker, Parcel, ParcelStatus, PickupCode, PickupSession,
                           PickupSessionStatus, TerminalLockout)


class PickupRepository:
    def __init__(self, db: Session):
        self.db = db

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()

    def flush(self) -> None:
        self.db.flush()

    def find_locker(self, locker_id: UUID) -> Locker | None:
        return self.db.get(Locker, locker_id)

    def lock_terminal_state(self, locker_id: UUID) -> TerminalLockout:
        """Return the locker's lockout row, holding a row lock until commit.

        Initializes a default row if none exists yet so the first attempt on a
        station always has a locked state row to inspect and update.
        """
        dialect_name = self.db.get_bind().dialect.name if self.db.get_bind() is not None else ""
        insert = postgresql.insert if dialect_name == "postgresql" else sqlite.insert
        self.db.execute(
            insert(TerminalLockout)
            .values(
                locker_id=locker_id,
                failed_attempts=0,
                last_failed_at=None,
                locked_until=None,
            )
            .on_conflict_do_nothing(index_elements=["locker_id"])
        )
        return self.db.scalars(
            select(TerminalLockout)
            .where(TerminalLockout.locker_id == locker_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).one()

    def find_active_code(self, locker_id: UUID, code_hash: str, now: datetime
                         ) -> tuple[PickupCode, Parcel, Compartment] | None:
        row = self.db.execute(
            select(PickupCode, Parcel, Compartment)
            .join(Parcel, Parcel.parcel_id == PickupCode.parcel_id)
            .join(Compartment, Compartment.compartment_id == Parcel.compartment_id)
            .where(Compartment.locker_id == locker_id,
                   PickupCode.code_hash == code_hash,
                   PickupCode.used_at.is_(None),
                   PickupCode.expires_at > now,
                   Parcel.status == ParcelStatus.READY_FOR_PICKUP)
        ).first()
        return None if row is None else (row[0], row[1], row[2])

    def lock_parcel(self, parcel_id: UUID) -> Parcel | None:
        return self.db.scalars(select(Parcel).where(Parcel.parcel_id == parcel_id)
                               .with_for_update().execution_options(populate_existing=True)).first()

    def lock_code_for_parcel(self, parcel_id: UUID) -> PickupCode | None:
        return self.db.scalars(select(PickupCode).where(PickupCode.parcel_id == parcel_id)
                               .with_for_update().execution_options(populate_existing=True)).first()

    def lock_compartment(self, compartment_id: UUID) -> Compartment | None:
        return self.db.scalars(select(Compartment).where(Compartment.compartment_id == compartment_id)
                               .with_for_update().execution_options(populate_existing=True)).first()

    def lock_active_session(self, parcel_id: UUID) -> PickupSession | None:
        return self.db.scalars(select(PickupSession)
                               .where(PickupSession.parcel_id == parcel_id,
                                      PickupSession.status == PickupSessionStatus.ACTIVE)
                               .with_for_update().execution_options(populate_existing=True)).first()

    def lock_session(self, session_id: UUID) -> PickupSession | None:
        return self.db.scalars(select(PickupSession).where(PickupSession.session_id == session_id)
                               .with_for_update().execution_options(populate_existing=True)).first()

    def add_session(self, session: PickupSession) -> None:
        """Insert now, so a concurrent second session for the parcel fails on
        uq_pickup_sessions_active_parcel instead of at commit."""
        self.db.add(session)
        self.db.flush()