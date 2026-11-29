"""Station list of the locker terminal (GET /api/terminal/lockers)."""
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.db.models import Base, Locker
from app.main import create_app


def test_terminal_lists_all_stations_by_name():
    engine = create_engine('sqlite+pysqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    belval = uuid4()
    with Session(engine) as db:
        db.add_all([
            Locker(name='Kirchberg Station', address='2 Rue Alphonse Weicker', gps_location='49.6,6.1',
                   opening_hours='24/7'),
            Locker(locker_id=belval, name='Belval Station', address='1 Avenue du Swing', gps_location='49.5,5.9',
                   opening_hours='24/7'),
        ])
        db.commit()
    settings = Settings(database_url='sqlite+pysqlite://', jwt_secret='test-only-' + 't' * 40)
    try:
        with TestClient(create_app(settings, engine=engine)) as client:
            response = client.get('/api/terminal/lockers')
    finally:
        engine.dispose()

    assert response.status_code == 200
    assert [station['name'] for station in response.json()] == ['Belval Station', 'Kirchberg Station']
    assert response.json()[0] == {
        'lockerId': str(belval),
        'name': 'Belval Station',
        'address': '1 Avenue du Swing',
        'openingHours': '24/7',
        'operationalStatus': 'ONLINE',
    }
