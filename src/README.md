# Smart Parcel Locker Management System — Running Instructions

## ⚙️ Prerequisites

Before running the project locally, make sure you have the following installed:

- **PostgreSQL 14+**
  ```bash
  postgres --version
  psql --version
  ```
- **Python 3.12** (with `pip` and `venv` support)
  - **macOS (Bash):** `python3 --version`
  - **Windows (PowerShell):** `python --version`
- **Node.js 18+ & npm** (for the React + TypeScript + Vite frontend in `src/frontend`)
  ```bash
  node -v
  npm -v
  ```

---

## FIRST-TIME SETUP & RUN

> **Already set up ?** Jump directly to [Subsequent Runs](#subsequent-runs).

### 1. Database Setup

From the root of the repository:

1. **Install and start the local PostgreSQL service:**

   **macOS (Bash — Homebrew):**

   ```bash
   brew install postgresql@15
   brew services start postgresql@15
   ```

   **Windows (PowerShell — winget, run PowerShell as Administrator to start the service):**

   ```powershell
   winget install PostgreSQL.PostgreSQL.15
   $env:Path += ";C:\Program Files\PostgreSQL\15\bin"
   Start-Service postgresql-x64-15
   ```

2. **Create the `smart_locker` database:**

   **macOS (Bash):**

   ```bash
   createdb smart_locker
   psql -d smart_locker -c "SELECT 1;"
   ```

   **Windows (PowerShell):**

   ```powershell
   createdb -U postgres smart_locker
   psql -U postgres -d smart_locker -c "SELECT 1;"
   ```

---

### 2. Backend Setup & Run (`src/backend`)

1. **Navigate to the backend directory:**

   ```bash
   cd src/backend
   ```

2. **Create and activate a Python virtual environment, then install the required packages:**

   **macOS (Bash):**

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

   **Windows (PowerShell):**

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

3. **Create your local `.env` from `.env.example`:**

   **macOS (Bash):**

   ```bash
   cp .env.example .env
   ```

   **Windows (PowerShell):**

   ```powershell
   Copy-Item .env.example .env
   ```

   Update `src/backend/.env` with your local PostgreSQL connection string, a 32+ byte `JWT_SECRET`, a 32+ byte `PICKUP_CODE_SECRET`, and two distinct 12+ character demo passwords:

   ```env

   POSTGRES_PASSWORD=postgres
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

   _(If you encounter any error at this step, try changing the port to 5433 on the .env file `DATABASE_URL`)_

5. **Seed the demo accounts, stations, compartments, and sample parcels:**

   **macOS (Bash):**

   ```bash
   PYTHONPATH=. python3 -m app.db.seed --demo
   ```

   **Windows (PowerShell):**

   ```powershell
   $env:PYTHONPATH="."
   python -m app.db.seed --demo
   ```

   Seeding creates:

   - **Courier account:** `courier@example.test`
   - **Admin account:** `admin@example.test`
   - **Stations (with 12 compartments each) :** : 
      * Demo Belval Station (a3f29f83-9012-52e1-91bf-d7ee39675c03)
      * Demo Kirchberg Station (cb082482-832d-5cf7-93cd-b67d41673665)
   - **4 Sample parcels:** One in each lifecycle status (`REGISTERED`, `ASSIGNED`, `READY_FOR_PICKUP` (with demo PIN `123456` on Demo Kirchberg Station) and `COLLECTED`)

6. **Issue a terminal token for a locker station**

Terminal endpoints require a signed device token bound to a single station (locker_id). Issue one for your test station with its ID (see above):

**macOS (Bash):**

   ```bash
   PYTHONPATH=. python3 -m app.security.terminal_auth <lockerID>
   ```

   **Windows (PowerShell):**

   ```powershell
   $env:PYTHONPATH="."
   python -m app.security.terminal_auth <lockerID>
   ```

Copy the printed JWT token for step 3 of the frontend setup below.

7. **Start the FastAPI server (port `8000`):**

   **macOS (Bash):**

   ```bash
   PYTHONPATH=. python3 -m uvicorn app.main:create_app --factory --reload --port 8000
   ```

   **Windows (PowerShell):**

   ```powershell
   $env:PYTHONPATH="."
   python -m uvicorn app.main:create_app --factory --reload --port 8000
   ```

   - API base URL: `http://localhost:8000/api`
   - Interactive OpenAPI docs: `http://localhost:8000/docs`

---

### 3. Frontend Setup & Run (`src/frontend`)

1. **Open a second terminal and navigate to the frontend directory:**

   ```bash
   cd src/frontend
   ```

2. **Install Node.js dependencies (`react`, `react-router-dom`, `@mui/material`, `@emotion/react`, `@emotion/styled`, etc.):**

   ```bash
   npm install
   ```

3. **Create your local `.env`:**

   **macOS (Bash):**

   ```bash
   cat << 'EOF' > .env
   VITE_API_URL=http://localhost:8000/api
   VITE_TERMINAL_TOKEN=<paste_terminal_token_here>
   VITE_DEMO_COURIER_PASSWORD=CourierDemoPass123!
   VITE_DEMO_ADMIN_PASSWORD=AdminDemoPass123!
   EOF
   ```

   **Windows (PowerShell):**

   ```powershell
   @"
   VITE_API_URL=http://localhost:8000/api
   VITE_TERMINAL_TOKEN=<paste_terminal_token_here>
   "@ | Set-Content -Path .env
   ```

_(Note : Because each terminal token is bound to one station, if you want to test a different station on `/terminal`, generate a token for that station's UUID and update `VITE_TERMINAL_TOKEN`.)_

4. **Start the Vite development server (port `5173`):**
   ```bash
   npm run dev
   ```

---

## SUBSEQUENT RUNS

Once PostgreSQL, `smart_locker`, `.env` files, and migrations are already set up, starting the app on later runs only takes a few commands:

1. **Ensure PostgreSQL is still running (if stopped)**

   **macOS (Bash — Homebrew):**

   ```bash
   brew services start postgresql@15
   ```

   **Windows (PowerShell — winget, run PowerShell as Administrator to start the service):**

   ```powershell
   Start-Service postgresql-x64-15
   ```

2. **Start the backend server (src/backend)**

   **macOS (Bash):**

   ```bash
   cd src/backend
   source .venv/bin/activate
   PYTHONPATH=. python3 -m uvicorn app.main:create_app --factory --reload --port 8000
   ```

   **Windows (PowerShell):**

   ```powershell
   cd src/backend
   .\.venv\Scripts\Activate.ps1
   $env:PYTHONPATH="."
   python -m uvicorn app.main:create_app --factory --reload --port 8000
   ```

3. **Start the frontend server (src/frontend)**

   ```bash
   cd src/frontend
   npm run dev
   ```

4. **Optional maintenance commands**
- Run any new migrations (inside src/backend) : 

   ```bash
   alembic upgrade head
   ```

- Reset demo data : 

   - **macOS (Bash):**
     ```bash
     psql "$(grep '^DATABASE_URL=' .env | cut -d '=' -f2- | sed 's/+psycopg//')" -c "TRUNCATE TABLE pickup_codes, parcels, compartments, lockers, users CASCADE;"
     PYTHONPATH=. python3 -m app.db.seed --demo
     ```
   - **Windows (PowerShell):**
     ```powershell
     psql -U postgres -d smart_locker -c "TRUNCATE TABLE pickup_codes, parcels, compartments, lockers, users CASCADE;"
     $env:PYTHONPATH="."
     python -m app.db.seed --demo
     ```
   
---

## AVAILABLE ROUTES

Open `http://localhost:5173` in your browser:

- **`/login`** — Login Page (`COURIER` & `ADMIN`):
  - **Courier:** `courier@example.test` + your `DEMO_COURIER_PASSWORD`
  - **Admin:** `admin@example.test` + your `DEMO_ADMIN_PASSWORD`
- **`/terminal`** — Kiosk Terminal (for Drop-Off & Pick-Up). The screen is available to guest recipients.

---

## TESTING FLOWS

### Flow 1: Register & Assign a Parcel

1. Open [http://localhost:5173/login](http://localhost:5173/login) and sign in as **Courier** 
   - You can click on *"Forgot your password ?"* to fill-in the demo credentials.
2. Inspect the seeded parcels in your queue—you already have one parcel in each status:
   - `SMALL`, `REGISTERED` at **Demo Kirchberg Station**, no compartment yet
   - `SMALL`, `ASSIGNED` to **Box #2** at **Demo Belval Station**
   - `LARGE`, `READY_FOR_PICKUP` in **Box #9** at **Demo Kirchberg Station**, `Fragile - handle with care`
   - `MEDIUM`, `COLLECTED`, **Box #5** at **Demo Belval Station**
3. **Register a New Parcel:**
   - Click **+ Register Parcel** on the Courier Dashboard.
   - Enter a unique Tracking Number (e.g., `LU-2026-9001`), select a Size Category (`SMALL`, `MEDIUM`, or `LARGE`), choose Preferred Destination Locker (`Demo Belval Station` or `Demo Kirchberg Station`), and enter a Recipient Contact (e.g., `recipient@example.lu` or `+352621000111`).
   - Submit the form—the parcel appears in your list with status **`REGISTERED`**.
4. **Assign a Compartment:**
   - Find a `REGISTERED` parcel (such as `LU-2026-99205` or the new parcel you just registered) and click **Assign Locker**.
   - The target station is by default the one chosen during registration, unless none was specified; the smallest fitting available compartment is pre-selected and recommended.
   - Confirm the assignment: the parcel status changes to **`ASSIGNED`**, and the compartment becomes **`RESERVED`**.
   - **Copy the Parcel ID** of an assigned parcel for the physical drop-off step.

### Flow 2: Kiosk Drop-Off & Notification Dispatch

Flows 2 and 3 require the frontend credential integration described in the [terminal authentication contract](backend/docs/terminal-authentication.md). The browser on the backend-only branch cannot run these flows.

1. Navigate to the kiosk interface at [http://localhost:5173/terminal](http://localhost:5173/terminal) or click **Open Terminal View** in the dashboard header.
2. Verify that the kiosk was provisioned for the station where the parcel is assigned (`Demo Belval Station` or `Demo Kirchberg Station`). The station list contains only the provisioned station.
3. Click **Drop Off Parcel**.
4. Paste the **Parcel ID** and click **Unlock Compartment**.
   - The kiosk displays the unlocked compartment number.
5. Place the parcel inside and click **Close Door**.
   - The parcel status updates to **`READY_FOR_PICKUP`**.
   - Check your **backend Uvicorn terminal**: the notification service prints the recipient notification containing the **6-digit Pickup PIN**, locker address, opening hours, and deadline:
     ```text
     --- [MVP NOTIFICATION (EMAIL)] ---
     To: recipient.example@contact.lu
     ... Pickup PIN: 482910 ...
     ----------------------------------
     ```
   - **Copy the 6-digit Pickup PIN** from the backend console.

### Flow 3: Guest Kiosk Pickup

1. Open the kiosk screen [http://localhost:5173/terminal](http://localhost:5173/terminal) on the simulated kiosk provisioned for the parcel's station.
2. Click **Pick Up Parcel**.
3. Paste the **6-digit Pickup PIN** from the backend console and click **Open Compartment**.
4. The kiosk unlocks the assigned compartment.
5. Retrieve the parcel and click **Close Door**.
   - The parcel status transitions to **`COLLECTED`**, and the compartment returns to **`AVAILABLE`**.
   - The seeded `READY_FOR_PICKUP` parcel at **Demo Kirchberg Station** can be collected the same way with PIN **`123456`**.

### Flow 4: Administrator Monitoring & Maintenance

1. Open [http://localhost:5173/login](http://localhost:5173/login) and sign in as **Administrator**.
   - You can click on *"Forgot your password ?"* to fill-in the demo credentials.
2. View real-time occupancy metrics (`AVAILABLE`, `RESERVED`, `OCCUPIED`, `MAINTENANCE`) across `Demo Belval Station` and `Demo Kirchberg Station`.
3. Click an `AVAILABLE` compartment to toggle it to **`MAINTENANCE`** (preventing new courier assignments), and click it again to restore it to **`AVAILABLE`**. _(A `RESERVED` or `OCCUPIED` compartment can be set to `MAINTENANCE` with a warning, but it can only go back to `AVAILABLE` once its parcel is gone.)_
