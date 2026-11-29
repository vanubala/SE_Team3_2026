# Smart Parcel Locker Management System — Running Instructions

## ⚙️ Prerequisites
Before running the project locally, make sure you have:
* **PostgreSQL 14+**
```bash
postgres --version
psql --version
```
* **Python 3.12** (with `pip` / virtual environment support)
```bash
python3 --version
```
* **Node.js 18+ & npm** (for the React + TypeScript + Vite frontend in `src/frontend`)
```bash
node -v
npm -v
```

---

## 1. Database Setup

From the root of the repository : 

1. **Install and start the local PostgreSQL service** 
   > (using Homebrew on MacOS) :

   ```bash
   brew install postgresql@15
   brew services start postgresql@15
   ```

   > (using winget on Windows) :

   ```powershell
   winget install PostgreSQL.PostgreSQL.15
   Start-Service postgresql-x64-15
   ```
2. **Create the `smart_locker` database:**
   ```bash
   createdb smart_locker
   ```
   *(Verify with `psql -d smart_locker -c "SELECT 1;"`)*

---

## 2. Backend Setup & Run (`src/backend`)

1. **Navigate to the backend directory:**
   ```bash
   cd src/backend
   ```

2. **Create and activate a Python virtual environment, then install the required packages:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

3. **Create your local `.env` from `.env.example`:**
   ```bash
   cp .env.example .env
   ```
   Update `src/backend/.env` with your local PostgreSQL connection string, a 32+ byte `JWT_SECRET`, a 32+ byte `PICKUP_CODE_SECRET`,and two distinct 12+ character demo passwords. You can use : 
   ```env
   DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/smart_locker

   JWT_SECRET=super-secret-jwt-signing-key-at-least-32-chars-long
   PICKUP_CODE_SECRET=super-secret-hmac-pickup-pin-key-at-least-32-chars

   DEMO_COURIER_PASSWORD=CourierDemoPass123!
   DEMO_ADMIN_PASSWORD=AdminDemoPass123!
   ```

4. **Apply Alembic database migrations:**
   ```bash
   alembic upgrade head
   ```

5. **Seed the demo accounts, stations, and compartments:**
   ```bash
   PYTHONPATH=. python3 -m app.db.seed --demo
   ```
   This creates:
   * **Courier account:** `courier@example.test`
   * **Admin account:** `admin@example.test`
   * **Stations:** Demo Belval Station & Demo Kirchberg Station (with 12 compartments each)
   * **4 Sample parcels:** One for each status

6. **Start the FastAPI server (port `8000`):**
   ```bash
   PYTHONPATH=. python3 -m uvicorn app.main:create_app --factory --reload --port 8000
   ```
   * API base URL: `http://localhost:8000/api`
   * Interactive OpenAPI docs: `http://localhost:8000/docs`

---

## 3. Frontend Setup & Run (`src/frontend`)

1. **Open a second terminal and navigate to the frontend directory:**
   ```bash
   cd src/frontend
   ```

2. **Install Node.js dependencies (`react`, `react-router-dom`, `@mui/material`, `@emotion/react`, `@emotion/styled`, etc.):**
   ```bash
   npm install
   ```

3. **Create your local `.env`:**
   ```env
   VITE_API_URL=http://localhost:8000/api
   ```

4. **Start the Vite development server (port `5173`):**
   ```bash
   npm run dev
   ```

---

## 4. Available Routes

Open `http://localhost:5173` in your browser:

* **`/login`** — Login Page (`COURIER` & `ADMIN`):
  * **Courier:** `courier@example.test` + your `DEMO_COURIER_PASSWORD`
  * **Admin:** `admin@example.test` + your `DEMO_ADMIN_PASSWORD`
* **`/terminal`** — Public Kiosk Terminal (for Drop-Off & Pick-Up)

---

## 5. Testing Flows

### Flow 1: Register & Assign a Parcel
1. Open [http://localhost:5173/login](http://localhost:5173/login) and sign in as **Courier** (`courier@example.test`).
2. Inspect the seeded parcels in your queue—you already have one parcel in each status:
   * `SMALL`, `REGISTERED` at **Demo Kirchberg Station**, no compartment yet
   * `SMALL`, `ASSIGNED` to **Box #2** at **Demo Belval Station**
   * `LARGE`, `READY_FOR_PICKUP` in **Box #9** at **Demo Kirchberg Station**, `Fragile - handle with care`
   * `MEDIUM`, `COLLECTED`, **Box #5** at **Demo Belval Station**
3. **Register a New Parcel:**
   * Click **+ Register Parcel** on the Courier Dashboard.
   * Enter a unique Tracking Number (e.g., `LU-2026-9001`), select a Size Category (`SMALL`, `MEDIUM`, or `LARGE`), choose Preferred Destination Locker (`Demo Belval Station` or `Demo Kirchberg Station`), and enter a Recipient Contact (e.g., `recipient@example.lu` or `+352621000111`).
   * Submit the form—the parcel appears in your list with status **`REGISTERED`**
4. **Assign a Compartment :**
   * Find a `REGISTERED` parcel (such as `LU-2026-99205` or the new parcel you just registered) and click **Assign Locker**.
   * The target station is by default the one chosen during registration, unless the recipient didn't specify one while ordering; the smallest fitting available compartment is pre-selected and recommended.
   * Confirm the assignment : the parcel status changes to **`ASSIGNED`**, the compartment becomes **`RESERVED`**
   * **Copy the Parcel ID** of an assigned parcel for the physical drop-off step.

### Flow 2: Kiosk Drop-Off & Notification Dispatch
1. Navigate to the kiosk interface at [http://localhost:5173/terminal](http://localhost:5173/terminal) or using `Open Terminal View` in the dashboard header.
2. In the top-left station selector dropdown, select the exact locker station where the selected parcel is assigned (`Demo Belval Station` or `Demo Kirchberg Station` ).
3. Click **Drop Off Parcel**.
4. Paste the **Parcel ID** and click **Unlock Compartment**.
   * The kiosk now displays the unlocked compartment number.
5. Place the parcel inside and click on  **Close Door**.
   * The parcel status updates to **`READY_FOR_PICKUP`**.
   * Check your **backend Uvicorn terminal**: The notification service prints the recipient notification containing the **6-digit Pickup PIN**, locker address, opening hours, and deadline:
     ```text
     --- [MVP NOTIFICATION (EMAIL)] ---
     To: recipient.example@contact.lu
     ... Pickup PIN: 482910 ...
     ----------------------------------
     ```
   * **Copy the 6-digit Pickup PIN** from the backend console.

---

### Flow 3: Guest Kiosk Pickup
1. On the kiosk screen [http://localhost:5173/terminal](http://localhost:5173/terminal), ensure the same locker station is selected in the top-left header dropdown.
2. Click **Pick Up Parcel**.
3. Paste the **6-digit Pickup PIN** from the backend console and click **Open Compartment**.
4. The kiosk unlocks the assigned compartment.
5. Retrieve the parcel and click on **Close Door**.
   * The parcel status transitions to **`COLLECTED`**, and the compartment returns to **`AVAILABLE`**.
   * The seeded `READY_FOR_PICKUP` parcel at **Demo Kirchberg Station** can be collected the same way with PIN **`123456`**.

---

### Flow 4: Administrator Monitoring & Maintenance
1. Open `http://localhost:5173/login` and sign in as **Administrator** (`admin@example.test`).
2. View real-time occupancy metrics (`AVAILABLE`, `RESERVED`, `OCCUPIED`, `MAINTENANCE`) across `Demo Belval Station` and `Demo Kirchberg Station`.
3. Click an `AVAILABLE` compartment to toggle it to **`MAINTENANCE`** (preventing new courier assignments), and click it again to restore it to **`AVAILABLE`**. *(A `RESERVED` or `OCCUPIED` compartment can be set to `MAINTENANCE` with a warning, but it can only go back to `AVAILABLE` once its parcel is gone.)*
