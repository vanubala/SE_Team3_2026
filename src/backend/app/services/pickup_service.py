"""Guest collection and terminal security rules (UC4: FR_01, FR_08, NFR_02, NFR_03).

No HTTP or SQL here: the controller maps the exceptions below to responses,
and the repository does the queries. This service owns the transaction.
"""
import hmac
import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID
from sqlalchemy.exc import IntegrityError
from app.db.models import CompartmentStatus, ParcelStatus, PickupSession, PickupSessionStatus
from app.repositories.pickup_repository import PickupRepository
from app.schemas.deposit import CompartmentDoorGateway
from app.security.pickup_codes import (PICKUP_SESSION_TTL, InvalidPickupSession, PickupCodeHasher,
                                       PickupSessionClaims, PickupSessionTokens)

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_DURATION = timedelta(minutes=15)
# Failures further apart than this are not "consecutive" and start a new count.
FAILURE_WINDOW = timedelta(minutes=15)
# Unlocks one session may send: the first after the PIN, then explicit retries
# when the door did not open. Bounds how often a session can reopen a door.
MAX_UNLOCKS_PER_SESSION = 3
# Never a valid hex HMAC, so a retired row can never match a PIN lookup.
RETIRED_HASH_PREFIX = 'retired:'


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime | None) -> datetime | None:
    # SQLite returns naive datetimes; every timestamp we store is UTC.
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


class PickupError(Exception):
    pass


class LockerNotFound(PickupError):
    pass


class ParcelNotFound(PickupError):
    pass


class TerminalLocked(PickupError):
    def __init__(self, retry_after_seconds: int):
        super().__init__('Terminal locked after too many failed attempts')
        self.retry_after_seconds = retry_after_seconds


class InvalidPickupCode(PickupError):
    def __init__(self, remaining_attempts: int):
        super().__init__('Invalid or expired pickup code')
        self.remaining_attempts = remaining_attempts


class PickupSessionRejected(PickupError):
    pass


class PickupStationMismatch(PickupError):
    """The pickup session belongs to another terminal station."""


class CollectionConflict(PickupError):
    pass


class PickupInProgress(PickupError):
    """The PIN is correct, but another pickup of the same parcel is still open."""

    def __init__(self, retry_after_seconds: int):
        super().__init__('A pickup of this parcel is already in progress')
        self.retry_after_seconds = retry_after_seconds


class UnlockLimitReached(PickupError):
    pass


class DoorUnavailable(PickupError):
    pass


@dataclass(frozen=True)
class UnlockResult:
    parcel_id: UUID
    compartment_id: UUID
    compartment_number: int
    session_token: str


@dataclass(frozen=True)
class CollectionResult:
    parcel_id: UUID
    status: str
    compartment_status: str


class PickupService:
    """Guest pickup as an explicit session (UC4).

    verify (PIN)      -> opens the parcel's single ACTIVE session and unlocks the door.
    unlock (token+PIN)-> retries the unlock for that same session; no new session.
    cancel (token)    -> the recipient stopped (or the terminal timed out): PIN works again.
    confirm (token)   -> door closed, parcel gone: session COMPLETED, PIN invalidated.

    The PIN stays valid until collection, so a recipient is never locked out of
    their parcel, but it cannot start a second pickup while one is in progress:
    that is a 409, not another unlock. A session ends early when the door
    command fails (CANCELLED) or when it times out (EXPIRED); then the PIN
    opens a new one.

    A retry needs the PIN as well as the token: the token only proves which
    terminal holds the session, and anyone standing at that terminal has it.
    Without the PIN, the next person at an abandoned door screen could reopen
    the door.
    """

    def __init__(self, repo: PickupRepository, hasher: PickupCodeHasher, sessions: PickupSessionTokens,
                 door: CompartmentDoorGateway, clock: Callable[[], datetime] = utcnow):
        self.repo = repo
        self.hasher = hasher
        self.sessions = sessions
        self.door = door
        self.clock = clock

    def verify_and_unlock(self, locker_id: UUID, pickup_code: str) -> UnlockResult:
        now = self.clock()
        if self.repo.find_locker(locker_id) is None:
            raise LockerNotFound()
        try:
            # Also serialises every verify at this station, so two terminals'
            # requests for the same parcel cannot both open a session.
            state = self._terminal_state(locker_id, now)
            match = self.repo.find_active_code(locker_id, self.hasher.hash(pickup_code), now)
            if match is None:
                self._record_failure(state, now)

            _code, parcel, compartment = match
            state.failed_attempts, state.last_failed_at, state.locked_until = 0, None, None
            active = self.repo.lock_active_session(parcel.parcel_id)
            if active is not None:
                expires_at = _aware(active.expires_at)
                if expires_at > now:
                    self.repo.commit()
                    raise PickupInProgress(math.ceil((expires_at - now).total_seconds()))
                active.status, active.ended_at = PickupSessionStatus.EXPIRED, now
                self.repo.flush()
            session = PickupSession(parcel_id=parcel.parcel_id, compartment_id=compartment.compartment_id,
                                    locker_id=locker_id, status=PickupSessionStatus.ACTIVE, unlock_count=1,
                                    started_at=now, expires_at=now + PICKUP_SESSION_TTL)
            try:
                self.repo.add_session(session)
            except IntegrityError as exc:
                # Another request opened a session first (uq_pickup_sessions_active_parcel).
                self.repo.rollback()
                raise PickupInProgress(int(PICKUP_SESSION_TTL.total_seconds())) from exc
            session_id = session.session_id
            self.repo.commit()
        except PickupError:
            raise
        except Exception:
            self.repo.rollback()
            raise
        try:
            self.door.unlock_compartment(locker_id=str(locker_id), compartment_id=str(compartment.compartment_id))
        except Exception as exc:
            # Retrying a failed operation must not look like a pickup in
            # progress: release the session so the same PIN works again.
            self._end_session(session_id, PickupSessionStatus.CANCELLED)
            raise DoorUnavailable() from exc
        token = self.sessions.issue(PickupSessionClaims(session_id, parcel.parcel_id,
                                                        compartment.compartment_id, locker_id), now)
        return UnlockResult(parcel.parcel_id, compartment.compartment_id,
                            compartment.compartment_number, token)

    def retry_unlock(self, terminal_locker_id: UUID, session_token: str, pickup_code: str) -> UnlockResult:
        """Send the unlock again for the session the token names (the door did not open).

        The PIN must be entered again. A wrong PIN counts towards the terminal
        lockout exactly like at /verify, so /unlock cannot be used to guess.
        """
        claims = self._claims(session_token, terminal_locker_id)
        now = self.clock()
        try:
            state = self._terminal_state(terminal_locker_id, now)
            session = self.repo.lock_session(claims.session_id)
            if session is None or session.status != PickupSessionStatus.ACTIVE \
                    or _aware(session.expires_at) <= now:
                raise PickupSessionRejected()
            if session.locker_id != terminal_locker_id:
                raise PickupStationMismatch()
            code = self.repo.lock_code_for_parcel(session.parcel_id)
            if code is None or code.used_at is not None or _aware(code.expires_at) <= now \
                    or not hmac.compare_digest(code.code_hash, self.hasher.hash(pickup_code)):
                self._record_failure(state, now)
            state.failed_attempts, state.last_failed_at, state.locked_until = 0, None, None
            if session.unlock_count >= MAX_UNLOCKS_PER_SESSION:
                self.repo.commit()
                raise UnlockLimitReached()
            compartment = self.repo.lock_compartment(session.compartment_id)
            if compartment is None or compartment.locker_id != terminal_locker_id:
                raise PickupStationMismatch()
            session.unlock_count += 1
            self.repo.commit()
        except Exception:
            self.repo.rollback()
            raise
        try:
            self.door.unlock_compartment(locker_id=str(terminal_locker_id),
                                         compartment_id=str(session.compartment_id))
        except Exception as exc:
            raise DoorUnavailable() from exc
        return UnlockResult(session.parcel_id, session.compartment_id,
                            compartment.compartment_number, session_token)

    def cancel(self, terminal_locker_id: UUID, session_token: str) -> None:
        """End the session without collecting, so the PIN can start a new pickup at once.

        Only the token holder can cancel: knowing the PIN is not enough to
        abort someone else's pickup. Cancelling twice is not an error.
        """
        claims = self._claims(session_token, terminal_locker_id)
        now = self.clock()
        try:
            session = self.repo.lock_session(claims.session_id)
            if session is None:
                raise PickupSessionRejected()
            if session.locker_id != terminal_locker_id:
                raise PickupStationMismatch()
            if session.status == PickupSessionStatus.ACTIVE and _aware(session.expires_at) > now:
                session.status, session.ended_at = PickupSessionStatus.CANCELLED, now
            elif session.status != PickupSessionStatus.CANCELLED:
                raise PickupSessionRejected()
            self.repo.commit()
        except Exception:
            self.repo.rollback()
            raise

    def confirm_collection(self, terminal_locker_id: UUID, parcel_id: UUID, compartment_id: UUID,
                           session_token: str, door_closed: bool,
                           parcel_detected: bool) -> CollectionResult:
        claims = self._claims(session_token, terminal_locker_id)
        if claims.parcel_id != parcel_id or claims.compartment_id != compartment_id:
            raise PickupSessionRejected()
        if not door_closed:
            raise CollectionConflict('Compartment door is still open')
        if parcel_detected:
            raise CollectionConflict('Parcel is still detected in the compartment')

        now = self.clock()
        try:
            parcel = self.repo.lock_parcel(parcel_id)
            if parcel is None:
                raise ParcelNotFound()
            compartment = self.repo.lock_compartment(compartment_id)
            if compartment is None or parcel.compartment_id != compartment_id \
                    or compartment.locker_id != claims.locker_id:
                raise CollectionConflict('Parcel is not stored in this compartment')
            session = self.repo.lock_session(claims.session_id)
            if session is None or session.parcel_id != parcel_id:
                raise PickupSessionRejected()
            if session.locker_id != terminal_locker_id:
                raise PickupStationMismatch()
            if session.status == PickupSessionStatus.COMPLETED:
                # Retried confirm after a dropped connection: report the same outcome.
                self.repo.commit()
                return CollectionResult(parcel.parcel_id, parcel.status, compartment.status)
            if session.status != PickupSessionStatus.ACTIVE or _aware(session.expires_at) <= now:
                raise PickupSessionRejected()
            code = self.repo.lock_code_for_parcel(parcel_id)
            if parcel.status != ParcelStatus.READY_FOR_PICKUP or code is None or code.used_at is not None:
                raise CollectionConflict('Parcel is not awaiting pickup')

            parcel.status = ParcelStatus.COLLECTED
            parcel.collected_at = now
            code.used_at = now  # single-use: invalidated on door closure (NFR_02)
            # code_hash is unique table-wide (UC3 migration 0002). Retiring the
            # hash of a used code frees that PIN for future deposits, so the
            # 1,000,000 PIN space is not used up by historical rows.
            code.code_hash = f'{RETIRED_HASH_PREFIX}{code.code_id}'
            session.status, session.ended_at = PickupSessionStatus.COMPLETED, now
            if compartment.status == CompartmentStatus.OCCUPIED:
                compartment.status = CompartmentStatus.AVAILABLE
                compartment.version += 1
            # A compartment an admin put into MAINTENANCE stays there.
            self.repo.commit()
            return CollectionResult(parcel.parcel_id, parcel.status, compartment.status)
        except Exception:
            self.repo.rollback()
            raise

    def _terminal_state(self, locker_id: UUID, now: datetime):
        """Lock the station's lockout row; raise TerminalLocked while it is locked."""
        state = self.repo.lock_terminal_state(locker_id)
        locked_until = _aware(state.locked_until)
        if locked_until is not None and locked_until > now:
            # Reject without checking the code, so a lockout cannot be used to keep guessing.
            self.repo.commit()
            raise TerminalLocked(math.ceil((locked_until - now).total_seconds()))
        if locked_until is not None:
            state.failed_attempts, state.locked_until, state.last_failed_at = 0, None, None
        last_failed = _aware(state.last_failed_at)
        if last_failed is not None and now - last_failed >= FAILURE_WINDOW:
            state.failed_attempts = 0
        return state

    def _record_failure(self, state, now: datetime) -> None:
        """Count a wrong PIN, commit it, and raise InvalidPickupCode or TerminalLocked."""
        state.failed_attempts += 1
        state.last_failed_at = now
        if state.failed_attempts >= MAX_FAILED_ATTEMPTS:
            state.locked_until = now + LOCKOUT_DURATION
            self.repo.commit()
            raise TerminalLocked(int(LOCKOUT_DURATION.total_seconds()))
        remaining = MAX_FAILED_ATTEMPTS - state.failed_attempts
        self.repo.commit()
        raise InvalidPickupCode(remaining)

    def _claims(self, session_token: str, terminal_locker_id: UUID) -> PickupSessionClaims:
        try:
            claims = self.sessions.verify(session_token)
        except InvalidPickupSession as exc:
            raise PickupSessionRejected() from exc
        if claims.locker_id != terminal_locker_id:
            raise PickupStationMismatch()
        return claims

    def _end_session(self, session_id: UUID, status: PickupSessionStatus) -> None:
        try:
            session = self.repo.lock_session(session_id)
            if session is not None and session.status == PickupSessionStatus.ACTIVE:
                session.status, session.ended_at = status, self.clock()
            self.repo.commit()
        except Exception:
            # Best effort: an unreleased session still expires after PICKUP_SESSION_TTL.
            self.repo.rollback()
