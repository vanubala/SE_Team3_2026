"""The repositories of one request, for parcel registration and assignment."""
from sqlalchemy.orm import Session

from app.repositories.locker_repository import LockerRepository
from app.repositories.parcel_repository import ParcelRepository


class UnitOfWork:
    """Repositories of one request on one session. Changes made inside `with uow:` are committed together when
    the block ends, or rolled back if it raises."""

    def __init__(self, session: Session):
        self.session = session
        self.parcels = ParcelRepository(session)
        self.lockers = LockerRepository(session)

    def __enter__(self) -> "UnitOfWork":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        if exc_type is not None:
            self.rollback()
            return
        try:
            self.commit()
        except Exception:
            self.rollback()
            raise

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
