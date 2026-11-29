# Use Cases Textual Descriptions

## 1. Courier Use Cases

### Use Case: Authenticate Courier

| Field | Details |
| :--- | :--- |
| **Use Case Name** | Authenticate Courier |
| **Actors** | **Primary:** Courier <br> **Secondary:** System App (API etc) |
| **Preconditions** | • Courier is registered at the delivery company <br> • Courier has an existing account |
| **Main Success Scenario** | 1. Courier opens app <br> 2. Courier enters his login credentials <br> 3. Courier accesses the portal |
| **Extensions** | Flow A: Invalid credentials <br> 2a. Courier didn't enter the correct credentials <br> 3a1. Courier can retry <br> 3a2. Courier can select forgot password  |
| **Postconditions** | Courier can register parcels and view his upcoming deliveries. |

---

### Use Case: Register Parcel

| Field | Details |
| :--- | :--- |
| **Use Case Name** | Register Parcel |
| **Actors** | **Primary:** Courier <br> **Secondary:** System App, (Hardware locker) |
| **Preconditions** | • Courier is authenticated <br> • Parcel has a barcode with its information: content, exact size, delivery location, special instructions etc. |
| **Main Success Scenario** | 1. Courier scans the barcode <br> 2. System registers the information and asks validation <br> 3. Courier validates to register parcel. |
| **Extensions** | / |
| **Postconditions** | Courier can view registered parcels and assign them lockers |

---

### Use Case: Assign Compartment

| Field | Details |
| :--- | :--- |
| **Use Case Name** | Assign Compartment |
| **Actors** | **Primary:** Courier <br> **Secondary:** System App, (Hardware locker) |
| **Preconditions** | • Courier is authenticated <br> • Parcel information is registered in the system <br> • Courier can correctly view the available lockers and compartments at the requested location. |
| **Main Success Scenario** | 1. The system displays the available compartment at requested locker <br> 2. The courier chooses an appropriate one based on size <br> 3. The system registers the choice. |
| **Extensions** | Flow A : No available compartment on the chosen delivery location <br> 1a. System alerts the courier and display a nearby locker with available lockers  |
| **Postconditions** | The parcel status is Assigned. The compartment is reserved for this parcel and is no longer offered for other deliveries. The hardware locker should receive the information so the courier can place the parcel in the correct compartment. |

---

### Use Case: Deposit Parcel

| Field | Details |
| :--- | :--- |
| **Use Case Name** | Deposit Parcel |
| **Actors** | **Primary:** Courier <br> **Secondary:** System App, Hardware locker, Administrator, Recipient |
| **Preconditions** | • Parcel is registered in the system <br> • An available locker is assigned <br> • Courier arrives at the correct location during open hours |
| **Main Success Scenario** | 1. Courier successfully finds the location at an open hour <br> 2. Courier scans or input parcel code at the terminal <br> 3. System validates and opens assigned locker <br> 4. Courier places parcel inside locker and closes it <br> 5. System sensor confirm it |
| **Extensions** | **Door fails to open (2a) / to lock (3a):** <br> 1. System detects fault OR courier reports <br> 2. System changes Locker status to unavailable <br> 3. System assigns another free, similar locker for the parcel <br> **No parcel detected (5a):** <br> 1. The parcel stays Assigned and no pickup code is created. <br> 2. Courier scans the parcel code again to reopen the compartment. |
| **Postconditions** | System updates parcel status, which notifies the recipient with a pickup code |

---

## 2. Recipient Use Cases

### Use Case: Authenticate Recipient

| Field | Details |
| :--- | :--- |
| **Use Case Name** | Authenticate Recipient |
| **Actors** | **Primary:** Recipient <br> **Secondary:** System App, Notification Gateway |
| **Preconditions** | • Recipient has an active order to be delivered at one of the registered lockers. <br> • Recipient has a valid email address or phone number registered with the parcel. |
| **Main Success Scenario** | 1. Recipient opens the app. <br> 2. Recipient enters their email address or phone number. <br> 3. System generates and sends a temporary verification code via SMS or Email. <br> 4. Recipient enters the received verification code into the application. <br> 5. System validates the code and grants access to the portal. |
| **Extensions** | • (Invalid credentials) |
| **Postconditions** | Recipient accesses their active parcel status, parcel history, and notifications. |

---

### Use Case: Send Pickup Notification & Code

| Field | Details |
| :--- | :--- |
| **Use Case Name** | Send Pickup Notification & Code |
| **Actors** | **Primary:** Courier (through Deposit Parcel, which includes this use case) <br> **Secondary:** Recipient, System App, Hardware locker, Notification Gateway |
| **Preconditions** | • Courier has placed the parcel in its assigned compartment <br> • Recipient's email address or phone number is registered with the parcel |
| **Main Success Scenario** | 1. The locker confirms that the parcel is inside and the door is closed. <br> 2. System updates the parcel status to Ready for Pickup. <br> 3. System generates a unique single-use pickup code, valid until the pickup deadline, 7 days after the deposit. <br> 4. System sends a notification (SMS/Email) containing the pickup code, station location, opening hours, and pickup deadline. <br> 5. Recipient receives the pickup code and the instructions. |
| **Extensions** | • **Message cannot be sent (4a):** 1. The parcel stays Ready for Pickup. 2. System tries to send the message again later. <br> • (Recipient can authenticate to view notification and code) |
| **Postconditions** | Recipient has successfully received a valid pickup code, deadline information, and locker station location details |

---

### Use Case: Pickup Parcel

| Field | Details |
| :--- | :--- |
| **Use Case Name** | Pickup Parcel |
| **Actors** | **Primary:** Recipient <br> **Secondary:** System App, Hardware locker, Administrator |
| **Preconditions** | • Parcel was placed in the assigned locker by the courier <br> • Parcel status is Ready for Pickup <br> • Recipient arrives at the correct location during open hours <br> • Recipient has an unused pickup code whose pickup deadline, 7 days after the deposit, has not passed |
| **Main Success Scenario** | 1. Recipient approaches the terminal and selects the pickup option on the screen. <br> 2. Recipient enters or scan pickup code. <br> 3. System verifies the code and opens the assigned compartment of the hardware locker. <br> 4. Recipient retrieves the parcel from the compartment and closes the door. <br> 5. System detects that the door is closed and the compartment is empty. <br> 6. System updates the parcel status to Collected and the pickup code can no longer be used. |
| **Extensions** | • **Wrong, expired or already used code (2a):** 1. System rejects the code and shows how many attempts are left. 2. After 5 rejected codes in a row, the terminal accepts no code for 15 minutes. <br> • **Door fails to open (3a) / to lock (4a):** 1. System detects fault OR recipient reports. 2. System notifies the administrator (Release N, FR_15). 3. If the door did not open, the pickup code can still be used. |
| **Postconditions** | The parcel status is Collected, the pickup code can no longer be used and the compartment is available again |


## 3. Administrator Use Cases

### Use Case: Authenticate Admin

| Use Case Name | Authenticate Admin |
|---|---|
| Actors | **Primary:** Administrator<br>**Secondary:** System App |
| Preconditions | - Administrator has an existing account |
| Main Success Scenario | 1. Administrator opens app<br>2. Administrator enters his login credentials<br>3. Administrator accesses the portal |
| Extensions | Invalid credentials |
| Postconditions | Administrator can visualise the locker availabilities, receive the operational status and change the lockers' status |

### Use Case: Visualise Locker Availabilities

| Use Case Name | Visualise Locker Availabilities |
|---|---|
| Actors | **Primary:** Administrator<br>**Secondary:** System App, Hardware Locker, Courier, Recipient |
| Preconditions | - Administrator is authenticated<br>- The system contains statuses of all lockers and compartments |
| Main Success Scenario | 1. Administrator opens the locker overview in the portal<br>2. Administrator selects a location (or all locations)<br>3. System retrieves the current status of every locker and compartment<br>4. System displays the usual statuses of the lockers (available / occupied / full)<br>5. Administrator selects a locker to see its details (free compartments by size, parcels inside) |
| Extensions | **3a. Status data cannot be loaded**<br>1. System shows the last known status with the time of the last update<br><br>**4a. Administrator sees lockers that are broken, offline, or require maintenance**<br>1. System highlights these lockers with a warning status<br>2. Administrator can open the locker details or change its status |
| Postconditions | Administrator has up-to-date information about available lockers and compartments at each location |

### Use Case: Receive Operational Status

| Use Case Name | Receive Operational Status |
|---|---|
| Actors | **Primary:** Administrator<br>**Secondary:** System App, Hardware Locker, Courier, Recipient |
| Preconditions | - Administrator is authenticated<br>- Hardware lockers are connected to the system and regularly send their operational data (connection, doors, sensors) |
| Main Success Scenario | 1. Hardware locker sends its operational data to the system<br>2. System analyses the data and updates the locker status<br>3. System sends an operational status notification to the administrator<br>4. Administrator opens the notification in the portal<br>5. Administrator views the locker concerned, the type of issue and when it was detected<br>6. Administrator acknowledges the notification |
| Extensions | **1a. Courier or recipient reports a fault**<br>1. System records the report and links it to the locker concerned<br>2. System notifies the administrator (continue at step 4)<br><br>**1b. Locker is offline and sends no data**<br>1. System detects the missing signal after a set time<br>2. System marks the locker as offline and notifies the administrator |
| Postconditions | Administrator is informed of the operational status of the lockers and can decide whether a locker status must be changed (e.g. set to maintenance) |

### Use Case: Change Locker Status

| Use Case Name | Change Locker Status |
|---|---|
| Actors | **Primary:** Administrator<br>**Secondary:** System App, Hardware Locker |
| Preconditions | - Administrator is authenticated<br>- Administrator gets the current status of the locker |
| Main Success Scenario | 1. Administrator selects a locker or compartment in the portal<br>2. System displays its current status<br>3. Administrator chooses the new status (available / unavailable / maintenance)<br>4. Administrator confirms the change<br>5. System saves the new status and sends it to the hardware locker<br>6. System confirms the change to the administrator |
| Extensions | **4a. Locker still contains parcels**<br>1. System warns the administrator that parcels are inside<br>2. Parcels already inside stay available for pickup; no new deliveries are assigned to the locker<br><br>**5a. Hardware locker does not confirm the change**<br>1. System keeps the previous status and shows an error message<br>2. Administrator retries later or sends a technician on site |
| Postconditions | The locker status is updated in the system. Unavailable lockers are no longer offered to couriers when assigning a compartment; available lockers can be assigned again. |



