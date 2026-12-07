# Factory Floor Traffic & Bay Interlock System

A full-stack factory traffic-management and bay-interlock simulation built for the **CSI SMART TECH Backend Developer Intern Assessment (V3)**. The application coordinates vehicle queues across multiple junctions, calculates movement priority, models safe signal transitions, simulates controller acknowledgements, and provides an operator dashboard with an audit trail.

> **Safety notice:** This is an assessment/demo simulation. It is not certified for real industrial traffic control and must not be connected to physical traffic lights, PLCs, vehicles, or safety-critical equipment.

## Live Demo

| Component | URL |
|---|---|
| Operator dashboard | https://factory-interlock-console-g9rk.onrender.com |
| FastAPI service | https://factory-interlock-api-g9rk.onrender.com |
| Interactive API documentation | https://factory-interlock-api-g9rk.onrender.com/docs |
| API health check | https://factory-interlock-api-g9rk.onrender.com/health |

The application is deployed on Render. Free-tier services may spin down while idle, so the first request after inactivity can take longer than usual. The current free PostgreSQL database is temporary and has a scheduled expiry; this deployment is intended for assessment demonstration, not long-term data retention.

## Overview

The system models a four-way junction with two opposing movement groups:

- **NS:** North ↔ South
- **EW:** East ↔ West

Vehicles are recorded as arriving at or clearing a junction. Waiting vehicles are grouped by direction and evaluated by a deterministic priority scheduler. When a direction change is requested, the backend follows a clearance sequence and does not update the *actual* signal state until the simulated controller confirms execution with an `ACK`.

The React operator console displays junction status, actual and desired signal states, vehicle queues, scheduling scores, operator controls, simulation results, and filterable event history.

## Key Features

### Vehicle telemetry

- Record vehicle arrival and clearance events.
- Validate event IDs to reject duplicate submissions.
- Validate per-vehicle sequence numbers to reject repeated or out-of-order events.
- Maintain separate NS and EW waiting queues.
- Record accepted telemetry events in the audit history.

Supported vehicle types:

| Vehicle type | Priority value |
|---|---:|
| `EMERGENCY` | 4 |
| `TRUCK` | 3 |
| `FORKLIFT` | 2 |
| `EMPLOYEE_VEHICLE` | 1 |

### Deterministic scheduling

The scheduler calculates a score independently for NS and EW:

```text
Score = 3Q + 5P + 0.1W + 2S
```

Where:

- `Q` = number of vehicles waiting in the direction.
- `P` = highest vehicle priority in that direction.
- `W` = oldest waiting time in seconds, capped at 100 seconds.
- `S` = starvation bonus: `1` when the oldest vehicle has waited at least 30 seconds; otherwise `0`.

The direction with the higher score is selected. If both scores are equal, the scheduler deterministically selects NS. If both queues are empty, no direction is selected.

### Safe signal transitions

The transition service models the following clearance sequence:

1. Request `YELLOW` for the currently active direction when transitioning from GREEN.
2. Wait for controller acknowledgement.
3. Hold the yellow clearance period for **5 seconds**.
4. Request `ALL_RED` and wait for acknowledgement.
5. Hold the all-red clearance period for **2 seconds**.
6. Request GREEN for the selected target direction and wait for acknowledgement.

At startup, or when the junction is already all-red, the process begins by requesting an acknowledged all-red state before requesting GREEN.

The backend tracks **desired signals** separately from **actual signals**. Actual signals are changed only after an accepted controller `ACK`. A `NACK`, `OFFLINE` response, or command timeout moves the junction into `DEGRADED` mode without assuming that an unconfirmed signal command was executed.

### Controller simulation and recovery

- Simulate `ACK`, `NACK`, and `OFFLINE` controller responses.
- Simulate response delay (0–120 seconds) through the controller acknowledgement endpoint.
- Pending commands have a **10-second timeout**.
- Unconfirmed commands are not treated as executed.
- At application startup, interrupted transitions are recovered conservatively: affected junctions are placed in `DEGRADED` mode and pending commands are marked as interrupted.

### Operator dashboard

- Multi-junction selection and junction creation.
- Actual vs. desired signal visualization.
- Current mode, controller status, active phase, and last refresh time.
- NS/EW queue counts and waiting-vehicle details.
- Scheduling scores and selected direction.
- Vehicle arrival and clearance controls.
- Manual movement requests, emergency preemption, and return-to-automatic controls.
- Concurrent stress-test action that submits several vehicle events and a manual request in rapid succession.
- Filterable event history with event-type, direction, and text filters.
- Loading, error, and API-connection states.

The frontend refreshes dashboard data using **short polling every 2.5 seconds**. It does not use WebSockets or Server-Sent Events.

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React 18, JavaScript (JSX), HTML5, CSS3, Vite 5, Fetch API |
| Backend | Python, FastAPI, Uvicorn, Pydantic |
| ORM / data access | SQLAlchemy |
| Local database | SQLite |
| Hosted database | PostgreSQL 18, Psycopg 3 |
| Tests | Pytest, HTTPX |
| Version control | Git, GitHub |
| Hosting | Render |

## Architecture

```mermaid
flowchart TD
    A[Operator] --> B[React Operator Console]
    B -->|REST requests and 2.5 s polling| C[FastAPI]
    C --> D[Telemetry API]
    C --> E[Scheduling API]
    C --> F[Operator Commands API]
    C --> G[Transition and Controller API]
    D --> H[SQLAlchemy ORM]
    E --> I[Deterministic Scheduler]
    F --> J[Per-Junction Lock]
    G --> J
    I --> J
    J --> H
    H --> K[(SQLite locally / PostgreSQL on Render)]
```

### Concurrency strategy

The backend uses an in-memory `threading.Lock` per junction to serialize operations that affect the same junction. Different junctions have separate locks. The Render backend is configured with **one Uvicorn worker** because these locks are process-local and do not coordinate across multiple worker processes or service instances.

This is a single-process concurrency strategy for the assessment simulation. A horizontally scaled production system would need a distributed coordination strategy or database-backed concurrency control.

## Repository Structure

```text
factory-interlock/
├── backend/
│   ├── app/
│   │   ├── api/                 # Junction, telemetry, scheduling, command and transition routes
│   │   ├── domain/              # Scheduler and state-machine logic
│   │   ├── services/            # Transition and controller command lifecycle
│   │   ├── database.py          # SQLite / PostgreSQL connection configuration
│   │   ├── main.py              # FastAPI application and background monitor
│   │   ├── models.py            # SQLAlchemy models
│   │   └── schemas.py           # Pydantic request schemas
│   ├── tests/                   # Backend unit and integration tests
│   └── requirements.txt
├── frontend/
│   ├── src/                     # React application and styles
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   └── vite.config.js
├── render.yaml                  # Render Blueprint
└── README.md
```

## Getting Started Locally

### Prerequisites

- Python 3.10 or later (the project was developed and tested with Python 3.13).
- Node.js and npm.
- Git (optional, for cloning the repository).

### 1. Clone the repository

```bash
git clone https://github.com/talukdertonmoy/factory-interlock.git
cd factory-interlock
```

### 2. Start the backend

From the repository root, in PowerShell:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The backend defaults to a local SQLite database at `backend/factory.db` when `DATABASE_URL` is not set. The database tables are created by the application on startup.

Backend URLs:

- API: http://127.0.0.1:8000
- Swagger UI: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health

### 3. Start the frontend

Open a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173 in your browser. The Vite development proxy forwards `/api` and `/health` requests to the local FastAPI service on port 8000.

## Environment Configuration

### Backend

| Variable | Purpose | Local default / example |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy database connection URL | `sqlite:///./factory.db` when unset |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins | `http://127.0.0.1:5173,http://localhost:5173` when unset |

When `DATABASE_URL` is set to a PostgreSQL URL, the backend uses Psycopg. The connection parser accepts `postgres://` and `postgresql://` forms and converts them to the SQLAlchemy `postgresql+psycopg://` driver form.

### Frontend

| Variable | Purpose | Example |
|---|---|---|
| `VITE_API_BASE_URL` | Base URL used by the frontend for API requests | `https://your-api-host.example/api` |

If `VITE_API_BASE_URL` is not set, the frontend uses `/api`, which is suitable for the local Vite proxy.

## API Reference

The interactive and authoritative API schema is available at:

**https://factory-interlock-api-g9rk.onrender.com/docs**

Main endpoints:

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | API service status |
| `GET` | `/health` | Health check |
| `GET` | `/api/junctions/` | List junctions |
| `POST` | `/api/junctions/` | Create a junction |
| `GET` | `/api/junctions/{junction_id}` | Get junction details and signal state |
| `GET` | `/api/junctions/{junction_id}/schedule` | Calculate NS/EW schedule scores and selected direction |
| `GET` | `/api/junctions/{junction_id}/history` | Retrieve audit history; supports event type, limit, and offset |
| `GET` | `/api/telemetry/queues/{junction_id}` | Retrieve NS/EW queues and queue counts |
| `POST` | `/api/telemetry/events` | Submit a vehicle arrival or clearance event |
| `POST` | `/api/junctions/{junction_id}/transition` | Request an automatic transition based on queue scores |
| `POST` | `/api/junctions/{junction_id}/advance` | Advance a due transition stage (primarily for controlled testing) |
| `POST` | `/api/junctions/{junction_id}/commands` | Submit manual, emergency, or return-to-automatic command |
| `POST` | `/api/controller/ack` | Submit a simulated controller response |

### Example: submit a vehicle arrival

```bash
curl -X POST "http://127.0.0.1:8000/api/telemetry/events" \
  -H "Content-Type: application/json" \
  -d '{
    "event_id": "demo-event-001",
    "junction_id": 1,
    "vehicle_id": "TRUCK-001",
    "vehicle_type": "TRUCK",
    "direction": "NS",
    "event_type": "VEHICLE_ARRIVED",
    "sequence_no": 1,
    "timestamp": "2026-12-07T10:00:00Z"
  }'
```

Use a new `event_id` for each event. The `sequence_no` for a vehicle must increase with each accepted event for that vehicle at the junction. To clear the same vehicle, submit `VEHICLE_CLEARED` using the same vehicle ID and direction with the next sequence number.

## Database Design

The deployed PostgreSQL database contains the following application tables:

- `junctions`
- `junction_states`
- `vehicle_events`
- `vehicle_sequences`
- `vehicle_queues`
- `transition_states`
- `controller_commands`
- `audit_logs`

SQLAlchemy models are shared between local SQLite and hosted PostgreSQL. The database is selected through `DATABASE_URL`, so the frontend and API contract do not change when switching environments.

## Running Tests

From the backend directory with the virtual environment activated:

```powershell
pytest -q
```

The test suite includes state-machine behavior, telemetry ingestion and concurrency scenarios, controller timeouts, and controller failure handling. Run the suite against a disposable test database; do not run destructive tests against the live assessment database.

## Deployment

The root `render.yaml` defines the Render deployment:

- FastAPI backend web service.
- React/Vite static frontend.
- PostgreSQL database.
- `DATABASE_URL` wired from the Render database connection string.
- `CORS_ORIGINS` set to the deployed frontend origin.
- `VITE_API_BASE_URL` set to the deployed backend API base URL.
- One backend worker to preserve the in-process per-junction locking strategy.

For a new deployment, connect the GitHub repository to Render and create a Blueprint from `render.yaml`. Review resource plans and environment settings in the Render Dashboard before applying changes.

## Known Limitations

- The controller is simulated; there is no physical PLC, traffic-light, sensor, or hardware adapter.
- Dashboard updates use 2.5-second polling rather than WebSockets or Server-Sent Events.
- The frontend does not expose a dedicated pending-controller-command listing endpoint. Some subsequent controller command IDs must be supplied manually when testing the simulated acknowledgement flow.
- Per-junction locks are in-memory and process-local. The backend is therefore configured as a single worker; this is not a distributed locking design.
- The deployed Render free PostgreSQL plan is temporary and has an expiry date. Export any assessment data that must be retained and move to a persistent database plan for long-term use.
- The application has no user authentication or role-based access control and should be treated as a public assessment demo only.

## Author

**Tonmoy Talukder**  
BSc in Data Science  
University of Liberal Arts Bangladesh

- GitHub: https://github.com/talukdertonmoy
- Project repository: https://github.com/talukdertonmoy/factory-interlock

---

*Built as a full-stack factory traffic and bay-interlock simulation for a backend engineering assessment.*
