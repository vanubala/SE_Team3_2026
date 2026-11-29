# 📦 Smart Parcel Locker System
> Software Engineering 1 - Team 3

## Overview
The **Smart Parcel Locker System** is a software and hardware management platform designed to streamline last-mile parcel delivery and collection through shared automated locker stations. It eliminates failed home deliveries, optimizes compartment utilization, and enables contact-free package retrieval.


The system serves three user roles :
* **Couriers:** Log into the web dashboard to register inbound parcels, receive automated smallest-fit compartment recommendations, and reserve boxes; deposit packages at physical locker terminals by scanning/entering the **Parcel ID**.
* **Recipients:** Receive an automated SMS/Email notification upon deposit containing a single-use **PIN / QR code**, station location, opening hours, and a **7-day pickup deadline** to unlock their compartment without requiring an account.
* **Administrators:** Monitor real-time locker occupancy across sites, inspect operational health/faults, and toggle station or compartment availability (`AVAILABLE`, `OCCUPIED`, `MAINTENANCE`).


## Team members

| Name | GitHub username | Responsible for |
| :--- | :--- | :--- |
| Vanathy BALACHANDRAN | vanubala | Frontend and Integration |
| WAICMAN GONCALVES Andres | andresgit763 | Register and Assign Module |
| Christos NASOPOULOS | chris4nas | Authentication & Database |
| Vasileios PANDIS | vasilispandis | Deposit Module and Notification Gateway |
| Raed CHAUDRY | RJawad1223 | Admin Monitor Module |
| Serhii ILLARIONOV | woodstockdelirium | Pickup Module |

## Repository Structure 

```text
SE_Team3_2026/
├── docs/
│   ├── Requirements-Modeling/          # DELIVERABLE 1 : Requirements package, users stories, use cases, diagrams
│   ├── Software-Architecture/          # DELIVERABLE 2 : Modular design, architecture choices, diagrams
├── src/                                # DELIVERABLE 2 : MVP code source
│   ├── backend/
│   │   └── app/
│   │       ├── controllers/   # FastAPI REST routers
│   │       ├── db/            # SQLAlchemy models, session & seed script
│   │       ├── repositories/  # Transactional PostgreSQL data access
│   │       ├── schemas/       # Pydantic request/response DTOs
│   │       ├── security/      # Password hashing, JWT tokens & HMAC PIN primitives
│   │       ├── services/      # Business rules & notifications
│   │       ├── config.py      # Environment settings validation
│   │       └── main.py        # FastAPI application
│   ├── frontend/
│   │   └── src/
│   │       ├── api/           # Typed HTTP transport & REST API clients
│   │       ├── components/    # Reusable UI shells, kiosk steps & admin grids
│   │       ├── context/       # AuthContext & role-based route protection
│   │       ├── pages/         # Login, CourierDashboard, AdminDashboard & Terminal Kiosk
│   │       ├── types/         # Shared TypeScript domain DTOs
│   │       └── App.tsx        # Application router
│   ├── MVP-divison.md
│   ├── README.md              # Running instructions and user flow guide
│   ├── Schemas-Endpoints.md   # Frozen REST API & database contract
├── README.md
└── Team3-Presentation1-Support.pdf
```

## MVP
Please refer to [src/README.md](src/README.md) for the instructions on how to run the MVP.

## Planning

**GitHub Project URL:** https://github.com/users/vanubala/projects/1
