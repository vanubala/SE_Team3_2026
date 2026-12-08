"""Guest pickup at the locker terminal (UC4, Schemas-Endpoints §2.5)."""
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.errors import envelope
from app.repositories.pickup_repository import PickupRepository
from app.schemas.pickup import (
    PickupConfirmRequest,
    PickupConfirmResponse,
    PickupSessionRequest,
    PickupUnlockRequest,
    PickupVerifyRequest,
    PickupVerifyResponse,
)
from app.security.terminal_auth import TERMINAL_STATION_FORBIDDEN, Terminal
from app.services.hardware import ConsoleDoorGateway
from app.services.pickup_service import (
    CollectionConflict,
    DoorUnavailable,
    InvalidPickupCode,
    LockerNotFound,
    ParcelNotFound,
    PickupInProgress,
    PickupService,
    PickupSessionRejected,
    PickupStationMismatch,
    TerminalLocked,
    UnlockLimitReached,
)

router = APIRouter(
    prefix="/pickup",
    tags=["Guest pickup"],
    responses={
        403: {"description": "Terminal cannot operate this station"},
        400: {"description": "Malformed request or X-Locker-Id header"},
    },
)

NO_STORE = {"Cache-Control": "no-store"}


def get_pickup_service(request: Request, db: Session = Depends(get_db)) -> PickupService:
    if request.app.state.pickup_codes is None:
        raise HTTPException(
            503,
            "Pickup is not configured: set PICKUP_CODE_SECRET",
            headers=NO_STORE,
        )
    return PickupService(
        PickupRepository(db),
        request.app.state.pickup_codes,
        request.app.state.pickup_sessions,
        ConsoleDoorGateway(),
    )


def _error(status: int, message: str, headers: dict | None = None, **extra) -> JSONResponse:
    return JSONResponse(
        envelope(status, message) | extra,
        status_code=status,
        headers=NO_STORE | (headers or {}),
    )


def _check_station(x_locker_id: UUID | None, terminal: Terminal) -> JSONResponse | None:
    if x_locker_id is not None and x_locker_id != terminal.locker_id:
        return _error(403, TERMINAL_STATION_FORBIDDEN)
    return None


@router.post(
    "/verify",
    response_model=PickupVerifyResponse,
    responses={
        400: {"description": "Invalid request"},
        401: {"description": "Invalid terminal credential or pickup code"},
        404: {"description": "Unknown locker"},
        409: {"description": "A pickup of this parcel is already in progress"},
        423: {"description": "Terminal locked"},
        503: {"description": "Compartment could not be unlocked"},
    },
)
def verify(
    payload: PickupVerifyRequest,
    response: Response,
    terminal: Terminal,
    x_locker_id: UUID | None = Header(default=None, alias="X-Locker-Id"),
    service: PickupService = Depends(get_pickup_service),
):
    mismatch = _check_station(x_locker_id, terminal)
    if mismatch is not None:
        return mismatch
    if payload.lockerId != terminal.locker_id:
        return _error(403, TERMINAL_STATION_FORBIDDEN)
    try:
        result = service.verify_and_unlock(terminal.locker_id, payload.pickupCode)
    except LockerNotFound:
        return _error(404, "Locker not found")
    except TerminalLocked as exc:
        return _error(
            423,
            "Terminal locked after 5 failed attempts. Try again later.",
            {"Retry-After": str(exc.retry_after_seconds)},
            retryAfterSeconds=exc.retry_after_seconds,
        )
    except InvalidPickupCode as exc:
        return _error(
            401,
            "Invalid or expired pickup code",
            remainingAttempts=exc.remaining_attempts,
        )
    except PickupInProgress as exc:
        return _error(
            409,
            "A pickup of this parcel is already in progress",
            {"Retry-After": str(exc.retry_after_seconds)},
            retryAfterSeconds=exc.retry_after_seconds,
        )
    except DoorUnavailable:
        return _error(503, "The compartment could not be unlocked. Please try again.")
    return _unlock_response(response, result)


@router.post(
    "/unlock",
    response_model=PickupVerifyResponse,
    responses={
        400: {"description": "Invalid request"},
        401: {"description": "Invalid terminal credential, PIN or pickup session"},
        409: {"description": "Unlock retry limit reached for this session"},
        423: {"description": "Terminal locked"},
        503: {"description": "Compartment could not be unlocked"},
    },
)
def retry_unlock(
    payload: PickupUnlockRequest,
    response: Response,
    terminal: Terminal,
    x_locker_id: UUID | None = Header(default=None, alias="X-Locker-Id"),
    service: PickupService = Depends(get_pickup_service),
):
    """Reopen the door for the current pickup session without starting a new one.

    The PIN is required again, so a door screen left behind cannot be used to
    reopen the door; wrong PINs count towards the terminal lockout.
    """
    mismatch = _check_station(x_locker_id, terminal)
    if mismatch is not None:
        return mismatch
    try:
        result = service.retry_unlock(terminal.locker_id, payload.pickupSessionToken, payload.pickupCode)
    except PickupStationMismatch:
        return _error(403, TERMINAL_STATION_FORBIDDEN)
    except PickupSessionRejected:
        return _error(401, "Invalid or expired pickup session")
    except TerminalLocked as exc:
        return _error(
            423,
            "Terminal locked after 5 failed attempts. Try again later.",
            {"Retry-After": str(exc.retry_after_seconds)},
            retryAfterSeconds=exc.retry_after_seconds,
        )
    except InvalidPickupCode as exc:
        return _error(
            401,
            "Invalid or expired pickup code",
            remainingAttempts=exc.remaining_attempts,
        )
    except UnlockLimitReached:
        return _error(409, "Unlock retry limit reached. Please contact support.")
    except DoorUnavailable:
        return _error(503, "The compartment could not be unlocked. Please try again.")
    return _unlock_response(response, result)


@router.post(
    "/cancel",
    status_code=204,
    responses={
        400: {"description": "Invalid request"},
        401: {"description": "Invalid terminal credential or pickup session"},
    },
)
def cancel(
    payload: PickupSessionRequest,
    terminal: Terminal,
    x_locker_id: UUID | None = Header(default=None, alias="X-Locker-Id"),
    service: PickupService = Depends(get_pickup_service),
):
    """End the current pickup session without collecting; the PIN works again."""
    mismatch = _check_station(x_locker_id, terminal)
    if mismatch is not None:
        return mismatch
    try:
        service.cancel(terminal.locker_id, payload.pickupSessionToken)
    except PickupStationMismatch:
        return _error(403, TERMINAL_STATION_FORBIDDEN)
    except PickupSessionRejected:
        return _error(401, "Invalid or expired pickup session")
    return Response(status_code=204, headers=NO_STORE)


def _unlock_response(response: Response, result) -> PickupVerifyResponse:
    response.headers.update(NO_STORE)
    return PickupVerifyResponse(
        parcelId=result.parcel_id,
        compartmentId=result.compartment_id,
        compartmentNumber=result.compartment_number,
        pickupSessionToken=result.session_token,
    )


@router.post(
    "/confirm",
    response_model=PickupConfirmResponse,
    responses={
        400: {"description": "Invalid request"},
        401: {"description": "Invalid terminal credential or pickup session"},
        404: {"description": "Unknown parcel"},
        409: {"description": "Collection not possible"},
    },
)
def confirm(
    payload: PickupConfirmRequest,
    response: Response,
    terminal: Terminal,
    x_locker_id: UUID | None = Header(default=None, alias="X-Locker-Id"),
    service: PickupService = Depends(get_pickup_service),
):
    mismatch = _check_station(x_locker_id, terminal)
    if mismatch is not None:
        return mismatch
    try:
        result = service.confirm_collection(
            terminal.locker_id,
            payload.parcelId,
            payload.compartmentId,
            payload.pickupSessionToken,
            payload.doorClosed,
            payload.parcelDetected,
        )
    except PickupStationMismatch:
        return _error(403, TERMINAL_STATION_FORBIDDEN)
    except PickupSessionRejected:
        return _error(401, "Invalid or expired pickup session")
    except ParcelNotFound:
        return _error(404, "Parcel not found")
    except CollectionConflict as exc:
        return _error(409, str(exc))
    response.headers.update(NO_STORE)
    return PickupConfirmResponse(
        parcelId=result.parcel_id,
        status=result.status,
        compartmentStatus=result.compartment_status,
    )
