"""AdminLockerController: routes for UC5 (FR_09, FR_10). HTTP only; the rules are in LockerManagementService."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db.models import CompartmentStatus
from app.db.session import get_db
from app.errors import error_response
from app.repositories.locker_repository import LockerRepository
from app.schemas.admin import (
    AdminCompartmentOut,
    AdminLockerOut,
    CompartmentStatusIn,
    CompartmentStatusOut,
    LockerStatusIn,
    LockerStatusOut,
    OccupancyOut,
)
from app.security.dependencies import require_admin
from app.services import locker_management_service as service_module
from app.services.locker_management_service import LockerManagementService, LockerOverview

router = APIRouter(prefix="/api/admin", tags=["Admin lockers"], dependencies=[Depends(require_admin)])


def get_service(session: Annotated[Session, Depends(get_db)]) -> LockerManagementService:
    return LockerManagementService(LockerRepository(session))


Service = Annotated[LockerManagementService, Depends(get_service)]


@router.get("/lockers", response_model=list[AdminLockerOut])
def list_lockers(service: Service):
    return [_locker_out(overview) for overview in service.get_overview()]


@router.patch(
    "/compartments/{compartment_id}/status", response_model=CompartmentStatusOut, response_model_exclude_none=True
)
def change_compartment_status(compartment_id: UUID, body: CompartmentStatusIn, service: Service):
    change = service.change_compartment_status(compartment_id, CompartmentStatus(body.status))
    return CompartmentStatusOut(compartment_id=change.target_id, status=change.status, warning=change.warning)


@router.patch("/lockers/{locker_id}", response_model=LockerStatusOut, response_model_exclude_none=True)
def change_locker_status(locker_id: UUID, body: LockerStatusIn, service: Service):
    change = service.change_locker_status(locker_id, body.operational_status)
    return LockerStatusOut(locker_id=change.target_id, operational_status=change.status, warning=change.warning)


def _locker_out(overview: LockerOverview) -> AdminLockerOut:
    locker = overview.locker
    return AdminLockerOut(
        locker_id=locker.locker_id,
        name=locker.name,
        address=locker.address,
        opening_hours=locker.opening_hours,
        operational_status=locker.operational_status,
        occupancy=OccupancyOut(**vars(overview.occupancy)),
        compartments=[
            AdminCompartmentOut(
                compartment_id=c.compartment_id, number=c.compartment_number, size=c.size_category, status=c.status
            )
            for c in locker.compartments
        ],
    )


_STATUS_CODES = {
    service_module.LockerNotFound: 404,
    service_module.CompartmentNotFound: 404,
    service_module.CompartmentStatusConflict: 409,
    service_module.InvalidCompartmentStatus: 400,
}


async def _locker_management_error(request: Request, exc: service_module.LockerManagementError) -> JSONResponse:
    return error_response(_STATUS_CODES[type(exc)], str(exc))


def register_admin_error_handler(app: FastAPI) -> None:
    app.add_exception_handler(service_module.LockerManagementError, _locker_management_error)
