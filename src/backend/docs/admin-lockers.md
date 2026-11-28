# Admin locker monitoring and management (UC5)

Locker occupancy for administrators (FR_09) and manual status changes (FR_10), with NFR_04 for concurrent changes. The design is in `docs/Software-Architecture/Modular-Design.md` (Use Case 5) and `Schemas-Endpoints.md` section 2.6.

## Files

| Layer | Files |
|---|---|
| Controller | `app/controllers/admin_locker_controller.py` |
| Schemas | `app/schemas/admin.py` |
| Service | `app/services/locker_management_service.py` |
| Repository | `app/repositories/locker_repository.py` (shared with UC2 to UC4) |
| Tests | `tests/test_admin_lockers.py` |

## Routes

All routes need an administrator token (`require_admin`): 401 without a valid token, 403 for another role.

| Route | Response | Errors |
|---|---|---|
| `GET /api/admin/lockers` | 200, every locker with its occupancy and compartments | 401, 403 |
| `PATCH /api/admin/compartments/{compartmentId}/status` | 200, `{"compartmentId", "status"}`, plus `warning` if a parcel is inside | 400, 401, 403, 404, 409 |
| `PATCH /api/admin/lockers/{lockerId}` | 200, `{"lockerId", "operationalStatus"}`, plus `warning` if parcels are inside | 400, 401, 403, 404 |

- A compartment accepts `AVAILABLE` or `MAINTENANCE`; a locker accepts `ONLINE`, `OFFLINE` or `MAINTENANCE`.
- `occupancy` has the counts per status, `occupancyRate` (reserved and occupied compartments, in % of the total) and `availableBySize`.

## Rules

- A compartment linked to an `ASSIGNED`, `READY_FOR_PICKUP` or `EXPIRED` parcel cannot become `AVAILABLE` (409). It can be put in `MAINTENANCE`, with a warning.
- Changing a locker's status leaves its compartments' own statuses unchanged.
- The compartment row is locked and its `version` checked, so a change made meanwhile by a courier gives 409 instead of being overwritten.

## For the other modules

`LockerRepository` methods never commit; the calling service does.

| Method | Used by | Change |
|---|---|---|
| `reserve_compartment` | Assignment (UC2) | `AVAILABLE` -> `RESERVED`, only while the locker is `ONLINE` |
| `occupy_compartment` | Deposit (UC3) | `RESERVED` -> `OCCUPIED` |
| `release_compartment` | Pickup (UC4) | `OCCUPIED` -> `AVAILABLE` |

Each returns `False` without changing anything when the compartment is not in the expected state, in particular when an administrator put it in `MAINTENANCE`: it then stays in `MAINTENANCE`.
