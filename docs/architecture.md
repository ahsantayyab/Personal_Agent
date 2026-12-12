# Architecture

This document explains how AURA AI is built today and the rules every new feature must follow. For the full plan and roadmap, see [PROJECT_PLAN.md](../PROJECT_PLAN.md).

## Shape: a modular monolith

AURA runs as **one Python process** (FastAPI + Uvicorn) that:

1. serves the JSON API under `/api/*`
2. serves the built React app for every other path
3. (from Milestone 5) runs a background scheduler loop for reminders

There are no microservices or message brokers. On an 8 GB laptop every process costs RAM, and a single user does not need them. Modules are kept separate in the code so they could be split out later.

```
Browser ──HTTPS──► FastAPI (127.0.0.1:8000)
                    ├── /api/*            routers → services → SQLite
                    ├── /assets/*, files  built frontend (frontend/dist)
                    └── /* (other paths)  index.html (client-side routes)
```

The dev servers measured on the target laptop: backend ~80 MB RAM, Vite dev server ~100 MB.

## Backend layout (`backend/app`)

| Path | Role |
|---|---|
| `main.py` | `create_app(settings)` factory: wires settings, DB engine, routers, frontend |
| `core/config.py` | `Settings` (pydantic-settings). Reads `AURA_*` environment variables and `.env`. |
| `core/logging.py` | Logging setup plus a filter that masks `password=`, `token=` and similar values |
| `db/base.py` | SQLAlchemy `Base` with a constraint naming convention |
| `db/session.py` | Engine creation (SQLite: WAL, foreign keys, busy timeout) and the `get_db` dependency |
| `db/migrate.py` | Runs Alembic `upgrade head` at startup |
| `db/models.py` | Imports all model modules so Alembic autogenerate can see them |
| `frontend.py` | Serves the SPA build safely (blocks path traversal; `/api/*` never returns HTML) |
| `modules/<domain>/` | One folder per feature: `models.py`, `schemas.py`, `service.py`, `router.py` |

### Rules for modules

- **Routers** handle HTTP only: validation through Pydantic schemas, auth, status codes.
- **Services** hold the business logic and are plain Python that can be tested without HTTP.
- **Models** are the SQLAlchemy tables. Each schema change ships with an Alembic migration.
- Modules call each other through services, never through each other's tables.

### Why the app factory (`create_app`)?

Tests build an app with their own `Settings` (a temporary database, no `.env`), so tests never touch your real data. Uvicorn runs with `--factory`.

## Database

- SQLite file at `data/aura.db` in WAL mode (readers don't block writers, and it is crash-safe).
- **Alembic** owns the schema. Migrations run automatically on startup (`AURA_AUTO_MIGRATE=true`) and use batch mode so `ALTER TABLE` works on SQLite.
- Times are stored in UTC and converted using `AURA_TIMEZONE` for display and scheduling.
- Switching to PostgreSQL later means changing `AURA_DATABASE_URL` and installing a driver.

Create a migration after changing models:

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "add tasks table"
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Always read the generated migration before committing it.

## Frontend layout (`frontend/src`)

| Path | Role |
|---|---|
| `api/` | Typed fetch wrapper (`apiGet`) with timeout and error handling, one file per resource |
| `hooks/` | `useHealth` (polls `/api/health`), `useHashRoute` (tiny router) |
| `components/` | Shared UI (NavBar, StatusBadge, Icon) |
| `pages/` | One component per section |
| `routes.tsx` | Navigation sections, in one place |
| `styles/global.css` | Design tokens (light and dark), responsive layout |

Layout: a sidebar on screens 768 px and wider, and a bottom tab bar on phones, respecting iPhone safe areas. Inputs use 16 px text so iOS Safari doesn't zoom in when they are focused.

In development, Vite (port 5173) proxies `/api` to FastAPI (port 8000), so the browser always talks to a single origin, just as in production.

## Upcoming architecture (summary)

- **AI provider abstraction** (Milestone 2): `AIProvider` interface; Ollama first; a fake provider for tests.
- **The LLM proposes, code validates, the user confirms:** the model returns structured JSON proposals, which are validated with Pydantic and carried out by services.
- **Scheduler** (Milestone 5): a `reminders` table plus a polling worker. It is restart-safe and never depends on the LLM.
- **Auth** (end of Milestone 2): a single owner, scrypt password hash, server-side sessions, HttpOnly cookies.
