# Backend integration notes

- **Authentication:** `POST /api/auth/login` verifies staff passwords with Argon2id and issues a signed JWT. Tokens default to 30 minutes. Use `require_courier`, `require_admin`, or `current_user` on staff routes. Guest pickup has its own flow.
- **Database:** Alembic revision `0001_mvp_schema` creates `users`, `lockers`, `compartments`, `parcels`, and `pickup_codes` from the team SQL contract. Serialize UUIDs as strings and use timezone-aware timestamps. Feature services own transactions. `get_db` provides one session per request.
- **Admin (UC5):** `GET /api/admin/lockers`, `PATCH /api/admin/compartments/{compartmentId}/status` and `PATCH /api/admin/lockers/{lockerId}` are mounted in `create_app` behind `require_admin`. `LockerRepository` also offers `occupy_compartment` and `release_compartment` for deposit and pickup. Details: `docs/admin-lockers.md`.
- **Registration and assignment (UC1, UC2):** the courier routes `POST /api/parcels`, `GET /api/parcels`, `GET /api/lockers/{lockerId}`, `GET /api/lockers/{lockerId}/compartments` and `POST /api/parcels/{parcelId}/assign` are mounted in `create_app`. Set `PARCEL_ID_NAMESPACE` (a UUID) for the hashed parcel IDs. `LockerRepository.reserve_compartment(locker_id, compartment_id)` reserves a compartment in the caller's transaction. Details: `docs/registration-assignment.md`.
- **Allocation:** The partial unique index rejects two `ASSIGNED` or `READY_FOR_PICKUP` parcels in the same compartment. Use a single transaction for reserving a compartment and updating the parcel. The feature service still needs to check whether the compartment is available.

- **Pickup (UC4):** `POST /api/terminal/pickup/verify`, `/unlock`, `/cancel` and `/confirm` (see Schemas-Endpoints §2.5). Migrations: `0002_unique_pickup_code_hash` (from UC3, identical file), then `0003_terminal_lockouts`, then `0004_pickup_sessions`.
- **Pickup codes (UC3 ↔ UC4):** deposit's `PickupCodeIssuer` and pickup's `PickupCodeHasher` both compute `HMAC-SHA256(PICKUP_CODE_SECRET, pin)` as hex; set `PICKUP_CODE_SECRET` (at least 32 bytes) once in `.env` and build UC3's issuer from `settings.pickup_code_secret`. Pickup returns 503 while it is unset. A collected code's hash is retired so the PIN can be reused under the unique constraint.
- **Terminal credentials:** The shared `/api/terminal` router requires a signed device bearer token issued for one station. The verified station scopes the station list, deposit and all pickup operations. The kiosk sends the guest pickup session token separately in the request body where required. See the [terminal authentication contract](terminal-authentication.md) for frontend integration and provisioning.

## Integration decisions

- Choose where to terminate HTTPS and verify login and protected routes in the deployed environment for NFR_01.
- Agree when an expired parcel stops blocking reuse, and how to record its physical clearance.
- Terminal-wide lockouts are stored in `terminal_lockouts`. Each accepted PIN opens a row in `pickup_sessions`, with at most one `ACTIVE` row per parcel: a repeated PIN during an active pickup gets `409` with `retryAfterSeconds`, the door is reopened only through `/unlock` with the session token and the PIN, and `/cancel` releases the PIN early. Pickup codes are issued at deposit. Pickup sends the unlock command for valid codes through the same door gateway as deposit.
- Wire the feature routers into the shared application and confirm what database interfaces each module needs.
