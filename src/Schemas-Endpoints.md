# API Endpoints & Database Schemas (MVP)

> **Architectural Style:** RESTful JSON API over HTTPS (`NFR_01`) with Layered ECB Backend (`Controllers` → `Services` → `Repositories`).

---

## 1. Database Schemas (`PostgreSQL`)

Aligned with our UML Domain Class Diagram and `Modular-Design.md` specifications.

### 1.1 `Users`
Stores authenticated platform staff (`COURIER`, `ADMIN`). *(Note: Recipients are guest-only in the MVP and do not require an account.)*

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `user_id` | `UUID` | `PRIMARY KEY` | Unique internal user identifier |
| `name` | `VARCHAR(100)` | `NOT NULL` | Full name of staff member |
| `email` | `VARCHAR(255)` | `UNIQUE, NOT NULL` | Login email (`SK`) |
| `password_hash` | `VARCHAR(255)` | `NOT NULL` | Bcrypt/Argon2 hashed password |
| `role` | `VARCHAR(20)` | `NOT NULL` | Enum: `COURIER`, `ADMIN` |
| `company_name` | `VARCHAR(100)` | `NULLABLE` | Carrier company (applicable when `role = COURIER`) |
| `created_at` | `TIMESTAMP` | `DEFAULT NOW()` | Account creation timestamp |

---

### 1.2 `Lockers`
Represents physical locker stations deployed across sites.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `locker_id` | `UUID` | `PRIMARY KEY` | Unique locker station identifier |
| `name` | `VARCHAR(100)` | `NOT NULL` | Station display name (e.g., "Belval Plaza Station") |
| `address` | `VARCHAR(255)` | `NOT NULL` | Physical street address |
| `gps_location` | `VARCHAR(100)` | `NOT NULL` | Latitude/Longitude coordinates |
| `opening_hours` | `VARCHAR(100)` | `NOT NULL` | Site accessibility hours (e.g., `"08:00 - 22:00"` or `"24/7"`) |
| `operational_status` | `VARCHAR(20)` | `DEFAULT 'ONLINE'` | Enum: `ONLINE`, `OFFLINE`, `MAINTENANCE` |
| `instructions` | `TEXT` | `NULLABLE` | On-site navigation or access notes |

---

### 1.3 `Compartments`
Individual physical boxes belonging to a `Locker` station.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `compartment_id` | `UUID` | `PRIMARY KEY` | Unique compartment identifier |
| `locker_id` | `UUID` | `FK -> Lockers.locker_id, NOT NULL` | Parent locker station |
| `compartment_number` | `INT` | `NOT NULL` | Physical box label on the kiosk (e.g., `1`, `2`, `14`) |
| `size_category` | `VARCHAR(10)` | `NOT NULL` | Enum: `SMALL`, `MEDIUM`, `LARGE` |
| `status` | `VARCHAR(20)` | `DEFAULT 'AVAILABLE'` | Enum: `AVAILABLE`, `RESERVED`, `OCCUPIED`, `MAINTENANCE` |
| `version` | `INT` | `DEFAULT 0` | Optimistic locking version for atomic concurrency (`NFR_04` / `NFR_08`) |

---

### 1.4 `Parcels`
Core shipment entity tracking lifecycle state, locker assignment, and guest recipient contact.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `parcel_id` | `UUID` | `PRIMARY KEY` | Internal ID generated from hash of tracking barcode |
| `tracking_number` | `VARCHAR(100)` | `UNIQUE, NOT NULL` | External barcode / carrier tracking ID (`SK`) |
| `size_category` | `VARCHAR(10)` | `NOT NULL` | Enum: `SMALL`, `MEDIUM`, `LARGE` |
| `status` | `VARCHAR(30)` | `NOT NULL` | Enum: `REGISTERED`, `ASSIGNED`, `READY_FOR_PICKUP`, `COLLECTED`, `EXPIRED` |
| `preferred_locker_id` | `UUID` | `FK -> Lockers.locker_id, NULLABLE` | Recipient's preferred station from checkout |
| `compartment_id` | `UUID` | `FK -> Compartments.compartment_id, NULLABLE` | Assigned/occupied compartment |
| `registered_by_courier_id` | `UUID` | `FK -> Users.user_id, NOT NULL` | Courier who registered the parcel |
| `recipient_contact` | `VARCHAR(255)` | `NOT NULL` | Guest recipient email or phone number |
| `notes` | `TEXT` | `NULLABLE` | Optional handling instructions |
| `expected_delivery` | `TIMESTAMP` | `NULLABLE` | Estimated arrival timestamp |
| `registered_at` | `TIMESTAMP` | `DEFAULT NOW()` | Registration timestamp |
| `deposited_at` | `TIMESTAMP` | `NULLABLE` | Physical drop-off timestamp |
| `pickup_deadline` | `TIMESTAMP` | `NULLABLE` | Computed as `deposited_at + 7 days` |
| `collected_at` | `TIMESTAMP` | `NULLABLE` | Recipient pickup timestamp |

---

### 1.5 `PickupCodes`
Single-use credentials generated upon physical deposit and verified at the terminal (`NFR_02`).

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `code_id` | `UUID` | `PRIMARY KEY` | Unique credential identifier |
| `parcel_id` | `UUID` | `FK -> Parcels.parcel_id, UNIQUE, NOT NULL` | Associated parcel |
| `code_hash` | `VARCHAR(255)` | `NOT NULL` | Hashed 6-digit PIN / QR token |
| `failed_attempts` | `INT` | `DEFAULT 0` | Counter for brute-force protection (locks at `5`) |
| `locked_until` | `TIMESTAMP` | `NULLABLE` | 15-minute lockout expiration (`NFR_02`) |
| `issued_at` | `TIMESTAMP` | `DEFAULT NOW()` | Generation timestamp |
| `expires_at` | `TIMESTAMP` | `NOT NULL` | Matches `Parcels.pickup_deadline` |
| `used_at` | `TIMESTAMP` | `NULLABLE` | Populated upon collection to invalidate code |

> `code_hash` is `HMAC-SHA256(PICKUP_CODE_SECRET, pin)` as lowercase hex, so a terminal looks a PIN up in one indexed query. Deposit (UC3) creates the code and sends the plain PIN to the recipient; only the hash is stored. `code_hash` is unique across the table (`uq_pickup_codes_code_hash`, migration `0002_unique_pickup_code_hash`); deposit retries with a new PIN on a collision. On collection, pickup replaces the hash with `retired:<code_id>` so the PIN can be issued again.

### 1.6 `TerminalLockouts`
Terminal-wide brute-force protection (`NFR_02`). A wrong PIN cannot be attributed to a specific code, so failures are counted per locker station.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `locker_id` | `UUID` | `PK, FK -> Lockers.locker_id` | Terminal / station |
| `failed_attempts` | `INT` | `DEFAULT 0` | Consecutive failed PIN attempts (reset on success, or when 15 min pass between failures) |
| `last_failed_at` | `TIMESTAMP` | `NULLABLE` | Time of the latest failed attempt |
| `locked_until` | `TIMESTAMP` | `NULLABLE` | Set to now + 15 min on the 5th consecutive failure |

### 1.7 `PickupSessions`
One guest pickup in progress (UC4, `NFR_02`). It separates retrying a failed unlock from starting a second pickup with the same PIN. Migration `0004_pickup_sessions`.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `session_id` | `UUID` | `PRIMARY KEY` | Named by the `sid` claim of `pickupSessionToken` |
| `parcel_id` | `UUID` | `FK -> Parcels.parcel_id, NOT NULL` | Parcel being collected |
| `compartment_id` | `UUID` | `FK -> Compartments.compartment_id, NOT NULL` | Compartment that was unlocked |
| `locker_id` | `UUID` | `FK -> Lockers.locker_id, NOT NULL` | Station where the PIN was entered |
| `status` | `VARCHAR(20)` | `ACTIVE`, `COMPLETED`, `CANCELLED`, `EXPIRED` | `CANCELLED` when the door command failed |
| `unlock_count` | `INT` | `DEFAULT 0` | Unlock commands sent for this session (at most 3) |
| `started_at` | `TIMESTAMP` | `NOT NULL` | When the PIN was accepted |
| `expires_at` | `TIMESTAMP` | `NOT NULL` | `started_at` + 10 min |
| `ended_at` | `TIMESTAMP` | `NULLABLE` | When the session left `ACTIVE` |

> `uq_pickup_sessions_active_parcel` is a partial unique index on `parcel_id WHERE status = 'ACTIVE'`, so the database itself allows only one pickup in progress per parcel.

---

## 2. REST API Endpoints

### 2.1 Authentication (`AuthController`)

#### `POST /api/auth/login`
Authenticates a Courier or Administrator and returns a signed JWT (`NFR_01`).
* **Access:** Public
* **Request Body:**
```json
{
  "email": "courier@post.lu",
  "password": "securePassword123"
}
```
* **Response (`200 OK`):**
```json
{
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "user": {
    "userId": "u-101",
    "name": "Alex Meyer",
    "role": "COURIER"
  }
}
```
* **Errors:** `401 Unauthorized` (invalid credentials)

---

### 2.2 Parcel Registration — UC1 (`RegistrationController`)

#### `POST /api/parcels`
Registers an incoming parcel in the system with status `REGISTERED`.
* **Access:** `COURIER` (`Bearer JWT`)
* **Request Body:**
```json
{
  "trackingNumber": "LU-987654321",
  "sizeCategory": "MEDIUM",
  "preferredLockerId": "loc-belval-01",
  "recipientContact": "recipient@example.lu",
  "expectedDelivery": "2026-11-20T14:00:00Z",
  "notes": "Handle with care"
}
```
* **Response (`201 Created`):**
```json
{
  "parcelId": "p-7a8b9c0d",
  "trackingNumber": "LU-987654321",
  "status": "REGISTERED",
  "preferredLockerId": "loc-belval-01",
  "registeredAt": "2026-11-19T15:10:00Z"
}
```
* **Errors:** `400 Bad Request` (validation error), `409 Conflict` (duplicate `trackingNumber`)

#### `GET /api/parcels?status=REGISTERED`
Retrieves the courier's registered parcels awaiting compartment assignment.
* **Access:** `COURIER` (`Bearer JWT`)
* **Response (`200 OK`):**
```json
[
  {
    "parcelId": "p-7a8b9c0d",
    "trackingNumber": "LU-987654321",
    "sizeCategory": "MEDIUM",
    "status": "REGISTERED",
    "preferredLockerId": "loc-belval-01",
    "expectedDelivery": "2026-11-20T14:00:00Z"
  }
]
```
* **Errors:** `400 Bad Request` (unknown `status`)

---

### 2.3 Compartment Assignment — UC2 (`AssignmentController`)

#### `GET /api/lockers`
All locker stations by name, with `lockerId`, `name`, `address`, `openingHours` and `operationalStatus`.
* **Access:** `COURIER` (`Bearer JWT`)

#### `GET /api/lockers/{lockerId}`
One locker station, same fields.
* **Access:** `COURIER` (`Bearer JWT`)
* **Errors:** `404 Not Found`

#### `GET /api/lockers/{lockerId}/compartments?size=MEDIUM`
Lists the compartments of a locker station with their status and the smallest available one that fits.
* **Access:** `COURIER` (`Bearer JWT`)
* **Response (`200 OK`):**
```json
{
  "lockerId": "loc-belval-01",
  "recommendedCompartmentId": "comp-04",
  "availableCompartments": [
    { "compartmentId": "comp-04", "compartmentNumber": 4, "sizeCategory": "MEDIUM", "status": "AVAILABLE" },
    { "compartmentId": "comp-09", "compartmentNumber": 9, "sizeCategory": "LARGE", "status": "AVAILABLE" }
  ]
}
```
* **Errors:** `400 Bad Request` (unknown `size`), `404 Not Found` (locker not found), `409 Conflict` (locker not `ONLINE`, or no available compartment of that size or larger)

#### `POST /api/parcels/{parcelId}/assign`
Atomically reserves a compartment (`RESERVED`) and updates the parcel to `ASSIGNED`.
* **Access:** `COURIER` (`Bearer JWT`)
* **Request Body:**
```json
{
  "lockerId": "loc-belval-01",
  "compartmentId": "comp-04"
}
```
* **Response (`200 OK`):**
```json
{
  "parcelId": "p-7a8b9c0d",
  "status": "ASSIGNED",
  "lockerId": "loc-belval-01",
  "compartmentId": "comp-04",
  "compartmentNumber": 4
}
```
* **Errors:** `400 Bad Request` (malformed body or ID), `404 Not Found` (parcel, locker or compartment not found), `409 Conflict` (parcel not `REGISTERED`, locker not `ONLINE`, compartment too small or already reserved by another courier)

---

### 2.4 Physical Terminal Deposit — UC3 (`DepositController`)

All routes in §§2.4–2.5 require `Authorization: Bearer <terminal-token>`. The
token identifies a single station. A missing, invalid or expired device token
returns `401` with `WWW-Authenticate: Bearer realm="locker-terminal"`. An
authenticated request for another station returns `403`. See the
[terminal credential and client contract](backend/docs/terminal-authentication.md).

All deposit and pickup POST routes accept the optional `X-Locker-Id` header.
If supplied, it must be a valid UUID (`400` otherwise) and match the station
in the verified device JWT (`403` on a mismatch). The JWT determines the
station whether or not the header is supplied.

#### `GET /api/terminal/lockers`
The terminal's authenticated station as a one-element list, with the same fields as `GET /api/lockers`.
* **Errors:** `404` if the credential's station no longer exists.

#### `POST /api/terminal/deposit/unlock`
Verifies an `ASSIGNED` parcel at the physical kiosk and commands the compartment door to unlock (`< 3s`, `NFR_03`).
* **Station check:** The UUID in `lockerId` and the assigned compartment must belong to the authenticated station.
* **Request Body:**
```json
{
  "lockerId": "91e97faf-dc94-4a72-9972-b35f01b5cb4e",
  "parcelId": "p-7a8b9c0d"
}
```
* **Response (`200 OK`):**
```json
{
  "parcelId": "p-7a8b9c0d",
  "compartmentId": "comp-04",
  "compartmentNumber": 4,
  "doorCommand": "UNLOCK"
}
```
* **Errors:** `400` (invalid station UUID), `404` (unknown parcel or compartment), `409` (invalid assignment, compartment or station state), `503` (unavailable hardware or service).

#### `POST /api/terminal/deposit/confirm`
Called when the compartment door sensor detects closure; transitions parcel to `READY_FOR_PICKUP`, updates compartment to `OCCUPIED`, sets 7-day deadline, generates single-use PIN, and triggers async recipient notification.
* **Station check:** The assigned parcel and compartment must belong to the authenticated station.
* **Request Body:**
```json
{
  "parcelId": "p-7a8b9c0d",
  "compartmentId": "comp-04",
  "doorClosed": true,
  "parcelDetected": true
}
```
* **Response (`200 OK`):**
```json
{
  "parcelId": "p-7a8b9c0d",
  "status": "READY_FOR_PICKUP",
  "pickupDeadline": "2026-11-26T15:25:00Z",
  "notificationTriggered": true
}
```
* **Errors:** `400` (malformed body or station header), `404`, `409` (door open, no parcel detected, or incompatible state), `503`.

---

### 2.5 Guest Recipient Pickup — UC4 (`PickupController`)

#### `POST /api/terminal/pickup/verify`
Validates a guest recipient's 6-digit PIN / QR code at the physical terminal and unlocks the compartment (`NFR_02`, `NFR_03`).
* **Station check:** `lockerId` must match the authenticated kiosk before PIN lookup or failed-attempt counting. The guest recipient uses a PIN without a personal account.
* **Request Body:**
```json
{
  "lockerId": "91e97faf-dc94-4a72-9972-b35f01b5cb4e",
  "pickupCode": "482910"
}
```
* **Response (`200 OK`):**
```json
{
  "parcelId": "p-7a8b9c0d",
  "compartmentId": "comp-04",
  "compartmentNumber": 4,
  "doorCommand": "UNLOCK",
  "pickupSessionToken": "eyJhbGciOiJIUzI1NiIs..."
}
```
* A correct PIN opens a **pickup session** (`PickupSessions`, §1.7) and the response carries `pickupSessionToken`, a signed token valid for 10 minutes that names that session. Send it in the body of `/unlock` (retry), `/cancel` and `/confirm`. The kiosk can save the pickup session and its station ID in `localStorage`. After a reload, authenticate the device and confirm its station with `GET /api/terminal/lockers` before restoring an unexpired session for that station. See the [pickup recovery contract](backend/docs/terminal-authentication.md#resuming-a-pickup).
* A parcel has at most one `ACTIVE` session. The PIN stays valid until collection, but while a session is active the PIN cannot open the door again: retrying the unlock goes through `/unlock` with the token and the PIN, and entering the PIN alone returns `409`. If the door command fails, or the terminal calls `/cancel` (Cancel button, or 3 minutes without activity on the door screen), the session is cancelled and the PIN works again. A session nobody ends expires after 10 minutes, and then the PIN opens a new one.
* **Errors** (standard envelope plus the extra field shown):
  * `400 Bad Request` — `pickupCode` is not exactly 6 digits, or `lockerId` is not a UUID (not counted as a failed attempt).
  * `401 Unauthorized` — Invalid, expired, already used, or other-station PIN (increments the terminal's `failed_attempts`). Body adds `"remainingAttempts": 3`.
  * `404 Not Found` — Unknown `lockerId`.
  * `409 Conflict` — Correct PIN, but a pickup of this parcel is already in progress (not counted as a failed attempt). Body adds `"retryAfterSeconds": 240` (time until that session expires); `Retry-After` header is set.
  * `503 Service Unavailable` — `PICKUP_CODE_SECRET` is not configured, or the door could not be unlocked (the session is cancelled and the PIN stays valid).
  * `423 Locked` — Terminal locked for 15 minutes after 5 consecutive failed attempts (`NFR_02`); returned on the 5th failure and for every attempt, correct or not, until it expires. Body adds `"retryAfterSeconds": 900`; `Retry-After` header is set.

#### `POST /api/terminal/pickup/unlock`
Retries the unlock for the current pickup session when the door did not open. It does not start a new session. The PIN is required again: the token is held by the terminal, so without the PIN the next person at an abandoned door screen could reopen the door.
* **Station check:** The session and its compartment must belong to the authenticated station.
* **Request Body:**
```json
{
  "pickupSessionToken": "eyJhbGciOiJIUzI1NiIs...",
  "pickupCode": "482910"
}
```
* **Response (`200 OK`):** same body as `/verify`, with the same `pickupSessionToken`.
* A session can unlock the door at most 3 times in total (the first unlock from `/verify` plus 2 retries).
* A wrong PIN counts towards the terminal's lockout exactly as at `/verify`.
* **Errors:** `400` (malformed body or missing PIN), `401` (wrong PIN, with `remainingAttempts`; or a forged or expired token, or a session that is no longer active), `409` (retry limit reached), `423` (terminal locked), `503` (the door could not be unlocked).

#### `POST /api/terminal/pickup/cancel`
Ends the current pickup session without collecting, so the PIN can start a new pickup at once. The authenticated station must present its pickup session token.
* **Request Body:** `{ "pickupSessionToken": "eyJhbGciOiJIUzI1NiIs..." }`
* **Response:** `204 No Content`. Cancelling an already cancelled session also returns `204`.
* **Errors:** `400` (malformed body), `401` (forged or expired token, or the session was completed or replaced).

#### `POST /api/terminal/pickup/confirm`
Finalizes collection once the recipient closes the compartment door; marks parcel `COLLECTED`, invalidates the pickup code, and frees the compartment (`AVAILABLE`).
* **Station check:** The supplied pickup session must belong to the authenticated station. Its parcel and compartment must match the confirmation body.
* **Request Body:**
```json
{
  "parcelId": "p-7a8b9c0d",
  "compartmentId": "comp-04",
  "doorClosed": true,
  "parcelDetected": false,
  "pickupSessionToken": "eyJhbGciOiJIUzI1NiIs..."
}
```
* `parcelDetected` is optional (default `false`).
* **Response (`200 OK`):**
```json
{
  "parcelId": "p-7a8b9c0d",
  "status": "COLLECTED",
  "compartmentStatus": "AVAILABLE"
}
```
* Completes the pickup session. Retrying a confirm that already succeeded returns the same `200` body. A compartment that an admin put into `MAINTENANCE` keeps that status.
* **Errors:** `400` (malformed body), `401` (a forged, expired or mismatched `pickupSessionToken`, or a session that was cancelled, expired or replaced), `404` (unknown parcel), `409` (door still open, parcel still detected, or parcel not awaiting pickup in this compartment).

---

### 2.6 Administrator Monitoring & Control — UC5 (`AdminLockerController`)

#### `GET /api/admin/lockers`
Retrieves all locker stations with real-time occupancy statistics and compartment states.
* **Access:** `ADMIN` (`Bearer JWT`)
* **Response (`200 OK`):**
```json
[
  {
    "lockerId": "loc-belval-01",
    "name": "Belval Plaza Station",
    "operationalStatus": "ONLINE",
    "occupancy": {
      "total": 20,
      "available": 12,
      "reserved": 2,
      "occupied": 5,
      "maintenance": 1
    },
    "compartments": [
      { "compartmentId": "comp-01", "number": 1, "size": "SMALL", "status": "AVAILABLE" },
      { "compartmentId": "comp-02", "number": 2, "size": "MEDIUM", "status": "MAINTENANCE" }
    ]
  }
]
```

#### `PATCH /api/admin/compartments/{compartmentId}/status`
Toggles a compartment between `AVAILABLE` and `MAINTENANCE` (blocking or restoring future assignments).
* **Access:** `ADMIN` (`Bearer JWT`)
* **Request Body:**
```json
{
  "status": "MAINTENANCE"
}
```
* **Response (`200 OK`):**
```json
{
  "compartmentId": "comp-02",
  "status": "MAINTENANCE"
}
```
* **Errors:** `409 Conflict` (cannot set an `OCCUPIED` compartment directly to `AVAILABLE` without parcel clearance)

#### `PATCH /api/admin/lockers/{lockerId}`
Changes the operational status of a whole locker station (`FR_10`). New assignments are only possible while it is `ONLINE`; the statuses of its compartments are not modified.
* **Access:** `ADMIN` (`Bearer JWT`)
* **Request Body:** (`operationalStatus`: `ONLINE`, `OFFLINE` or `MAINTENANCE`)
```json
{
  "operationalStatus": "OFFLINE"
}
```
* **Response (`200 OK`):**
```json
{
  "lockerId": "loc-belval-01",
  "operationalStatus": "OFFLINE"
}
```
* **Errors:** `400 Bad Request` (invalid status), `404 Not Found` (unknown locker)

---

## 3. Standard HTTP Error Envelope
All endpoints return errors in a uniform JSON structure:
```json
{
  "timestamp": "2026-11-19T15:22:00Z",
  "status": 409,
  "error": "CONFLICT",
  "message": "Compartment comp-04 was just reserved by another courier."
}
```
