from collections.abc import Iterator
from contextlib import asynccontextmanager
from secrets import token_urlsafe
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.controllers import (
    admin_locker_controller,
    assignment_controller,
    parcel_http_errors,
    registration_controller,
)
from app.controllers.auth_controller import router as auth_router
from app.controllers.deposit_controller import DepositController
from app.controllers.pickup_controller import router as pickup_router
from app.db.models import Compartment, Locker, Parcel, PickupCode
from app.db.session import make_engine
from app.errors import register_error_handlers
from app.repositories.deposit_repository import SQLAlchemyDepositRepository
from app.repositories.locker_repository import LockerRepository
from app.schemas.deposit import TerminalContext
from app.security.passwords import hash_password
from app.security.pickup_codes import PickupCodeHasher, PickupCodeIssuer, PickupSessionTokens
from app.security.terminal_auth import TerminalTokenService
from app.security.tokens import TokenService
from app.services.deposit_service import DepositService
from app.services.hardware import ConsoleDoorGateway
from app.services.notification_provider import pickup_notification_gateway_from_env
from app.services.notification_service import NotificationService


def create_app(settings: Settings | None = None, *, engine: Engine | None = None) -> FastAPI:
    settings = settings or get_settings()
    owns_engine = engine is None
    engine = engine if engine is not None else make_engine(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        if owns_engine:
            engine.dispose()

    app = FastAPI(title='Smart Parcel Locker MVP', lifespan=lifespan)
    app.state.session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    app.state.tokens = TokenService(settings)
    # Namespace of the hashed parcel IDs (FR_03). Without PARCEL_ID_NAMESPACE a random one is used.
    app.state.parcel_id_namespace = settings.parcel_id_namespace or uuid4()
    app.state.dummy_hash = hash_password(token_urlsafe(32))
    # Without PICKUP_CODE_SECRET the pickup/deposit routes answer 503 instead of
    # silently hashing with a key that the other slice does not share.
    app.state.pickup_codes = (
        PickupCodeHasher(settings.pickup_code_secret)
        if settings.pickup_code_secret is not None
        else None
    )
    app.state.pickup_sessions = PickupSessionTokens(settings)
    app.state.terminal_tokens = TerminalTokenService(settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=['GET', 'POST', 'PATCH', 'DELETE', 'OPTIONS'],
        allow_headers=['Authorization', 'Content-Type', 'X-Locker-Id'],
        allow_credentials=False,
    )
    register_error_handlers(app)
    parcel_http_errors.register_parcel_error_handler(app)
    admin_locker_controller.register_admin_error_handler(app)

    notification_service = NotificationService(pickup_notification_gateway_from_env())

    def get_db_session(request: Request) -> Iterator[Session]:
        with request.app.state.session_factory() as session:
            yield session

    def get_deposit_service(
        request: Request,
        session: Session = Depends(get_db_session),
    ) -> DepositService:
        if settings.pickup_code_secret is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail='PICKUP_CODE_SECRET is not configured',
            )
        issuer = PickupCodeIssuer(settings.pickup_code_secret)
        locker_repo = LockerRepository(session)
        deposit_repo = SQLAlchemyDepositRepository(
            locker_repo,
            parcel_model=Parcel,
            compartment_model=Compartment,
            locker_model=Locker,
            pickup_code_model=PickupCode,
        )
        return DepositService(deposit_repo, issuer, ConsoleDoorGateway())

    async def require_locker_terminal(request: Request) -> TerminalContext:
        header_locker = request.headers.get('X-Locker-Id')
        if header_locker:
            return TerminalContext(locker_id=header_locker)
        body = await request.json()
        locker_id = body.get('lockerId')
        if not locker_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='Missing lockerId',
            )
        return TerminalContext(locker_id=str(locker_id))

    def get_notification_service() -> NotificationService:
        return notification_service

    app.include_router(registration_controller.router)
    app.include_router(assignment_controller.router)
    app.include_router(auth_router)
    app.include_router(pickup_router)
    app.include_router(admin_locker_controller.router)
    app.include_router(
        DepositController(
            get_deposit_service,
            require_locker_terminal,
            get_notification_service,
        ).router
    )
    return app