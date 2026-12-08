"""HTTP controller for UC3 physical terminal deposit endpoints."""
from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, status

from app.controllers.parcel_dependencies import Assignment
from app.schemas.deposit import (
    DepositConfirmationRequest,
    DepositConfirmationResponse,
    DepositUnlockRequest,
    DepositUnlockResponse,
    TerminalContext,
)
from app.schemas.parcels import LockerOut
from app.security.terminal_auth import TERMINAL_STATION_FORBIDDEN, Terminal
from app.services.deposit_service import (
    DepositConflict,
    DepositForbidden,
    DepositHardwareUnavailable,
    DepositService,
    ParcelNotFound,
    PickupCodeUnavailable,
)
from app.services.notification_service import NotificationService


def _check_station(x_locker_id: UUID | None, terminal: Terminal) -> None:
    if x_locker_id is not None and x_locker_id != terminal.locker_id:
        raise HTTPException(status_code=403, detail=TERMINAL_STATION_FORBIDDEN)


class DepositController:
    """Build the UC3 router using shared app dependencies supplied at integration."""

    def __init__(
        self,
        get_deposit_service: Callable[..., DepositService],
        get_notification_service: Callable[..., NotificationService],
    ) -> None:
        self.router = APIRouter(tags=["UC3 parcel deposit"])

        @self.router.get(
            "/lockers",
            status_code=status.HTTP_200_OK,
            responses={404: {"description": "Terminal station not found"}},
        )
        def list_terminal_lockers(terminal: Terminal, service: Assignment) -> list[LockerOut]:
            return [LockerOut.model_validate(service.get_locker(terminal.locker_id))]

        @self.router.post(
            "/deposit/unlock",
            response_model=DepositUnlockResponse,
            status_code=status.HTTP_200_OK,
            responses={403: {"description": "Terminal cannot operate this station"}},
        )
        def request_unlock(
            payload: DepositUnlockRequest,
            terminal: Terminal,
            x_locker_id: UUID | None = Header(default=None, alias="X-Locker-Id"),
            deposit_service: DepositService = Depends(get_deposit_service),
        ) -> DepositUnlockResponse:
            _check_station(x_locker_id, terminal)
            if payload.locker_id != terminal.locker_id:
                raise HTTPException(status_code=403, detail=TERMINAL_STATION_FORBIDDEN)
            try:
                return deposit_service.request_unlock(
                    payload, TerminalContext(locker_id=str(terminal.locker_id))
                )
            except ParcelNotFound as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except DepositConflict as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            except DepositForbidden as exc:
                raise HTTPException(status_code=403, detail=TERMINAL_STATION_FORBIDDEN) from exc
            except DepositHardwareUnavailable as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc

        @self.router.post(
            "/deposit/confirm",
            response_model=DepositConfirmationResponse,
            status_code=status.HTTP_200_OK,
            responses={403: {"description": "Terminal cannot operate this station"}},
        )
        def confirm_deposit(
            payload: DepositConfirmationRequest,
            background_tasks: BackgroundTasks,
            terminal: Terminal,
            x_locker_id: UUID | None = Header(default=None, alias="X-Locker-Id"),
            deposit_service: DepositService = Depends(get_deposit_service),
            notification_service: NotificationService = Depends(
                get_notification_service
            ),
        ) -> DepositConfirmationResponse:
            _check_station(x_locker_id, terminal)

            try:
                outcome = deposit_service.confirm_deposit(
                    payload, TerminalContext(locker_id=str(terminal.locker_id))
                )
            except ParcelNotFound as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except DepositConflict as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            except DepositForbidden as exc:
                raise HTTPException(status_code=403, detail=TERMINAL_STATION_FORBIDDEN) from exc
            except PickupCodeUnavailable as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc

            if outcome.event is not None:
                background_tasks.add_task(
                    notification_service.handle_parcel_deposited, outcome.event
                )
            return outcome.response
