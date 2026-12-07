# Software Architecture

## The main quality attributes

### Security

Security is the most important quality attribute of our system. Access to resources is restricted via Role-Based Access Control (**FR_05**) and secured over HTTPS with JWT authentication on all portal endpoints (**NFR_01**). For parcel collection, pickup codes are generated as random, unique, single-use tokens that invalidate immediately upon use or expiry, with a 15-minute terminal lockout enforced after 5 consecutive failed attempts (**NFR_02**). In later releases, all critical state-changing actions are recorded in an immutable audit log for full traceability and accountability (**NFR_09**, **FR_17**), and personal recipient data is permanently removed or anonymized within 24 hours upon account deletion request in compliance with GDPR (**NFR_10**, **FR_18**).

### Reliability

Reliability is core to our system. Because the platform coordinates couriers, guest recipients, and physical locker stations concurrently, operations use atomic concurrency control so compartments cannot be double-booked and no state event is lost (**NFR_04**). Furthermore, faults are strictly isolated (**NFR_07**): if a single locker station goes offline or a compartment door jams, affected parcels transition to `LOCKER_UNAVAILABLE` (**FR_11**) while all other compartments and stations continue operating nominally. Overall, the system targets **99.5% uptime** (**NFR_06**), enhanced in future releases with local terminal caching of active pickup codes during temporary network drops (**NFR_08**).

### Usability

Usability is essential for a frictionless delivery and pickup experience. In the MVP, recipients operate as guests with zero registration overhead: they receive a single-use pickup PIN/QR code and station details via SMS/email (**FR_01**, **FR_07**) and complete collection at the terminal in two steps—entering the code and retrieving the parcel (**FR_08**). For couriers, the system automatically suggests the smallest suitable compartment based on parcel size (**FR_04**, **C6**) and allows direct deposit at the kiosk by scanning the Parcel ID (**FR_06**). To prevent queues at physical terminals, portal pages respond in under 2 seconds (**NFR_05**) and compartment doors unlock within 3 seconds of a valid code or Parcel ID scan (**NFR_03**). Where usability conflicts with security—such as enforcing a 15-minute lockout after 5 wrong PIN attempts—we prioritize security, reflecting the architectural trade-off that not all quality attributes can be maximized simultaneously.


### Trade-offs : 
* **Security vs. Usability :**
  * Requiring recipients to complete multi-factor login slows down physical parcel pickup, whereas completely unauthenticated terminal access risks unauthorized compartment openings.
  * In the MVP, we maximize usability by allowing guest recipients to collect parcels in two steps without creating an account, using a single-use PIN or QR code (**FR_01**). To preserve security (**NFR_02**), pickup codes are generated with high entropy, invalidated upon door closure, and protected by a strict lockout after repeated failed attempts.

* **Performance vs. Decoupling :**
  * Physical door-unlock and deposit confirmations must feel instantaneous (**NFR_03**), while external SMS/email providers introduce unpredictable network latency and occasional outages.
  * We keep physical terminal commands synchronous over HTTPS/REST for immediate feedback, while offloading notification dispatch (**FR_07**), expiry reminders (**FR_12**), and telemetry alerts (**FR_15**) to asynchronous Event-Driven handlers.


## Software Architecture
To satisfy our stakeholders' top three quality attributes (see above) while fitting the constraints of a 6-people team, our Smart Parcel Locker System adopts a hybrid architectural style : a Layered Client-Server Architecture with Event-Driven Elements : 
- Client-Server (Overall System): multiple clients (Courier Dashboard, Recipient Portal, Admin View and Physical Locker) communicate over HTTPS/REST API with a shared backend server and database. They need real-time access to compartment availability and parcel status, but they shouldn't have access to the database directly.
    * All sensitive data stays protected behind the API boundary
    * Every compartment allocation goes through the server, but the database is what prevents double allocation: the compartment is reserved with an update that only matches while it is still `AVAILABLE`, in the same transaction as the parcel update, and a unique index allows one active parcel per compartment (**NFR_04**).
- Layered Architecture (Internal Backend) : Backend is organised into three strict top-down layer : Application (Controllers), Business (Service) and Data Access (Repositories)
    * Maps onto our sequence diagrams
    * Enforces Separation of Concerns + Prevents UI or routing code from bypassing domain validation or corrupting the lockers
    * Multiple UIs can use the same business logic without duplication
    * Domain rules testable without live database and switching storage across releases only affects the Repo Layer
    * Lets our team work concurrently across layers with minimal conflicts
- Event-driven elements : mostly for sending asynchronous notification (Notification Gateway) when the parcel has been deposited in its assigned compartment but can be used for hardware malfunction detection, and expiration reminders.
    * Offloading external SMS/email API calls prevents network delays from freezing the kiosk screen during physical drop-offs
    * If the external SMS/email provider is temporarily down, the parcel deposit still succeeds in the database and the notification retries independently.

## Architecture views (4+1)

| View | Where |
|---|---|
| Scenarios | [Use case descriptions](../Requirements-Modeling/Use-case%20models/descriptions.md) |
| Logical | [Class diagram](../Requirements-Modeling/Domain%20modelling/Class-diagram.md) |
| Process | Sequence diagrams [SD-Register](../Requirements-Modeling/Behavior%20modelling/SD-Register.png), [SD-Assign](../Requirements-Modeling/Behavior%20modelling/SD-Assign.png), [SD-Notif](../Requirements-Modeling/Behavior%20modelling/SD-Notif.png), [SD-Pickup](../Requirements-Modeling/Behavior%20modelling/SD-Pickup.png) and [SD-Admin](../Requirements-Modeling/Behavior%20modelling/SD-Admin.png) |
| Development | [Component view](#component-view) and [Modular-Design.md](Modular-Design.md) |
| Physical | [Deployment view](#deployment-view) |

## Network Communication and Authentication
Our Smart Parcel Locker System uses HTTPS, REST APIs and JSON to connect the Courier Dashboard, Recipient Portal, Admin View and physical locker terminals to the shared backend:
- **HTTPS:** clients send requests to the backend over HTTP secured by TLS. TLS encrypts the connection and uses the server’s certificate to verify its identity. This protects credentials, pickup codes and parcel information while travelling over the network, supporting **NFR_01**.
- **REST API:** the backend exposes resources through URLs and HTTP methods. For example, the Courier Dashboard calls `POST /api/parcels` , and the Admin View calls `PATCH /api/admin/compartments/{id}/status` (or `PATCH /api/admin/lockers/{id}`) to change a compartment's or locker station's operational status. In Release 1, the Recipient Portal also calls `GET /api/parcels/{id}` to retrieve live parcel status (**FR_11**). These endpoints give all clients a common interface while keeping business rules in the backend.
- **JSON and request processing:** clients exchange data using JSON request and response bodies with the `application/json` content type. A deposit request contains the parcel identifier and the locker station identifier (which maps to the assigned compartment via its `lockerId` foreign key). The backend’s API controller validates this data, calls the appropriate business service, and accesses PostgreSQL through the data access layer. It then returns a JSON response with an HTTP status code indicating the result, following our layered architecture.
- **Authentication and tokens (JWT):** web users (Couriers and Administrators in the MVP, plus Recipients in Release 1) log in through `POST /api/auth/login` over HTTPS. After validating their credentials, the backend issues a signed JSON Web Token (JWT) containing the user’s identifier and role (**NFR_01**). Clients include this token in the `Authorization: Bearer <token>` header on subsequent requests so the backend can statelessly verify the user without requesting their password again. Tokens have short expiration times and are cleared on logout.
- **Role-based authorisation:** authentication middleware verifies the JWT signature and identifies the account associated with each request. The backend then checks its roles and the requested resource before allowing the operation (**FR_05**). For example, a courier can register parcels and assign compartments, an administrator can update locker or compartment statuses, and (in Release 1) a recipient can retrieve their own parcel. These checks happen on the server for every protected operation.
- **Physical locker communication:** the shared `/api/terminal` router authenticates the kiosk using a signed device JWT for one locker station. It derives the station from the verified token before processing station, deposit or pickup requests. The courier still enters the assigned `Parcel ID` (**FR_06**), and a guest recipient uses a pickup PIN and session without a personal account (**FR_01**, **NFR_02**). The kiosk UI needs the credential integration in the [terminal authentication contract](../../src/backend/docs/terminal-authentication.md). The sequence diagrams show business interactions after the device check. The local demo uses simulated hardware over HTTP. Production requires HTTPS and secure device provisioning and hardware validation.
- **Event-driven communication:** after a deposit is confirmed and saved, the backend produces an event for the Notification Gateway, which contacts the SMS/email provider to send the recipient's pickup code and locker details (**FR_07**). This keeps notification delivery separate from the synchronous deposit request (**NFR_03**). Dashboards can retrieve updates through REST polling; if immediate updates are needed, server-sent events can push status changes over a persistent HTTPS connection.
- **Errors and network failures:** clients interpret HTTP status codes and JSON error responses, such as 401 for invalid or expired JWTs/pickup codes, 403 for insufficient role permissions, 409 for compartment assignment conflicts, and 423 when a terminal is temporarily locked out after 5 failed PIN attempts (**NFR_02**). Timeouts, controlled retries and duplicate protection handle interrupted connections so a client losing connectivity after the backend has already processed an operation does not cause inconsistent state.

## Database
For our Smart Parcel Locker System, we propose using a relational SQL database, managed by PostgreSQL:
- **Database Management System (DBMS):** PostgreSQL stores and retrieves our data, executes SQL queries, enforces constraints, handles transactions and controls database permissions. Its support for related data and reliable concurrent updates makes it suitable for managing parcels and compartment allocations.
- **Data organisation and relationships:** our system contains related entities such as users, parcels, lockers, compartments, pickup codes and terminal lockouts. Each locker site (`Lockers`) is composed of multiple compartments (`Compartments`), modelled via a `lockerId` foreign key on each compartment so a parcel is assigned to a specific compartment belonging to a locker station. Primary and foreign keys represent these relationships, while constraints prevent invalid references.
- **Access from code:** the backend connects to PostgreSQL through a database driver. Following our layered architecture, business services call a data access layer (repositories) containing parameterised SQL queries or ORM operations. This separates database access from API handling and business rules. Parameterised queries help prevent SQL injection, database credentials are kept outside version control, and a connection pool allows connections to be reused efficiently.
- **Roles and access control:** each user has a `role` column with our system roles (`COURIER` and `ADMIN`, and `RECIPIENT` in Release 1) (**FR_05**). The backend checks these roles and parcel ownership or courier assignment before granting access. Clients communicate through the API rather than accessing the database directly. PostgreSQL permissions also restrict what the backend’s database account can do.
- **Transactions and concurrency:** multiple couriers may try to reserve a compartment simultaneously. Transactions, constraints and appropriate row-level locking ensure that only one active allocation succeeds for a given compartment (**NFR_04**). Reserving a compartment and assigning the parcel must succeed or fail together so that the database remains consistent.
- **History and reporting:** the database stores the current status of each parcel, the time of each step (`registered_at`, `deposited_at`, `collected_at`) and the pickup deadline. SQL supports queries across these records, such as checking station occupancy (**FR_09**) and finding expired pickups (**FR_14**, Release 1). A separate log of parcel and maintenance events (**FR_17**) is planned for Release N.
- **Performance and maintenance:** indexes support frequent searches, such as finding a parcel by tracking number (`trackingNumber`) or listing available compartments at a locker site (`lockerId`), helping meet **NFR_05**. Schema changes are managed through version-controlled migrations, while regular backups and tested restoration procedures support recovery from data loss.


## Design decisions

### Cohesion
- Each use case is one module with its own controller and service, for example `RegistrationController` and `RegistrationService` for UC1 (see [Modular-Design.md](Modular-Design.md)).
- In each module the controller turns HTTP requests into service calls and errors into status codes. The service holds the rules of the use case, for example the smallest fitting compartment in `AssignmentService` or the lockout in `PickupService`. The repository only reads and writes the database.

### Coupling
- The frontend and the backend share only the REST API in [Schemas-Endpoints.md](../../src/Schemas-Endpoints.md).
- Only the repositories use the database.
- The use case modules do not call each other's services. The one exception is the station list of the terminal, which uses `AssignmentService.list_lockers()`.
- The modules share the database models, the role checks in `app/security/dependencies.py` and some repositories such as `LockerRepository`.
- The only message between modules is the `ParcelDeposited` event that deposit sends to the Notification Gateway.
- Deposit and pickup also store a pickup code the same way, as an HMAC of the PIN with `PICKUP_CODE_SECRET` (see [CONTRACTS.md](../../src/backend/docs/CONTRACTS.md)).

### Interfaces
- Where an implementation is expected to change, the service depends on a small Python interface and gets the implementation in its constructor: `CompartmentDoorGateway` (a log message in the MVP, door hardware later), `PickupNotificationGateway` (console or Twilio and SendGrid, chosen with `PICKUP_NOTIFICATION_PROVIDER`) and `DepositRepository`.
- The tests pass in fake implementations, for example a door that cannot be unlocked in `tests/test_pickup.py`.
- Registration and assignment depend on storage interfaces (`app/domain/interfaces.py`) and get plain records from the repositories, so they do not import SQLAlchemy. `SqlUnitOfWork` commits their changes together or rolls them back.

### Design trade-offs
- **One shared database:** one schema and one chain of migrations keep transactions simple. Reserving a compartment and assigning the parcel happen in one transaction (**NFR_04**). All modules depend on the same tables, so a change to the schema or the demo data can break the tests of another module.
- **Modular monolith instead of services:** one program is easy to run and test for a team of six. The modules cannot be deployed or scaled on their own (see the deployment trade-offs below).

## Component view

The diagram shows how the user interfaces connect to the FastAPI backend, how services use repositories and PostgreSQL, and how locker and notification integrations connect to the system.

![Component diagram](Component-diagram.png)

PlantUML source code: [Component-diagram.puml](Component-diagram.puml)

- **Presentation:** Login, courier and admin interfaces use the shared HTTP/JWT client. For pickup, the guest enters only their PIN. The kiosk must send a station-specific device JWT to `/api/terminal`, as specified in the [terminal authentication contract](../../src/backend/docs/terminal-authentication.md).
- **Authentication:** The authentication service uses `UserRepository` to access user data. JWT/RBAC middleware protects staff routes. The separate terminal router validates the device JWT and passes the verified station identity to deposit and pickup operations.
- **Data access:** Services use repositories to access PostgreSQL. `DepositRepository` is an interface; the other data access components are repositories.
- **Locker access:** Both deposit and guest pickup use `CompartmentDoorGateway` to request an unlock. The demo adapter simulates the door. Production locker hardware remains an integration point.
- **Notifications:** `NotificationService` handles pickup-code notifications through the `PickupNotificationGateway` interface and the configured SMS or email provider.

| Use case | Component path |
|---|---|
| Login | Login UI → shared clinet → FastAPI → authentication service → `UserRepository` → PostgreSQL |
| UC1 Register parcel | Courier dashboard → shared client → FastAPI → registration service → `ParcelRepository` → PostgreSQL |
| UC2 Assign compartment | Courier dashboard → shared client → FastAPI → assignment service → `ParcelRepository` / `LockerRepository` → PostgreSQL |
| UC3 Deposit parcel | `LockerTerminalUI` → FastAPI → deposit service → repositories → PostgreSQL; unlock request → `CompartmentDoorGateway`; notification → `NotificationService` / `PickupNotificationGateway` |
| UC4 Guest pickup | `LockerTerminalUI` → FastAPI → pickup service → `PickupRepository`; unlock request → `CompartmentDoorGateway` |
| UC5 Locker management | Admin dashboard → shared client → FastAPI → locker-management service → `LockerRepository` → PostgreSQL |

## Deployment view

The diagram shows the planned deployment for the five MVP use cases.

![Deployment diagram](Deployment-diagram.png)

PlantUML source code: [Deployment-diagram.puml](Deployment-diagram.puml)

- **Courier or admin computer:** the dashboards of the React frontend run in a normal web browser.
- **Locker station:** each station has a door controller and a kiosk browser that runs the same React frontend and opens the terminal page. The kiosk sends its requests to the backend. To unlock a door, the backend sends the command to the door controller, and the door controller reports when the door is closed (see [SD-Pickup](../Requirements-Modeling/Behavior%20modelling/SD-Pickup.png)).
- **Backend server:** Uvicorn runs the backend, one FastAPI program split into modules (a modular monolith): the controllers, services and repositories for login and the five use cases, and the Notification Gateway.
- **Database server:** PostgreSQL 16. Only the backend connects to it.
- **Twilio and SendGrid:** the Notification Gateway sends the pickup code by SMS through the Twilio API or by email through the SendGrid API, depending on the recipient's contact. Both are HTTPS calls with an API key.

| Use case | Path |
|---|---|
| UC1 Register a parcel, UC2 Assign a compartment | courier computer → backend server → database server |
| UC3 Deposit a parcel | kiosk browser → backend server → door controller, database server, Twilio or SendGrid |
| UC4 Collect a parcel | kiosk browser → backend server → door controller, database server |
| UC5 Monitor and manage lockers | admin computer → backend server → database server |

In the MVP demo everything runs on one laptop over plain HTTP. The terminal is the `/terminal` page in a normal browser, the door and its sensors are simulated (the Close Door button reports the door as closed), and notifications are printed to the backend console.

### Deployment trade-offs
- **Availability vs. Simplicity:** one backend server and one database server are easy to run. If either of them is down, no station can deposit or collect a parcel. For 99.5% uptime (NFR_06, Release 1) both would need a second instance.
- **No message broker:** after a deposit is saved, the `ParcelDeposited` event is handled in the same process as a background task, so there is one system less to run. A notification that has not been sent yet is lost if the backend restarts. The recipient then does not get the pickup code, and the parcel stays in the locker.
- **Stations need the network:** until Release N, a station without network cannot open its doors. From Release N it keeps the active pickup codes locally (NFR_08). Each station connects only to the backend server, so a broken station does not affect the others (NFR_07, Release 1).
