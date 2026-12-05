# Registration and assignment (UC1, UC2)

Parcel registration and compartment assignment for couriers: FR_02, FR_03, FR_04 and NFR_04. The design is in `docs/Software-Architecture/Modular-Design.md`, the sequence diagrams `SD-Register` and `SD-Assign`, and `Schemas-Endpoints.md` sections 2.2 and 2.3.

## Files

| Layer | Files |
|---|---|
| Controllers | `app/controllers/registration_controller.py`, `assignment_controller.py`, `parcel_dependencies.py`, `parcel_http_errors.py` |
| Schemas | `app/schemas/parcels.py` |
| Services | `app/services/registration_service.py`, `assignment_service.py`, `sizes.py`, `parcel_errors.py` |
| Domain | `app/domain/records.py`, `interfaces.py`, `enums.py` |
| Repositories | `app/repositories/parcel_repository.py`, `locker_repository.py`, `unit_of_work.py` |
| Tests | `tests/register_assign/` |

## Layers and transactions

- For storage, the services only know `app/domain`: the records (`Parcel`, `ParcelSummary`, `Locker`, `Compartment`), the storage interfaces and the enums. They do not import SQLAlchemy; `test_layers.py` checks this.
- The repository functions they call turn database rows into records, so no SQLAlchemy object reaches these services or their routes.
- `SqlUnitOfWork` gives the repositories of one request one session. Changes made inside `with uow:` are committed together when the block ends, or rolled back if it raises. The services do not call `commit` or `rollback` themselves. The one other rollback is in `ParcelRepository.save`: after a failed insert, PostgreSQL accepts no further query until the transaction is rolled back, and `save` must then check whether the tracking number was taken.
- Service tests that need a state the database cannot be put in (a compartment taken between the check and the reservation) use a mocked unit of work.
- Trade-off: a new column now needs three edits: the model, the record and the mapping in the repository.

## Routes

All routes need a courier token (`require_courier`): 401 without a valid token, 403 for another role.

| Route | Response | Errors |
|---|---|---|
| `POST /api/parcels` | 201, the registered parcel | 400, 401, 403, 409, 503 |
| `GET /api/parcels?status=REGISTERED` | 200, the courier's parcels, each with its locker (`lockerId`, `lockerName`) and its compartment once assigned | 400, 401, 403 |
| `GET /api/lockers` | 200, all lockers with name, address, opening hours and status, ordered by name | 401, 403 |
| `GET /api/lockers/{lockerId}` | 200, name, address, opening hours and status of the locker | 401, 403, 404 |
| `GET /api/lockers/{lockerId}/compartments?size=MEDIUM` | 200, all compartments of the locker with their status, and the recommended one | 400, 401, 403, 404, 409 |
| `POST /api/parcels/{parcelId}/assign` | 200, the assignment | 400, 401, 403, 404, 409 |

| Error | Status |
|---|---|
| `InvalidParcelData`, invalid body, ID that is not a UUID | 400 |
| `ParcelNotFound`, `LockerNotFound`, `CompartmentNotFound` | 404 |
| `DuplicateTrackingNumber`, `ParcelNotRegistered`, `LockerUnavailable`, `NoCompartmentAvailable`, `CompartmentTooSmall`, `CompartmentTaken` | 409 |
| Database error | 503 |

## RegistrationService

| | `register_parcel` | `list_parcels` |
|---|---|---|
| Input | courier ID, parcel form | courier ID, status (optional) |
| Returns | the saved parcel | the courier's parcels, oldest first |
| Errors | `InvalidParcelData`, `DuplicateTrackingNumber` | `InvalidParcelData` (unknown status) |
| Rules | one parcel per tracking number; recipient contact is an email address or a phone number with country code (`+352621123456`); status `REGISTERED`; pickup deadline empty; nothing saved on error | only the courier's own parcels |

## AssignmentService

| | `get_locker` | `get_available_and_recommended_compartments` | `assign_compartment` |
|---|---|---|---|
| Input | locker ID | locker ID, parcel size | courier ID, parcel ID, locker ID, compartment ID |
| Returns | the locker | the recommended compartment (the smallest `AVAILABLE` one that fits) and all compartments of the locker, ordered by number | the parcel and the compartment |
| Errors | `LockerNotFound` | `InvalidParcelData`, `LockerNotFound`, `LockerUnavailable`, `NoCompartmentAvailable` | `ParcelNotFound` (also for another courier's parcel), `ParcelNotRegistered`, `LockerNotFound`, `LockerUnavailable`, `CompartmentNotFound`, `CompartmentTooSmall`, `CompartmentTaken` |
| Rules | | the locker must be `ONLINE`; the list also contains compartments that cannot be chosen (too small or not `AVAILABLE`) | only the courier who registered the parcel can assign it; a compartment is never reserved for two parcels at the same time and a parcel gets one compartment (NFR_04); nothing changed on error |

## ParcelRepository

| Function | Input | Returns |
|---|---|---|
| `exists_by_tracking_number` | tracking number | true or false |
| `save` | new parcel (record) | true if saved, false if the tracking number is already taken; raises the database error otherwise |
| `find_by_id` | parcel ID | the parcel or `None` |
| `find_by_courier` | courier ID, status (optional) | the parcels, oldest first, each with `compartment_number`, `locker_id` and `locker_name` (the assigned locker, or the preferred one before assignment) |
| `update_assignment` | parcel ID, compartment ID | true if the parcel was `REGISTERED` and is now `ASSIGNED` |

## LockerRepository

The functions that registration and assignment need. The read functions return records. `reserve_compartment` has the same signature as in the admin module (pull request #38).

| Function | Input | Returns |
|---|---|---|
| `find_locker` | locker ID | the locker or `None` |
| `find_all_lockers` | | all lockers, ordered by name |
| `find_compartment` | compartment ID | the compartment or `None` |
| `find_all_compartments` | locker ID | all compartments of the locker, ordered by number |
| `reserve_compartment` | locker ID, compartment ID | true if the locker is `ONLINE` and the compartment was `AVAILABLE` and is now `RESERVED` |

## Design decisions

- Reserving a compartment: the locker row is read with a shared lock and must be `ONLINE`. The compartment is then set to `RESERVED` with an update that only matches if it is still `AVAILABLE`. The compartment and the parcel are updated in the same transaction.
- Parcel IDs are uuid5 of the tracking number in the namespace `PARCEL_ID_NAMESPACE` (FR_03). Without that setting, a random namespace is used at each start; IDs already saved stay valid.
- Only the courier who registered a parcel can assign it. Other couriers get 404.
- The pickup deadline is empty after registration. The deposit module sets it.
- `GET /api/lockers/{lockerId}/compartments` returns all compartments so the dashboard can show the whole locker. It returns 409 when no available compartment fits. The assign route checks size and availability again.
- In the parcel list, `preferredLockerId` is the locker chosen at registration. `lockerId` and `lockerName` are the locker the parcel is assigned to, or the preferred one before assignment.

## Tests

`tests/register_assign/` runs on in-memory SQLite, and also on PostgreSQL when `TEST_DATABASE_URL` is set. `test_concurrency.py` only runs on PostgreSQL: it sends requests at the same time and checks that a compartment is never reserved twice, that a parcel never gets two compartments, that a tracking number is never saved twice and that no compartment is reserved while its locker is being set offline (NFR_04).
