# Frontend (`src/frontend`)

React + TypeScript + Vite presentation layer for the **Smart Parcel Locker System (SPLS)**, providing the public kiosk terminal interface as well as role-based web portals for couriers and administrators.

---

## Tech Stack
* **Framework:** React 19 + TypeScript + Vite
* **Routing:** `react-router-dom`
* **UI & Styling:** Material UI (`@mui/material`, `@emotion/react`, `@emotion/styled`) and `lucide-react` icons, styled with centralized theme tokens (`src/theme.ts`)
* **Backend Integration:** REST JSON API over HTTPS (`VITE_API_URL`)


## Getting Started

### 1. Navigate to the Frontend Directory
```bash
cd src/frontend
```

### 2. Install Dependencies
```bash
npm install
```

### 3. Configure Environment Variables
Create a `.env` file in `src/frontend/` pointing to the FastAPI backend:
```env
VITE_API_URL=http://localhost:8000/api
```

### 4. Run the Development Server
```bash
npm run dev
```
Open `http://localhost:5173` in your browser (redirects to `/login`, or open `http://localhost:5173/terminal` directly for the Locker Terminal UI).

---

## Application Routes

### Kiosk Terminal (UC3 & UC4)
- `/terminal` — Kiosk welcome & action selection (`Drop Off` / `Pick Up`)
- `/terminal/deposit` — Courier Parcel-ID entry (UC3)
- `/terminal/pickup` — Guest recipient 6-digit PIN entry with 5-attempt lockout handling (UC4)
- `/terminal/door-open` — Unlocked compartment display & simulated door-closure confirmation

### Authenticated Portals (UC1, UC2 & UC5)
- `/login` — Staff authentication (`COURIER` & `ADMIN` roles)
- `/courier` — Courier Dashboard for registering parcels (UC1) and assigning compartments (UC2)
- `/admin` — Administrator Dashboard for monitoring occupancy and toggling `AVAILABLE` / `MAINTENANCE` states (UC5)

---

## Notes 
The Locker Terminal UI initially included a language toggle and a help/support button in the kiosk header, but both were removed for the MVP since multi-language localization  and on-site issue reporting are scoped for Release 1.