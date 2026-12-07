# Factory Interlock Operator Console

A React + Vite frontend for the Factory Floor Traffic & Bay Interlock System assessment.

## Features

- Junction switching and dynamic junction creation.
- Live polling of junction state, queues, scheduling scores, and audit history (2.5-second refresh interval).
- Intersection visualization showing controller-confirmed actual signals alongside desired signals.
- Vehicle arrival and clearance telemetry forms.
- Manual green requests, automatic scheduling requests, emergency preemption, and return-to-automatic commands.
- Controller ACK, NACK, OFFLINE, and delayed ACK simulation.
- One-click concurrent stress test that submits four vehicle-arrival events and one manual command rapidly, then requests emergency preemption if the emergency arrival was accepted.
- Filterable audit history by event type, direction, and text search.
- Loading, disabled-action, connection, and API-error states.

## Requirements

- Node.js 18 or newer
- npm
- The FastAPI backend running at `http://127.0.0.1:8000`

## Run locally on Windows (PowerShell)

1. Open a terminal in this `frontend` folder.
2. Install dependencies:

   ```powershell
   npm install
   ```

3. Start the backend in a separate terminal, from your backend folder:

   ```powershell
   python -m uvicorn app.main:app --reload
   ```

4. Start the frontend:

   ```powershell
   npm run dev
   ```

5. Open the URL printed by Vite, normally `http://127.0.0.1:5173`.

The Vite development server proxies `/api` and `/health` to `http://127.0.0.1:8000`. This avoids requiring CORS configuration changes to the backend for local development.

## Backend endpoints used

- `GET /api/junctions/`
- `POST /api/junctions/`
- `GET /api/junctions/{junction_id}`
- `GET /api/junctions/{junction_id}/schedule`
- `GET /api/junctions/{junction_id}/history`
- `GET /api/telemetry/queues/{junction_id}`
- `POST /api/telemetry/events`
- `POST /api/junctions/{junction_id}/transition`
- `POST /api/junctions/{junction_id}/commands`
- `POST /api/controller/ack`
- `GET /health`

## Controller command ID limitation

The backend API shown in the assessment/project does not expose a GET endpoint for listing pending controller commands. The console captures command IDs returned directly by transition/command requests. If a later background transition creates a new command, copy its ID from the API response/log and paste it into the Controller Adapter field before sending the simulated response.

## Telemetry sequence numbers

The console generates a unique event ID and timestamp for each telemetry submission. Sequence numbers are entered by the operator and incremented after a successful submission in the current page session. For an existing vehicle, use the next sequence number expected by the backend; the current API does not expose each vehicle's last accepted sequence number.

## Concurrent stress test

The stress-test button sends four vehicle arrivals (TRUCK, EMERGENCY, FORKLIFT, EMPLOYEE_VEHICLE) and one manual green request concurrently. After those responses finish, it requests emergency preemption if the emergency arrival succeeded. The result panel shows accepted and rejected requests returned by the backend. Rejected requests are not treated as frontend failures; they may represent backend arbitration or validation outcomes.

## Build for production

```powershell
npm run build
```

Vite writes the production build to `dist/`. When deploying the built frontend separately from FastAPI, set `VITE_API_BASE_URL` to the API prefix URL for your deployment and configure the backend's CORS policy for the frontend origin. No backend files are changed by this frontend package.
