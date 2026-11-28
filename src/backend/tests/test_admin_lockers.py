"""UC5 administrator locker monitoring and management: FR_05, FR_09, FR_10, NFR_04; Schemas-Endpoints §2.6."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.db.models import Base, Compartment, CompartmentStatus, Locker, Parcel, Role, User
from app.main import create_app
from app.repositories.locker_repository import LockerRepository
from app.services.locker_management_service import (
    CompartmentStatusConflict,
    InvalidCompartmentStatus,
    LockerManagementService,
)

SECRET = "test-only-admin-" + "a" * 40
ADMIN_ID, COURIER_ID = uuid4(), uuid4()


@pytest.fixture
def engine():
    engine = create_engine("sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def enforce_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([
            User(user_id=ADMIN_ID, name="Admin", email="admin@example.test", password_hash="-", role="ADMIN"),
            User(user_id=COURIER_ID, name="Courier", email="courier@example.test", password_hash="-", role="COURIER"),
        ])
        session.commit()
    yield engine
    engine.dispose()


@pytest.fixture
def client(engine):
    app = create_app(Settings(database_url="sqlite+pysqlite://", jwt_secret=SECRET), engine=engine)
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer " + app.state.tokens.issue(ADMIN_ID, Role.ADMIN)
        client.courier_token = app.state.tokens.issue(COURIER_ID, Role.COURIER)
        yield client


def add_locker(engine, *statuses, name="Belval", sizes=None, locker_status="ONLINE"):
    """Adds a locker with one compartment per status. Returns (locker id, [compartment ids])."""
    sizes = sizes or ["SMALL"] * len(statuses)
    with Session(engine) as session:
        locker = Locker(name=name, address="1 Avenue du Swing", gps_location="49.5,5.95", opening_hours="24/7",
                        operational_status=locker_status)
        locker.compartments = [
            Compartment(compartment_number=n, size_category=size, status=status)
            for n, (status, size) in enumerate(zip(statuses, sizes, strict=True), start=1)
        ]
        session.add(locker)
        session.commit()
        return locker.locker_id, [c.compartment_id for c in locker.compartments]


def add_parcel(engine, compartment_id, status):
    with Session(engine) as session:
        session.add(Parcel(parcel_id=uuid4(), tracking_number=str(uuid4()), size_category="SMALL", status=status,
                           compartment_id=compartment_id, registered_by_courier_id=COURIER_ID,
                           recipient_contact="+352621000000"))
        session.commit()


def stored(engine, compartment_id) -> Compartment:
    with Session(engine) as session:
        return session.get(Compartment, compartment_id)


def patch(client, compartment_id, status, **kwargs):
    return client.patch(f"/api/admin/compartments/{compartment_id}/status", json={"status": status}, **kwargs)


def assert_error(response, status, error):
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"timestamp", "status", "error", "message"}
    assert (body["status"], body["error"]) == (status, error)


# Access (FR_05, NFR_01)

ROUTES = [
    ("GET", "/api/admin/lockers", None),
    ("PATCH", f"/api/admin/compartments/{uuid4()}/status", {"status": "MAINTENANCE"}),
    ("PATCH", f"/api/admin/lockers/{uuid4()}", {"operationalStatus": "OFFLINE"}),
]


@pytest.mark.parametrize(("method", "path", "body"), ROUTES, ids=["overview", "compartment", "locker"])
def test_every_route_needs_an_admin(client, method, path, body):
    assert_error(client.request(method, path, json=body, headers={"Authorization": ""}), 401, "UNAUTHORIZED")
    courier = {"Authorization": f"Bearer {client.courier_token}"}
    assert_error(client.request(method, path, json=body, headers=courier), 403, "FORBIDDEN")


def test_forged_admin_token_is_refused(client):
    now = datetime.now(UTC)
    forged = jwt.encode({"sub": str(ADMIN_ID), "role": "ADMIN", "iss": "smart-locker-auth", "aud": "smart-locker-api",
                         "iat": now, "exp": now + timedelta(minutes=5)}, "another-secret-" + "b" * 40)
    response = client.get("/api/admin/lockers", headers={"Authorization": f"Bearer {forged}"})
    assert_error(response, 401, "UNAUTHORIZED")


# Monitoring (FR_09)

def test_overview(client, engine):
    locker_id, ids = add_locker(engine, "AVAILABLE", "RESERVED", "OCCUPIED", "MAINTENANCE", "AVAILABLE",
                                sizes=["SMALL", "MEDIUM", "LARGE", "SMALL", "LARGE"])
    add_locker(engine, name="Empty", locker_status="OFFLINE")
    response = client.get("/api/admin/lockers")
    assert response.status_code == 200
    belval, empty = response.json()
    assert belval["lockerId"] == str(locker_id)
    assert (belval["address"], belval["openingHours"]) == ("1 Avenue du Swing", "24/7")
    assert belval["occupancy"] == {
        "total": 5, "available": 2, "reserved": 1, "occupied": 1, "maintenance": 1,
        "occupancyRate": 40.0, "availableBySize": {"SMALL": 1, "MEDIUM": 0, "LARGE": 1},
    }
    assert belval["compartments"][0] == {
        "compartmentId": str(ids[0]), "number": 1, "size": "SMALL", "status": "AVAILABLE"}
    assert [c["number"] for c in belval["compartments"]] == [1, 2, 3, 4, 5]
    assert empty["operationalStatus"] == "OFFLINE"
    assert empty["occupancy"]["occupancyRate"] == 0


def test_overview_without_lockers(client):
    assert client.get("/api/admin/lockers").json() == []


def test_overview_query_count_does_not_grow_with_lockers(client, engine):
    for n in range(5):
        add_locker(engine, "AVAILABLE", name=str(n))
    queries = []
    event.listen(engine, "before_cursor_execute", lambda *args: queries.append(args[2]))
    client.get("/api/admin/lockers")
    # Two data queries (lockers, then their compartments), plus the token's user lookup if any.
    assert len([q for q in queries if "compartments" in q or "FROM lockers" in q]) == 2


# Compartment status (FR_10)

def test_block_and_restore(client, engine):
    _, [cid] = add_locker(engine, "AVAILABLE")
    for version, status in enumerate(["MAINTENANCE", "AVAILABLE"], start=1):
        response = patch(client, cid, status)
        assert response.status_code == 200
        assert response.json() == {"compartmentId": str(cid), "status": status}
        assert (stored(engine, cid).status, stored(engine, cid).version) == (status, version)


def test_repeating_a_status_changes_nothing(client, engine):
    _, [cid] = add_locker(engine, "MAINTENANCE")
    assert patch(client, cid, "MAINTENANCE").status_code == 200
    assert stored(engine, cid).version == 0


@pytest.mark.parametrize(("current", "parcel"), [
    ("RESERVED", "ASSIGNED"), ("OCCUPIED", "READY_FOR_PICKUP"), ("OCCUPIED", "EXPIRED"),
    ("MAINTENANCE", "READY_FOR_PICKUP"),
])
def test_cannot_free_a_compartment_with_an_active_parcel(client, engine, current, parcel):
    _, [cid] = add_locker(engine, current)
    add_parcel(engine, cid, parcel)
    assert_error(patch(client, cid, "AVAILABLE"), 409, "CONFLICT")
    assert stored(engine, cid).status == current


def test_can_free_a_compartment_once_the_parcel_is_collected(client, engine):
    _, [cid] = add_locker(engine, "OCCUPIED")
    add_parcel(engine, cid, "COLLECTED")
    assert patch(client, cid, "AVAILABLE").status_code == 200


def test_maintenance_with_a_parcel_inside_warns_but_succeeds(client, engine):
    _, [cid] = add_locker(engine, "OCCUPIED")
    add_parcel(engine, cid, "READY_FOR_PICKUP")
    response = patch(client, cid, "MAINTENANCE")
    assert response.status_code == 200
    assert "active parcel" in response.json()["warning"]
    assert stored(engine, cid).status == "MAINTENANCE"


@pytest.mark.parametrize("status", ["OCCUPIED", "RESERVED", "BROKEN", None])
def test_invalid_compartment_status(client, engine, status):
    _, [cid] = add_locker(engine, "AVAILABLE")
    assert_error(patch(client, cid, status), 400, "BAD_REQUEST")


def test_unknown_or_malformed_compartment(client):
    assert_error(patch(client, uuid4(), "MAINTENANCE"), 404, "NOT_FOUND")
    assert_error(patch(client, "not-a-uuid", "MAINTENANCE"), 400, "BAD_REQUEST")


def test_service_itself_rejects_parcel_driven_statuses(engine):
    with Session(engine) as session, pytest.raises(InvalidCompartmentStatus):
        LockerManagementService(LockerRepository(session)).change_compartment_status(
            uuid4(), CompartmentStatus.OCCUPIED)


# Locker status (FR_10)

@pytest.mark.parametrize("status", ["OFFLINE", "MAINTENANCE", "ONLINE"])
def test_change_locker_status(client, engine, status):
    locker_id, [cid] = add_locker(engine, "MAINTENANCE")
    response = client.patch(f"/api/admin/lockers/{locker_id}", json={"operationalStatus": status})
    assert response.status_code == 200
    assert response.json() == {"lockerId": str(locker_id), "operationalStatus": status}
    with Session(engine) as session:
        assert session.get(Locker, locker_id).operational_status == status
    assert stored(engine, cid).status == "MAINTENANCE"


def test_locker_with_parcels_warns(client, engine):
    locker_id, [cid] = add_locker(engine, "OCCUPIED")
    add_parcel(engine, cid, "READY_FOR_PICKUP")
    response = client.patch(f"/api/admin/lockers/{locker_id}", json={"operationalStatus": "OFFLINE"})
    assert "1 active parcel" in response.json()["warning"]


def test_unknown_locker_and_invalid_status(client):
    path = f"/api/admin/lockers/{uuid4()}"
    assert_error(client.patch(path, json={"operationalStatus": "OFFLINE"}), 404, "NOT_FOUND")
    assert_error(client.patch(path, json={"operationalStatus": "BROKEN"}), 400, "BAD_REQUEST")


def test_offline_locker_blocks_new_assignments(client, engine):
    locker_id, [cid] = add_locker(engine, "AVAILABLE")
    client.patch(f"/api/admin/lockers/{locker_id}", json={"operationalStatus": "OFFLINE"})
    with Session(engine) as session:
        assert not LockerRepository(session).reserve_compartment(locker_id, cid)


# Concurrency (NFR_04)

def test_lost_update_is_refused(engine):
    _, [cid] = add_locker(engine, "AVAILABLE")

    class RacingRepository(LockerRepository):
        def has_active_parcel(self, compartment_id):
            # A courier reserves the compartment between the administrator's read and write.
            with Session(engine) as other:
                compartment = other.get(Compartment, compartment_id)
                compartment.status, compartment.version = "RESERVED", compartment.version + 1
                other.commit()
            return False

    with Session(engine) as session, pytest.raises(CompartmentStatusConflict):
        LockerManagementService(RacingRepository(session)).change_compartment_status(
            cid, CompartmentStatus.MAINTENANCE)
    assert stored(engine, cid).status == "RESERVED"


def test_postgresql_rows_are_locked():
    class CapturingSession:
        def scalar(self, statement):
            self.sql = str(statement.compile(dialect=postgresql.dialect()))

    session = CapturingSession()
    repository = LockerRepository(session)
    repository.get_compartment_for_update(uuid4())
    assert "FOR UPDATE" in session.sql
    repository.get_locker_for_update(uuid4())
    assert "FOR UPDATE" in session.sql


# Compartment changes used by deposit (UC3) and pickup (UC4)

def test_deposit_then_pickup(engine):
    _, [cid] = add_locker(engine, "RESERVED")
    with Session(engine) as session:
        repository = LockerRepository(session)
        assert repository.occupy_compartment(cid)
        assert repository.release_compartment(cid)
        session.commit()
    assert stored(engine, cid).status == "AVAILABLE"


def test_maintenance_survives_deposit_and_pickup(engine):
    _, [cid] = add_locker(engine, "MAINTENANCE")
    with Session(engine) as session:
        repository = LockerRepository(session)
        assert not repository.occupy_compartment(cid)
        assert not repository.release_compartment(cid)
    assert stored(engine, cid).status == "MAINTENANCE"
