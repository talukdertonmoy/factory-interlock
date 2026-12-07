# Factory Floor Traffic & Bay Interlock System

CSI SMART TECH Backend Developer Intern Assessment V3.

## Project
- `backend/`: FastAPI API, SQLAlchemy persistence, scheduling and interlock state machine.
- `frontend/`: React + Vite operator console.
- `postman/`: API collection, if included in this repository.
- `docs/`: API and assessment notes, if included in this repository.

## Local development
Backend:
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend:
```powershell
cd frontend
npm install
npm run dev
```

## Deployment
The root `render.yaml` defines a free Render demo stack: FastAPI API (one worker), React/Vite static operator console, and Render PostgreSQL.

**Free-tier warning:** Render free PostgreSQL expires 30 days after creation. Free web services may spin down while idle. This is for an assessment/demo, not production or long-term data retention. See https://render.com/docs/free.

API health endpoint: `/health`; API docs: `/docs`.
