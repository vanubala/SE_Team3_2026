"""HTTP controller for UC3 physical terminal deposit endpoints."""
from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.db.models import Locker
from app.schemas.deposit import (
    DepositConfirmationRequest,
    DepositConfirmationResponse,
    DepositUnlockRequest,
    DepositUnlockResponse,
    TerminalContext,
)
from app.services.deposit_service import (
    DepositConflict,
    DepositForbidden,
    DepositHardwareUnavailable,
    DepositService,
    ParcelNotFound,
    PickupCodeUnavailable,
)
from app.services.notification_service import NotificationService


class DepositController:
    """Build the UC3 router using shared app dependencies supplied at integration."""

    def __init__(
        self,
        get_deposit_service: Callable[..., DepositService],
        get_notification_service: Callable[..., NotificationService],
    ) -> None:
        self.router = APIRouter(
            prefix="/api/terminal", tags=["UC3 parcel deposit"]
        )

        @self.router.get(
            "/lockers",
            status_code=status.HTTP_200_OK,
        )
        def list_terminal_lockers(db: Session = Depends(get_db)) -> list[dict]:
            lockers = db.execute(select(Locker).order_by(Locker.name)).scalars().all()
            return [
                {
                    "lockerId": str(locker.locker_id),
                    "name": locker.name,
                    "address": locker.address,
                    "openingHours": locker.opening_hours,
                    "operationalStatus": locker.operational_status,
                }
                for locker in lockers
            ]

        @self.router.post(
            "/deposit/unlock",
            response_model=DepositUnlockResponse,
            status_code=status.HTTP_200_OK,
        )
        def request_unlock(
            payload: DepositUnlockRequest,
            deposit_service: DepositService = Depends(get_deposit_service),
        ) -> DepositUnlockResponse:
            terminal = TerminalContext(locker_id=payload.locker_id)
            try:
                return deposit_service.request_unlock(payload, terminal)
            except ParcelNotFound as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except DepositConflict as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            except DepositForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc)) from exc
            except DepositHardwareUnavailable as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc

        @self.router.post(
            "/deposit/confirm",
            response_model=DepositConfirmationResponse,
            status_code=status.HTTP_200_OK,
        )
        def confirm_deposit(
            payload: DepositConfirmationRequest,
            background_tasks: BackgroundTasks,
            x_locker_id: UUID | None = Header(default=None, alias="X-Locker-Id"),
            deposit_service: DepositService = Depends(get_deposit_service),
            notification_service: NotificationService = Depends(
                get_notification_service
            ),
        ) -> DepositConfirmationResponse:
            locker_id = getattr(payload, "locker_id", None) or x_locker_id
            if locker_id is None:
                raise HTTPException(
                    status_code=400, detail="Missing X-Locker-Id header."
                )
            terminal = TerminalContext(locker_id=locker_id)

            try:
                outcome = deposit_service.confirm_deposit(payload, terminal)
            except ParcelNotFound as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except DepositConflict as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            except DepositForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc)) from exc
            except PickupCodeUnavailable as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc

            if outcome.event is not None:
                background_tasks.add_task(
                    notification_service.handle_parcel_deposited, outcome.event
                )
            return outcome.response