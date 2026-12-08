"""Verify the device boundary without connecting real hardware or notification providers."""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import PICKUP_SESSION_AUDIENCE, TERMINAL_TOKEN_AUDIENCE, Settings
from app.db.models import Base, Compartment, Locker, Parcel, PickupCode, Role, User
from app.main import create_app
from app.security.pickup_codes import PickupSessionClaims, PickupSessionTokens
from app.security.terminal_auth import TERMINAL_CHALLENGE, TerminalTokenService
from app.security.tokens import TokenService
from app.services.hardware import ConsoleDoorGateway
from app.services.notification_service import NotificationService

PREFIX = "/api/terminal"
ORIGIN = "http://localhost:5173"


@pytest.fixture
def settings():
    return Settings(
        database_url="sqlite+pysqlite://",
        jwt_secret="test-only-terminal-key-" + "t" * 40,
        pickup_code_secret="test-only-pickup-key-" + "p" * 40,
    )


@pytest.fixture
def engine():
    db = create_engine("sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(db)
    yield db
    db.dispose()


@pytest.fixture
def client(settings, engine, monkeypatch):
    monkeypatch.setenv("PICKUP_NOTIFICATION_PROVIDER", "demo")
    with TestClient(create_app(settings, engine=engine)) as test_client:
        yield test_client


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(("method", "route"), [
    ("GET", "/lockers"),
    ("POST", "/deposit/unlock"),
    ("POST", "/deposit/confirm"),
    ("POST", "/pickup/verify"),
    ("POST", "/pickup/unlock"),
    ("POST", "/pickup/cancel"),
    ("POST", "/pickup/confirm"),
])
def test_terminal_route_requires_device_credential(client, method, route):
    station, parcel, compartment = (str(uuid4()) for _ in range(3))
    session = {"pickupSessionToken": "synthetic-session-token"}
    bodies = {
        "/deposit/unlock": {"lockerId": station, "parcelId": parcel},
        "/deposit/confirm": {"parcelId": parcel, "compartmentId": compartment,
                             "doorClosed": True, "parcelDetected": True},
        "/pickup/verify": {"lockerId": station, "pickupCode": "123456"},
        "/pickup/unlock": session | {"pickupCode": "123456"},
        "/pickup/cancel": session,
        "/pickup/confirm": session | {"parcelId": parcel, "compartmentId": compartment, "doorClosed": True},
    }
    response = client.request(method, PREFIX + route, json=bodies.get(route))
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == TERMINAL_CHALLENGE
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json()["error"] == "UNAUTHORIZED"


@pytest.mark.parametrize("changes", [
    pytest.param({"iss": "wrong-issuer"}, id="issuer"),
    pytest.param({"aud": "wrong-audience"}, id="audience"),
    pytest.param({"aud": [TERMINAL_TOKEN_AUDIENCE, "smart-locker-api"]}, id="multiple-audiences"),
    pytest.param({"typ": "wrong-type"}, id="token-type"),
    pytest.param({"sub": "not-a-station-uuid"}, id="locker-uuid"),
])
def test_terminal_rejects_invalid_claims(client, settings, changes):
    now = datetime.now(timezone.utc)
    claims = {
        "iss": settings.jwt_issuer, "aud": TERMINAL_TOKEN_AUDIENCE, "typ": "terminal",
        "sub": str(uuid4()), "iat": now, "exp": now + timedelta(minutes=5),
    }
    token = jwt.encode(claims | changes, settings.jwt_secret.get_secret_value(), algorithm="HS256")
    response = client.get(PREFIX + "/lockers", headers=bearer(token))
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == TERMINAL_CHALLENGE


def test_terminal_rejects_bad_credentials_and_keeps_challenge_readable(client, settings):
    tokens = TerminalTokenService(settings)
    locker = uuid4()
    valid = tokens.issue(locker)
    signing_input, signature = valid.rsplit(".", 1)
    replacement = "B" if signature[0] == "A" else "A"
    different_key = settings.model_copy(update={"jwt_secret": SecretStr("x" * 40)})
    expired = tokens.issue(locker, now=datetime.now(timezone.utc) - timedelta(days=731))
    for authorization in (
        f"Basic {valid}",
        "Bearer malformed",
        f"Bearer {signing_input}.{replacement}{signature[1:]}",
        f"Bearer {TerminalTokenService(different_key).issue(locker)}",
        f"Bearer {expired}",
    ):
        response = client.get(PREFIX + "/lockers", headers={"Authorization": authorization, "Origin": ORIGIN})
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == TERMINAL_CHALLENGE
        assert "www-authenticate" in response.headers["Access-Control-Expose-Headers"].lower()
        assert authorization not in response.text


@pytest.mark.parametrize("audience", [TERMINAL_TOKEN_AUDIENCE, PICKUP_SESSION_AUDIENCE])
def test_staff_audience_cannot_collide_with_terminal_or_session(audience, settings):
    with pytest.raises(ValidationError, match="JWT_AUDIENCE is reserved"):
        Settings(database_url=settings.database_url, jwt_secret=settings.jwt_secret, jwt_audience=audience)


def test_staff_device_and_pickup_session_credentials_are_distinct(client, settings):
    locker = uuid4()
    staff = TokenService(settings).issue(uuid4(), Role.COURIER)
    pickup = PickupSessionTokens(settings).issue(PickupSessionClaims(uuid4(), uuid4(), uuid4(), locker))
    device = TerminalTokenService(settings).issue(locker)
    for token in (staff, pickup):
        response = client.get(PREFIX + "/lockers", headers=bearer(token))
        assert response.status_code == 401 and response.headers["WWW-Authenticate"] == TERMINAL_CHALLENGE
    for path in ("/api/lockers", "/api/admin/lockers"):
        response = client.get(path, headers=bearer(device))
        assert response.status_code == 401 and response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize("send_station_header", [False, True], ids=["header-omitted", "header-matches"])
def test_only_the_station_holding_the_parcel_can_deposit(
    client, settings, engine, monkeypatch, send_station_header
):
    door, notification = Mock(), AsyncMock()
    monkeypatch.setattr(ConsoleDoorGateway, "unlock_compartment", door)
    monkeypatch.setattr(NotificationService, "handle_parcel_deposited", notification)
    station_a, station_b, compartment_a, compartment_b, parcel, courier = (uuid4() for _ in range(6))
    with Session(engine) as db:
        db.add_all([
            Locker(locker_id=station_a, name="Belval", address="A", gps_location="49.5, 5.9", opening_hours="24/7"),
            Locker(locker_id=station_b, name="Kirchberg", address="B", gps_location="49.6, 6.1", opening_hours="24/7"),
            User(user_id=courier, name="Test courier", email="courier@example.test", password_hash="fixture",
                 role="COURIER"),
        ])
        db.flush()
        db.add_all([
            Compartment(compartment_id=compartment_a, locker_id=station_a, compartment_number=1,
                        size_category="MEDIUM", status="AVAILABLE"),
            Compartment(compartment_id=compartment_b, locker_id=station_b, compartment_number=1,
                        size_category="MEDIUM", status="RESERVED"),
        ])
        db.flush()
        db.add(Parcel(parcel_id=parcel, tracking_number="TEST-TERMINAL", size_category="MEDIUM",
                      compartment_id=compartment_b, registered_by_courier_id=courier,
                      recipient_contact="recipient@example.test", status="ASSIGNED"))
        db.commit()

    tokens = TerminalTokenService(settings)
    headers_a = bearer(tokens.issue(station_a))
    headers_b = bearer(tokens.issue(station_b))
    if send_station_header:
        headers_b["X-Locker-Id"] = str(station_b).upper()
    mismatched_header = headers_b | {"X-Locker-Id": str(station_a)}
    unlock = PREFIX + "/deposit/unlock"
    confirm = PREFIX + "/deposit/confirm"
    unlock_body = {"lockerId": str(station_b), "parcelId": str(parcel)}
    confirm_body = {"parcelId": str(parcel), "compartmentId": str(compartment_b),
                    "doorClosed": True, "parcelDetected": True}

    assert client.post(unlock, json=unlock_body).status_code == 401
    assert client.post(confirm, json=confirm_body, headers={"X-Locker-Id": str(station_b)}).status_code == 401
    assert client.post(unlock, json=unlock_body, headers=headers_a).status_code == 403
    assert client.post(unlock, json=unlock_body | {"lockerId": str(station_a)}, headers=headers_a).status_code == 403
    assert client.post(unlock, json=unlock_body | {"lockerId": str(station_a)}, headers=headers_b).status_code == 403
    assert client.post(unlock, json=unlock_body, headers=mismatched_header).status_code == 403
    assert client.post(confirm, json=confirm_body, headers=headers_a | {"X-Locker-Id": str(station_b)}).status_code == 403
    assert client.post(confirm, json=confirm_body, headers=headers_a).status_code == 403
    assert client.post(confirm, json=confirm_body, headers=mismatched_header).status_code == 403
    assert client.post(confirm, json=confirm_body | {"compartmentId": str(compartment_a)},
                       headers=headers_a).status_code == 403
    door.assert_not_called()
    notification.assert_not_called()
    with Session(engine) as db:
        assert db.get(Parcel, parcel).status == "ASSIGNED"
        assert db.get(Compartment, compartment_a).status == "AVAILABLE"
        assert db.get(Compartment, compartment_b).status == "RESERVED"
        assert db.scalar(select(PickupCode)) is None

    assert client.post(unlock, json=unlock_body | {"lockerId": str(station_b).upper()},
                       headers=headers_b).status_code == 200
    door.assert_called_once_with(locker_id=str(station_b), compartment_id=str(compartment_b))
    deposited = client.post(confirm, json=confirm_body, headers=headers_b)
    assert deposited.status_code == 200 and deposited.json()["notificationTriggered"] is True
    repeated = client.post(confirm, json=confirm_body, headers=headers_b | {"X-Locker-Id": str(station_b).upper()})
    assert repeated.status_code == 200 and repeated.json()["notificationTriggered"] is False
    notification.assert_awaited_once()
    with Session(engine) as db:
        assert db.get(Parcel, parcel).status == "READY_FOR_PICKUP"
        assert db.get(Compartment, compartment_b).status == "OCCUPIED"
        assert db.scalars(select(PickupCode.parcel_id)).all() == [parcel]
