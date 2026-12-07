
# Smart Parcel Locker MVP backend

Integrated FastAPI backend for the Smart Parcel Locker System, including shared PostgreSQL models, migrations, demo data, authentication, RBAC and the five MVP use-case modules.

For complete backend and frontend setup instructions, see the [MVP running guide](../README.md).

## Start locally

Use Python 3.12+ and Docker Compose. From the repository root in PowerShell:

```powershell
cd src/backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe init_dev_env.py
docker compose up -d --wait
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.db.seed --demo
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

On Linux or macOS, use `python3` (3.12 or later) to create the environment and `.venv/bin/python` for the remaining Python commands. If you already have PostgreSQL 16, create a development database, set its `DATABASE_URL` in `.env`, and skip Compose.

`init_dev_env.py` generates credentials in the ignored `.env` file and preserves an existing file. Seed only a dedicated development database. Repeated seeding of an already initialized demo database preserves existing demo accounts and parcel states. Use `docker compose down` to stop the database and keep its data.

On a fresh database, the demo seed creates:

- Two staff accounts (courier and administrator).
- Two locker stations (Belval and Kirchberg).
- 24 compartments, with 12 per station.
- Four sample parcels covering `REGISTERED`, `ASSIGNED`, `READY_FOR_PICKUP` and `COLLECTED` states.

Open [Swagger](http://127.0.0.1:8000/docs) and try `POST /api/auth/login` with these demo accounts and the corresponding passwords in `.env`:

| Email | Role | Password variable |
| --- | --- | --- |
| `courier@example.test` | `COURIER` | `DEMO_COURIER_PASSWORD` |
| `admin@example.test` | `ADMIN` | `DEMO_ADMIN_PASSWORD` |

## Use the shared backend

Login accepts JSON with `email` and `password`. A successful response contains:

```json
{"token":"<signed JWT>","user":{"userId":"<UUID>","name":"Demo Courier","role":"COURIER"}}
```

Send `Authorization: Bearer <token>` to protected staff routes. The role guards return the verified user's UUID and role. Use that UUID for courier-owned queries. Missing or invalid authentication returns 401, and an authenticated user with the wrong role gets 403. Malformed login input returns 400.

Import `get_db` from `app.db.session`, `require_admin`, `require_courier` or `current_user` from `app.security.dependencies`, and shared models from `app.db.models`. Use the same session for operations that must succeed together. Run Alembic to create or update shared tables.

See [integration notes](docs/CONTRACTS.md) and the [database and REST API specification](../Schemas-Endpoints.md) for details.

## Run tests

The full test suite requires a disposable PostgreSQL database to exercise migrations, authentication, database constraints and concurrent compartment allocation.

Create a separate PostgreSQL database named `smart_locker_test` and ensure that the configured database user has permission to create and remove tables.

Do not use a database containing important data, as integration tests create and remove database tables.

Run the following commands from `src/backend/` in PowerShell, replacing `USER` and `PASSWORD` with the credentials of your disposable test database:

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/smart_locker_test"
.\.venv\Scripts\python.exe -m pytest -q --cov=app --cov-branch --cov-report=term-missing
Remove-Item Env:TEST_DATABASE_URL
```

On Linux or macOS, export `TEST_DATABASE_URL` with the URL for your disposable database before running Pytest. Without that variable, PostgreSQL-dependent test cases are unavailable.

### Test results

Initial database and authentication implementation ([PR #39](https://github.com/vanubala/SE_Team3_2026/pull/39)): **58 passed, 0 skipped** on PostgreSQL 16.16.

Integrated backend CI (29 November 2026):

| Metric | Result |
| --- | --- |
| Passed | 317 |
| Skipped | 7 |
| Failed | 0 |
| Combined statement and branch coverage | 79% |

Five skipped cases in that historical run correspond to PostgreSQL-only concurrency scenarios when parametrized for SQLite. Two concerned device authentication and have been enabled for Deliverable III.

See the [GitHub Actions results](https://github.com/vanubala/SE_Team3_2026/actions/runs/46305363607).

## MVP security scope

Staff authentication uses Argon2id password hashing, signed JWTs with a default 30-minute lifetime, and server-side role-based access control.

The local MVP runs over HTTP for demonstration purposes. HTTPS/TLS configuration and verification are required before production deployment to fully satisfy NFR_01.

Every terminal API request now requires a station-specific device JWT. Guest recipients still use a single-use PIN and a short-lived pickup session token and do not need a staff account. See the [terminal authentication contract](docs/terminal-authentication.md) for provisioning, the frontend dependency and production requirements.
