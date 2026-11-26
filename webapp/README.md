# MMM Lab app

## Start the API

The API uses the existing PostgreSQL settings (DB_HOST, DB_PORT, DB_NAME,
DB_USER, DB_PASSWORD) and database repositories. For local development, set a
session secret in the current PowerShell terminal:

```powershell
$env:SESSION_SECRET = python -c "import secrets; print(secrets.token_urlsafe(48))"
uv run uvicorn src.api.app:app --reload --port 8000
```

Fits (step 4) run in a separate worker process: start `uv run python -m src.worker` in another terminal, otherwise a queued fit never starts.

Run those commands from the repository root. The generated key changes between
terminals, so a restart with a new key signs out existing sessions. Deployments
should set a stable random secret and COOKIE_SECURE=true behind HTTPS.

The FastAPI server runs at http://127.0.0.1:8000; its interactive docs are at
http://127.0.0.1:8000/docs. The PostgreSQL users, projects, datasets, models,
model_metrics, model_roi, and pipeline_runs tables must exist.

## Start the React app

In another terminal:

```powershell
cd webapp
npm run dev
```

Open http://localhost:5173/. After login, the app opens /dashboard. The Vite
development server forwards /api requests to the backend on port 8000.

The API includes POST /api/auth/register, POST /api/auth/login,
GET /api/auth/me, POST /api/auth/logout, GET /api/health, and
GET /api/dashboard/overview. The dashboard endpoint returns records scoped to
the authenticated user. Passwords use the existing PBKDF2 repository; sessions
use a signed HttpOnly cookie. Google OAuth and email verification are not configured.
