"""Requirement oracles for UC4 guest pickup: FR_01, FR_08, NFR_02, NFR_03; Schemas-Endpoints §2.5."""
import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.config import Settings
from app.db.models import Base, Compartment, Locker, Parcel, PickupCode, TerminalLockout, User
from app.main import create_app
from app.repositories.pickup_repository import PickupRepository
from app.security.pickup_codes import PickupCodeHasher, PickupSessionClaims, PickupSessionTokens
from app.security.terminal_auth import TerminalTokenService
from app.services import pickup_service
from app.services.hardware import ConsoleDoorGateway

SECRET = 'test-only-' + 'p' * 40
PICKUP_SECRET = 'test-only-pickup-' + 'k' * 40
CODE = '482910'
OTHER_CODE = '111111'


@pytest.fixture
def settings():
    return Settings(database_url='sqlite+pysqlite://', jwt_secret=SECRET, pickup_code_secret=PICKUP_SECRET)


@pytest.fixture
def engine():
    engine = create_engine('sqlite+pysqlite://', poolclass=StaticPool,
                           connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def world(engine, settings):
    """One locker with a parcel READY_FOR_PICKUP in compartment #4, plus a second locker."""
    hasher = PickupCodeHasher(settings.pickup_code_secret)
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        courier = User(name='Courier', email='c@example.test', password_hash='x', role='COURIER')
        locker = Locker(name='Belval', address='a', gps_location='49,6', opening_hours='24/7')
        other_locker = Locker(name='Kirchberg', address='b', gps_location='49,6', opening_hours='24/7')
        db.add_all([courier, locker, other_locker]); db.flush()
        comp = Compartment(locker_id=locker.locker_id, compartment_number=4, size_category='MEDIUM', status='OCCUPIED')
        db.add(comp); db.flush()
        parcel = Parcel(parcel_id=uuid4(), tracking_number='LU-1', size_category='MEDIUM', status='READY_FOR_PICKUP',
                        preferred_locker_id=locker.locker_id, compartment_id=comp.compartment_id,
                        registered_by_courier_id=courier.user_id, recipient_contact='r@example.test',
                        deposited_at=now, pickup_deadline=now + timedelta(days=7))
        db.add(parcel); db.flush()
        db.add(PickupCode(parcel_id=parcel.parcel_id, code_hash=hasher.hash(CODE), failed_attempts=0,
                          expires_at=now + timedelta(days=7)))
        db.commit()
        return {'locker': locker.locker_id, 'other_locker': other_locker.locker_id,
                'compartment': comp.compartment_id, 'parcel': parcel.parcel_id}


@pytest.fixture
def client(engine, settings, world):
    confirm.default_locker = str(world['locker'])
    with TestClient(create_app(settings, engine=engine)) as c:
        yield c


def terminal_header(locker, settings=None):
    settings = settings or Settings(database_url='sqlite+pysqlite://', jwt_secret=SECRET)
    return {'Authorization': f'Bearer {TerminalTokenService(settings).issue(locker)}'}


def verify(client, locker, code=CODE, terminal=None):
    return client.post('/api/terminal/pickup/verify', json={'lockerId': str(locker), 'pickupCode': code},
                       headers=terminal_header(terminal or locker))


def confirm(client, body, terminal=None):
    terminal = terminal or UUID(confirm.default_locker)
    return client.post('/api/terminal/pickup/confirm', json=body, headers=terminal_header(terminal))


def confirm_body(world, token, **kw):
    return {'parcelId': str(world['parcel']), 'compartmentId': str(world['compartment']),
            'doorClosed': True, 'pickupSessionToken': token} | kw


def load(engine, model, key):
    with Session(engine) as db:
        return db.get(model, key)


def test_full_pickup_flow(client, engine, world):
    r = verify(client, world['locker'])
    assert r.status_code == 200 and r.headers['cache-control'] == 'no-store'
    body = r.json()
    assert body['parcelId'] == str(world['parcel']) and body['compartmentId'] == str(world['compartment'])
    assert body['compartmentNumber'] == 4 and body['doorCommand'] == 'UNLOCK' and body['pickupSessionToken']

    r = confirm(client, confirm_body(world, body['pickupSessionToken']))
    assert r.status_code == 200
    assert r.json() == {'parcelId': str(world['parcel']), 'status': 'COLLECTED', 'compartmentStatus': 'AVAILABLE'}
    parcel = load(engine, Parcel, world['parcel'])
    assert parcel.status == 'COLLECTED' and parcel.collected_at is not None
    comp = load(engine, Compartment, world['compartment'])
    assert comp.status == 'AVAILABLE' and comp.version == 1
    with Session(engine) as db:
        assert db.scalar(select(PickupCode)).used_at is not None

    # Single-use: the same PIN no longer opens anything.
    assert verify(client, world['locker']).status_code == 401


@pytest.mark.parametrize('send_station_header', [False, True], ids=['header-omitted', 'header-matches'])
def test_pickup_accepts_optional_locker_header(client, world, send_station_header):
    headers = terminal_header(world['locker'])
    if send_station_header:
        headers['X-Locker-Id'] = str(world['locker']).upper()
    mismatched_header = headers | {'X-Locker-Id': str(world['other_locker'])}

    def post(action, payload, expected_status):
        path = f'/api/terminal/pickup/{action}'
        assert client.post(path, json=payload, headers=mismatched_header).status_code == 403
        response = client.post(path, json=payload, headers=headers)
        assert response.status_code == expected_status
        return response

    request = {'lockerId': str(world['locker']), 'pickupCode': CODE}
    token = post('verify', request, 200).json()['pickupSessionToken']
    post('unlock', {'pickupSessionToken': token, 'pickupCode': CODE}, 200)
    post('cancel', {'pickupSessionToken': token}, 204)
    token = post('verify', request, 200).json()['pickupSessionToken']
    post('confirm', confirm_body(world, token), 200)


def test_only_a_valid_code_unlocks_the_compartment(client, world, caplog):
    with caplog.at_level(logging.INFO, logger='app.services.hardware'):
        assert verify(client, world['locker'], code='000000').status_code == 401
        assert 'UNLOCK' not in caplog.text
        assert verify(client, world['locker']).status_code == 200
    assert f"UNLOCK locker={world['locker']} compartment={world['compartment']}" in caplog.text


class BrokenDoor:
    def unlock_compartment(self, *, locker_id, compartment_id):
        raise OSError('door controller offline')


def use_broken_door(client):
    from fastapi import Request, Depends
    from app.db.session import get_db
    from app.controllers.pickup_controller import get_pickup_service

    def service(request: Request, db: Session = Depends(get_db)):
        return pickup_service.PickupService(PickupRepository(db), request.app.state.pickup_codes,
                                            request.app.state.pickup_sessions, BrokenDoor())
    client.app.dependency_overrides[get_pickup_service] = service


def test_code_stays_valid_when_the_door_cannot_be_unlocked(client, world):
    use_broken_door(client)
    r = verify(client, world['locker'])
    assert r.status_code == 503 and r.headers['cache-control'] == 'no-store'
    client.app.dependency_overrides.clear()
    assert verify(client, world['locker']).status_code == 200


def test_failed_attempts_are_reset_before_the_door_is_unlocked(client, engine, world):
    assert verify(client, world['locker'], OTHER_CODE).status_code == 401
    use_broken_door(client)
    assert verify(client, world['locker']).status_code == 503
    assert load(engine, TerminalLockout, world['locker']).failed_attempts == 0


def test_code_is_valid_only_at_its_own_station(client, world):
    r = verify(client, world['other_locker'])
    assert r.status_code == 401 and r.json()['remainingAttempts'] == 4


def test_wrong_code_reports_remaining_attempts_in_error_envelope(client, world):
    r = verify(client, world['locker'], OTHER_CODE)
    assert r.status_code == 401
    b = r.json()
    assert {'timestamp', 'status', 'error', 'message', 'remainingAttempts'} <= set(b)
    assert b['status'] == 401 and b['remainingAttempts'] == 4


def test_five_failures_lock_terminal_even_for_correct_code(client, world):
    remaining = [verify(client, world['locker'], OTHER_CODE).json().get('remainingAttempts') for _ in range(4)]
    assert remaining == [4, 3, 2, 1]
    r = verify(client, world['locker'], OTHER_CODE)
    assert r.status_code == 423 and r.json()['retryAfterSeconds'] == 900 and r.headers['retry-after'] == '900'
    r = verify(client, world['locker'], CODE)
    assert r.status_code == 423 and 0 < r.json()['retryAfterSeconds'] <= 900
    # Lockout is per terminal: other stations keep working (NFR_07).
    assert verify(client, world['other_locker'], OTHER_CODE).json()['remainingAttempts'] == 4


def test_success_resets_failure_counter(client, engine, world):
    for _ in range(4):
        verify(client, world['locker'], OTHER_CODE)
    assert verify(client, world['locker']).status_code == 200
    assert load(engine, TerminalLockout, world['locker']).failed_attempts == 0
    assert verify(client, world['locker'], OTHER_CODE).json()['remainingAttempts'] == 4


def use_clock(client, clock):
    from fastapi import Request, Depends
    from app.db.session import get_db
    from app.controllers.pickup_controller import get_pickup_service

    def service(request: Request, db: Session = Depends(get_db)):
        return pickup_service.PickupService(PickupRepository(db), request.app.state.pickup_codes,
                                            request.app.state.pickup_sessions, ConsoleDoorGateway(), clock=clock)
    client.app.dependency_overrides[get_pickup_service] = service


def test_lockout_expires_after_15_minutes(client, world):
    start = datetime.now(timezone.utc)
    now = {'t': start}
    use_clock(client, lambda: now['t'])
    for _ in range(5):
        verify(client, world['locker'], OTHER_CODE)
    now['t'] = start + timedelta(minutes=14)
    assert verify(client, world['locker']).status_code == 423
    now['t'] = start + timedelta(minutes=15, seconds=1)
    assert verify(client, world['locker']).status_code == 200


def test_failures_far_apart_are_not_consecutive(client, world):
    start = datetime.now(timezone.utc)
    now = {'t': start}
    use_clock(client, lambda: now['t'])
    for _ in range(4):
        verify(client, world['locker'], OTHER_CODE)
    now['t'] = start + timedelta(minutes=20)
    assert verify(client, world['locker'], OTHER_CODE).json()['remainingAttempts'] == 4


def test_expired_code_is_rejected(client, engine, world):
    with Session(engine) as db:
        code = db.scalar(select(PickupCode))
        code.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    assert verify(client, world['locker']).status_code == 401


@pytest.mark.parametrize('body', [
    {'lockerId': 'not-a-uuid', 'pickupCode': CODE},
    {'lockerId': str(uuid4()), 'pickupCode': '12345'},
    {'lockerId': str(uuid4()), 'pickupCode': 'abcdef'},
    {'lockerId': str(uuid4()), 'pickupCode': CODE, 'extra': 1},
])
def test_malformed_verify_is_400(client, world, body):
    r = client.post('/api/terminal/pickup/verify', json=body, headers=terminal_header(world['locker']))
    assert r.status_code == 400


def test_unknown_locker_is_404(client):
    assert verify(client, uuid4()).status_code == 404


def test_pickup_requires_terminal_credential(client, engine, world, settings):
    body = {'lockerId': str(world['locker']), 'pickupCode': CODE}
    assert client.post('/api/terminal/pickup/verify', json=body).status_code == 401
    bad = {'Authorization': 'Bearer not-a-token'}
    assert client.post('/api/terminal/pickup/verify', json=body, headers=bad).status_code == 401
    from app.security.tokens import TokenService
    from app.db.models import Role
    staff = {'Authorization': f'Bearer {TokenService(settings).issue(uuid4(), Role.ADMIN)}'}
    assert client.post('/api/terminal/pickup/verify', json=body, headers=staff).status_code == 401
    assert client.post('/api/terminal/pickup/confirm', json=confirm_body(world, 'test-session'),
                       headers=bad).status_code == 401
    assert sessions(engine) == []
    assert load(engine, TerminalLockout, world['locker']) is None


def test_terminal_cannot_act_for_another_locker(client, engine, world, monkeypatch):
    from unittest.mock import Mock

    door = Mock()
    monkeypatch.setattr(ConsoleDoorGateway, 'unlock_compartment', door)
    locker, other = world['locker'], world['other_locker']
    assert verify(client, locker, OTHER_CODE, terminal=other).status_code == 403
    assert verify(client, locker, terminal=other).status_code == 403
    assert load(engine, TerminalLockout, locker) is None
    assert sessions(engine) == []
    door.assert_not_called()

    token = verify(client, locker).json()['pickupSessionToken']
    door.assert_called_once()
    door.reset_mock()
    assert unlock(client, other, token).status_code == 403
    assert unlock(client, other, token, OTHER_CODE).status_code == 403
    assert cancel(client, other, token).status_code == 403
    assert confirm(client, confirm_body(world, token), terminal=other).status_code == 403
    door.assert_not_called()
    assert sessions(engine) == [('ACTIVE', 1)]
    assert load(engine, TerminalLockout, locker).failed_attempts == 0
    assert load(engine, TerminalLockout, other) is None
    assert load(engine, Parcel, world['parcel']).status == 'READY_FOR_PICKUP'
    assert load(engine, Compartment, world['compartment']).status == 'OCCUPIED'
    with Session(engine) as db:
        assert db.scalar(select(PickupCode)).used_at is None
    assert confirm(client, confirm_body(world, token)).status_code == 200


def test_pickup_unavailable_without_shared_secret(engine, world):
    app = create_app(Settings(database_url='sqlite+pysqlite://', jwt_secret=SECRET), engine=engine)
    with TestClient(app) as c:
        r = verify(c, world['locker'])
    assert r.status_code == 503 and 'PICKUP_CODE_SECRET' in r.json()['message']


def test_hash_matches_deposit_uc3_format(settings):
    import hashlib, hmac
    expected = hmac.new(PICKUP_SECRET.encode('utf-8'), CODE.encode('ascii'), hashlib.sha256).hexdigest()
    assert PickupCodeHasher(settings.pickup_code_secret).hash(CODE) == expected


def test_collected_pin_can_be_issued_again(client, engine, world, settings):
    token = verify(client, world['locker']).json()['pickupSessionToken']
    assert confirm(client, confirm_body(world, token)).status_code == 200
    with Session(engine) as db:
        assert db.scalar(select(PickupCode)).code_hash.startswith('retired:')
        courier_id = db.scalar(select(User.user_id))
        parcel = Parcel(parcel_id=uuid4(), tracking_number='LU-2', size_category='MEDIUM',
                        status='READY_FOR_PICKUP', compartment_id=world['compartment'],
                        registered_by_courier_id=courier_id, recipient_contact='r2@example.test')
        db.add(parcel); db.flush()
        # Same PIN as the collected parcel: allowed by uq_pickup_codes_code_hash once retired.
        db.add(PickupCode(parcel_id=parcel.parcel_id, code_hash=PickupCodeHasher(settings.pickup_code_secret).hash(CODE),
                          failed_attempts=0, expires_at=datetime.now(timezone.utc) + timedelta(days=7)))
        db.get(Compartment, world['compartment']).status = 'OCCUPIED'
        db.commit()
        new_parcel = parcel.parcel_id
    assert verify(client, world['locker']).json()['parcelId'] == str(new_parcel)


def test_confirm_requires_valid_session(client, world, settings):
    assert confirm(client, confirm_body(world, 'forged')).status_code == 401
    other = PickupSessionTokens(Settings(database_url='sqlite+pysqlite://', jwt_secret='other-secret-' + 'z' * 40))
    forged = other.issue(PickupSessionClaims(uuid4(), world['parcel'], world['compartment'], world['locker']))
    assert confirm(client, confirm_body(world, forged)).status_code == 401
    expired = PickupSessionTokens(settings).issue(
        PickupSessionClaims(uuid4(), world['parcel'], world['compartment'], world['locker']),
        now=datetime.now(timezone.utc) - timedelta(hours=1))
    assert confirm(client, confirm_body(world, expired)).status_code == 401


def test_staff_jwt_is_not_a_pickup_session(client, world, settings):
    from app.security.tokens import TokenService
    from app.db.models import Role
    staff = TokenService(settings).issue(uuid4(), Role.ADMIN)
    assert confirm(client, confirm_body(world, staff)).status_code == 401


def test_session_is_bound_to_parcel_and_compartment(client, world):
    token = verify(client, world['locker']).json()['pickupSessionToken']
    assert confirm(client, confirm_body(world, token, parcelId=str(uuid4()))).status_code == 401
    assert confirm(client, confirm_body(world, token, compartmentId=str(uuid4()))).status_code == 401


@pytest.mark.parametrize('override,message', [({'doorClosed': False}, 'door is still open'),
                                              ({'parcelDetected': True}, 'still detected')])
def test_confirm_rejects_open_door_or_parcel_left(client, engine, world, override, message):
    token = verify(client, world['locker']).json()['pickupSessionToken']
    r = confirm(client, confirm_body(world, token, **override))
    assert r.status_code == 409 and message in r.json()['message']
    assert load(engine, Parcel, world['parcel']).status == 'READY_FOR_PICKUP'


def test_confirm_is_idempotent_on_retry(client, engine, world):
    token = verify(client, world['locker']).json()['pickupSessionToken']
    first = confirm(client, confirm_body(world, token))
    second = confirm(client, confirm_body(world, token))
    assert first.status_code == second.status_code == 200 and first.json() == second.json()
    assert load(engine, Compartment, world['compartment']).version == 1


def test_maintenance_compartment_is_not_released(client, engine, world):
    token = verify(client, world['locker']).json()['pickupSessionToken']
    with Session(engine) as db:
        db.get(Compartment, world['compartment']).status = 'MAINTENANCE'; db.commit()
    r = confirm(client, confirm_body(world, token))
    assert r.status_code == 200 and r.json()['compartmentStatus'] == 'MAINTENANCE'


def test_code_is_stored_only_as_hash(engine, world):
    with Session(engine) as db:
        assert CODE not in db.scalar(select(PickupCode)).code_hash


def test_pickup_code_is_never_echoed_in_validation_errors(client, world):
    r = client.post('/api/terminal/pickup/verify', json={'lockerId': 'bad', 'pickupCode': '999999'},
                    headers=terminal_header(world['locker']))
    assert '999999' not in r.text


# --- Explicit pickup session: retrying a failed unlock vs. starting a second pickup ---

def unlock(client, terminal, token, code=CODE):
    return client.post('/api/terminal/pickup/unlock', json={'pickupSessionToken': token, 'pickupCode': code},
                       headers=terminal_header(terminal))


def cancel(client, terminal, token):
    return client.post('/api/terminal/pickup/cancel', json={'pickupSessionToken': token},
                       headers=terminal_header(terminal))


def sessions(engine):
    from app.db.models import PickupSession
    with Session(engine) as db:
        return [(s.status, s.unlock_count) for s in db.scalars(select(PickupSession).order_by(PickupSession.started_at))]


def test_pin_cannot_start_a_second_pickup_while_one_is_in_progress(client, engine, world, caplog):
    with caplog.at_level(logging.INFO, logger='app.services.hardware'):
        assert verify(client, world['locker']).status_code == 200
        r = verify(client, world['locker'])
    assert r.status_code == 409 and 'already in progress' in r.json()['message']
    assert 590 <= r.json()['retryAfterSeconds'] <= 600 and r.headers['retry-after'] == str(r.json()['retryAfterSeconds'])
    assert r.headers['cache-control'] == 'no-store' and 'pickupSessionToken' not in r.json()
    assert caplog.text.count('UNLOCK') == 1
    assert sessions(engine) == [('ACTIVE', 1)]
    # A correct PIN is not a guess: it does not count towards the lockout.
    assert load(engine, TerminalLockout, world['locker']).failed_attempts == 0


def test_retry_reopens_the_door_for_the_same_session(client, engine, world, caplog):
    token = verify(client, world['locker']).json()['pickupSessionToken']
    with caplog.at_level(logging.INFO, logger='app.services.hardware'):
        r = unlock(client, world['locker'], token)
    assert r.status_code == 200 and r.headers['cache-control'] == 'no-store'
    assert r.json()['compartmentNumber'] == 4 and r.json()['pickupSessionToken'] == token
    assert 'UNLOCK' in caplog.text
    assert sessions(engine) == [('ACTIVE', 2)]
    assert confirm(client, confirm_body(world, token)).status_code == 200
    assert sessions(engine) == [('COMPLETED', 2)]


def test_retry_is_limited_per_session(client, world):
    token = verify(client, world['locker']).json()['pickupSessionToken']
    assert unlock(client, world['locker'], token).status_code == 200
    assert unlock(client, world['locker'], token).status_code == 200
    assert unlock(client, world['locker'], token).status_code == 409


def test_retry_is_rejected_after_collection_or_with_a_forged_token(client, world):
    token = verify(client, world['locker']).json()['pickupSessionToken']
    assert confirm(client, confirm_body(world, token)).status_code == 200
    assert unlock(client, world['locker'], token).status_code == 401
    assert unlock(client, world['locker'], 'forged').status_code == 401


def test_failed_door_releases_the_session(client, engine, world):
    use_broken_door(client)
    assert verify(client, world['locker']).status_code == 503
    client.app.dependency_overrides.clear()
    assert verify(client, world['locker']).status_code == 200
    assert sessions(engine) == [('CANCELLED', 1), ('ACTIVE', 1)]


def test_abandoned_session_expires_and_the_pin_works_again(client, engine, world):
    start = datetime.now(timezone.utc)
    now = {'t': start}
    use_clock(client, lambda: now['t'])
    old = verify(client, world['locker']).json()['pickupSessionToken']
    now['t'] = start + timedelta(minutes=9)
    r = verify(client, world['locker'])
    assert r.status_code == 409 and r.json()['retryAfterSeconds'] == 60
    now['t'] = start + timedelta(minutes=11)
    assert verify(client, world['locker']).status_code == 200
    assert sessions(engine) == [('EXPIRED', 1), ('ACTIVE', 1)]
    # The superseded session can neither reopen the door nor collect.
    assert unlock(client, world['locker'], old).status_code == 401
    assert confirm(client, confirm_body(world, old)).status_code == 401


def test_token_for_an_ended_session_cannot_confirm(client, engine, world, settings):
    from app.db.models import PickupSession
    token = verify(client, world['locker']).json()['pickupSessionToken']
    with Session(engine) as db:
        db.scalar(select(PickupSession)).status = 'CANCELLED'; db.commit()
    assert confirm(client, confirm_body(world, token)).status_code == 401
    assert load(engine, Parcel, world['parcel']).status == 'READY_FOR_PICKUP'


def test_database_allows_one_active_session_per_parcel(engine, world):
    from sqlalchemy.exc import IntegrityError
    from app.db.models import PickupSession
    now = datetime.now(timezone.utc)
    row = lambda status: PickupSession(parcel_id=world['parcel'], compartment_id=world['compartment'],
                                       locker_id=world['locker'], status=status, unlock_count=1,
                                       started_at=now, expires_at=now + timedelta(minutes=10))
    with Session(engine) as db:
        db.add_all([row('CANCELLED'), row('EXPIRED'), row('ACTIVE')]); db.commit()
        db.add(row('ACTIVE'))
        with pytest.raises(IntegrityError):
            db.commit()


def test_cancel_releases_the_pin_at_once(client, engine, world):
    token = verify(client, world['locker']).json()['pickupSessionToken']
    r = cancel(client, world['locker'], token)
    assert r.status_code == 204 and r.headers['cache-control'] == 'no-store'
    assert cancel(client, world['locker'], token).status_code == 204  # cancelling twice is not an error
    assert verify(client, world['locker']).status_code == 200
    assert sessions(engine) == [('CANCELLED', 1), ('ACTIVE', 1)]


def test_cancelled_session_can_neither_unlock_nor_collect(client, engine, world):
    token = verify(client, world['locker']).json()['pickupSessionToken']
    assert cancel(client, world['locker'], token).status_code == 204
    assert unlock(client, world['locker'], token).status_code == 401
    assert confirm(client, confirm_body(world, token)).status_code == 401
    assert load(engine, Parcel, world['parcel']).status == 'READY_FOR_PICKUP'


def test_cancel_needs_the_session_token_and_an_open_session(client, world):
    assert cancel(client, world['locker'], 'forged').status_code == 401
    token = verify(client, world['locker']).json()['pickupSessionToken']
    assert confirm(client, confirm_body(world, token)).status_code == 200
    assert cancel(client, world['locker'], token).status_code == 401


def test_retry_needs_the_pin_again(client, engine, world, caplog):
    token = verify(client, world['locker']).json()['pickupSessionToken']
    # Someone at an abandoned door screen has the token but not the PIN.
    no_pin = client.post('/api/terminal/pickup/unlock', json={'pickupSessionToken': token},
                         headers=terminal_header(world['locker']))
    assert no_pin.status_code == 400
    with caplog.at_level(logging.INFO, logger='app.services.hardware'):
        r = unlock(client, world['locker'], token, OTHER_CODE)
    assert r.status_code == 401 and r.json()['remainingAttempts'] == 4
    assert 'UNLOCK' not in caplog.text
    assert sessions(engine) == [('ACTIVE', 1)]
    assert unlock(client, world['locker'], token).status_code == 200
    assert load(engine, TerminalLockout, world['locker']).failed_attempts == 0


def test_wrong_pins_at_retry_lock_the_terminal(client, world):
    token = verify(client, world['locker']).json()['pickupSessionToken']
    for _ in range(4):
        assert unlock(client, world['locker'], token, OTHER_CODE).status_code == 401
    assert unlock(client, world['locker'], token, OTHER_CODE).status_code == 423
    # Locked: even the right PIN is refused, at /unlock and at /verify.
    assert unlock(client, world['locker'], token).status_code == 423
    assert verify(client, world['locker']).status_code == 423
