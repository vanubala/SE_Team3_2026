# Terminal authentication

The shared FastAPI router authenticates every request under `/api/terminal`.
The terminal sends `Authorization: Bearer <terminal-token>`. The signed token
identifies one locker UUID. The backend derives the station from that token,
then checks that the requested operation belongs to it.

Deposit and pickup requests accept an optional `X-Locker-Id` header. Clients
that send it must use a valid UUID matching the authenticated station.
A malformed UUID returns `400`. A different station returns `403`.

- **Staff JWT:** identifies a courier or administrator and carries a role for staff routes.
- **Terminal JWT:** identifies one locker station and has its own token type and audience.
- **Pickup session token:** identifies a guest's active pickup. It stays in the
  request body alongside device authentication. Guest recipients need only their PIN.

The backend rejects staff audience configuration that uses either reserved
device or pickup-session audience. A device token leaves existing parcel, PIN,
session, compartment and sensor checks in force.

| Endpoint | Station check and client action |
| --- | --- |
| `GET /api/terminal/lockers` | Returns a list with the credential's one station, using the existing fields. A valid token for a missing station gets `404`. Display the returned station as read-only. |
| `POST /api/terminal/deposit/unlock` | Send the returned station UUID in `lockerId` and the assigned parcel ID. Both the request and its assigned compartment must belong to this station. |
| `POST /api/terminal/deposit/confirm` | Send the existing parcel, compartment and sensor fields. The backend derives the station from the credential and checks the actual assignment. |
| `POST /api/terminal/pickup/verify` | Send the returned station UUID and the PIN. A station mismatch is refused before looking up the PIN or updating lockout. |
| `POST /api/terminal/pickup/unlock` | Send `pickupSessionToken` and the PIN again. The session and its compartment must belong to the authenticated station. |
| `POST /api/terminal/pickup/cancel` | Send `pickupSessionToken`. Only its station can cancel it. A repeated successful cancellation still returns `204`. |
| `POST /api/terminal/pickup/confirm` | Send the existing confirmation body, including `pickupSessionToken`. Only its station can complete the session. A repeated successful confirmation remains idempotent. |

### Handling errors in the kiosk

The standard error envelope is unchanged. Check the credential challenge before interpreting a `401` as a PIN failure.

| Response | Meaning and UI action |
| --- | --- |
| `401` with `WWW-Authenticate: Bearer realm="locker-terminal"` | Missing, invalid or expired device credential. Disable terminal operations and ask the kiosk operator to provision a valid credential. Do not retry as a PIN failure. The header is exposed to allowed browser origins by CORS. |
| `401` with `remainingAttempts` in the body | The device passed authentication. The PIN was rejected. Show the attempts remaining. |
| `401` on a session operation without the device challenge or `remainingAttempts` | The pickup session was rejected. Clear its local session state and return to PIN entry. |
| `403` | The device authenticated for a different station. Stop the operation and report the station mismatch. |
| `404`, `409`, `423`, `503` | Existing resource, business state, lockout and service error handling still applies. |

### Resuming a pickup

1. After a reload or a device credential error, keep the saved pickup session
   and its station ID. Pause pickup actions and the inactivity cancellation
   timer while the device reauthenticates.
2. With a valid device credential, call `GET /api/terminal/lockers` to confirm
   the station. Restore the door screen only for an unexpired session saved
   for that station. A different station cannot resume or cancel that session.
3. Use the existing `pickupSessionToken` for pickup actions. If the door needs
   to be opened again, send it and the PIN to `POST /api/terminal/pickup/unlock`.
   If the authenticated station receives a pickup-session rejection, clear the
   saved session and return to PIN entry.

### Provisioning the local demonstration

Run the operator commands from `src/backend` with the backend's development
settings loaded from its local `.env`. The current seed derives station UUIDs
from the labels `belval` and `kirchberg`. Resolve the IDs locally and issue one
credential per simulated kiosk:

```powershell
$belval = python -c "from app.db.seed import demo_id; print(demo_id('belval'))"
$kirchberg = python -c "from app.db.seed import demo_id; print(demo_id('kirchberg'))"
$env:TERMINAL_TOKEN_TTL_DAYS = "1"
$belvalToken = python -m app.security.terminal_auth $belval
$kirchbergToken = python -m app.security.terminal_auth $kirchberg
Remove-Item Env:TERMINAL_TOKEN_TTL_DAYS
```

For a backend smoke check, keep the token in a shell variable:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/terminal/lockers -Headers @{ Authorization = "Bearer $belvalToken" }
```

It should return only Demo Belval Station. Repeat with the Kirchberg token and
expect only Demo Kirchberg Station. The issuer is an operator CLI without a
public API. Keep the signing secret on the backend, and keep tokens out of code,
Vite environment variables, public config, URLs, Git, screenshots and logs.

For the browser demonstration, use a development-only operator setup on the
local demo machine. Have the operator enter the matching disposable demo token
at runtime and keep it in memory for that tab. A reload requires provisioning
again. Send it through the terminal API's shared header builder for both GET and
POST. Keep the pickup session token separate. Run the full backend regressions
with the [disposable PostgreSQL setup](../README.md#run-tests).

### Integration and deployment

The kiosk frontend sends the configured device token and can continue sending
`X-Locker-Id` when it has a station ID. Requests without a valid device token
receive `401`. Test deposit and pickup at both stations, including an unlock
retry, missing or expired device credentials, and resuming a pickup after a
reload.

The local demo simulates hardware. A deployment needs HTTPS/TLS, secure device
provisioning and credential storage, renewal, revocation and rotation, and
validation of physical hardware and network protections. A provisioned kiosk
agent or a trusted kiosk-local gateway can keep the real credential outside
browser JavaScript. Restrict any gateway to the intended kiosk and API routes
so it cannot serve as a general credential-injecting proxy. Per-device
revocation is currently absent. Rotating the shared JWT signing key invalidates
all existing staff, terminal and pickup-session JWTs.
