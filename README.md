# AURA AI

**A private, local-first personal AI assistant.** AURA holds natural conversations, remembers what matters to you, manages tasks, plans your day and follows up on progress. It runs on your own computer with a small open-source AI model, so it needs no paid AI subscription.

> **Status:** early development (Milestone 1 - Foundation complete). See [TASKS.md](TASKS.md) for progress and [PROJECT_PLAN.md](PROJECT_PLAN.md) for the full design.

## Features (roadmap)

| Feature | Status |
|---|---|
| App foundation (API, database, responsive UI) | ✅ Done |
| Chat with a local AI model (Ollama) | ⏳ Milestone 2 |
| Persistent, user-controlled memory | ⏳ Milestone 3 |
| Natural-language task management | ⏳ Milestone 4 |
| Daily planning, reminders and check-ins | ⏳ Milestone 5 |
| iPhone access (PWA over Tailscale) | ⏳ Milestone 6 |
| Voice | ⏳ Milestone 7 |

## Architecture at a glance

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy 2, Alembic, SQLite
- **Frontend:** React + TypeScript + Vite (served by FastAPI in production, so the app uses a single port)
- **AI:** a local model through Ollama, behind a provider abstraction (coming in Milestone 2)
- **Principle:** the database is the source of truth, and reminders and schedules are run by deterministic code, never by the LLM.

Details: [docs/architecture.md](docs/architecture.md).

## Prerequisites

- **Python 3.11 or newer**: <https://www.python.org/downloads/>
- **Node.js 20 or newer** (with npm): <https://nodejs.org/>
- **Git**
- About 500 MB of disk space for dependencies (AI models come later and are about 1–2 GB each)

> **Windows note:** if Smart App Control is enabled, it may block launchers such as `pip.exe`. All commands in this project use `python -m <tool>` instead, which works.

## Quick start (Windows PowerShell)

```powershell
# 1. Install dependencies and create .env (safe to re-run)
.\scripts\setup.ps1

# 2. Run in development mode (backend window + frontend)
.\scripts\dev.ps1
#    -> open http://localhost:5173
```

Run it the way you would day to day (one process, with the built frontend):

```powershell
.\scripts\start.ps1 -Build
#    -> open http://127.0.0.1:8000
```

### Manual commands

```powershell
# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --reload --reload-dir app --port 8000

# Frontend (second terminal)
cd frontend
npm install
npm run dev
```

macOS / Linux: use `.venv/bin/python` instead of `.\.venv\Scripts\python.exe`.

## Running tests

```powershell
# Backend
cd backend
.\.venv\Scripts\python.exe -m pytest

# Frontend
cd frontend
npm test
npm run typecheck
```

## Configuration

Settings are read from `.env` in the project root (created from [.env.example](.env.example) by the setup script). Every variable has a safe default. Key settings:

| Variable | Default | Purpose |
|---|---|---|
| `AURA_HOST` | `127.0.0.1` | Bind address. Keep it local; remote access goes through Tailscale. |
| `AURA_PORT` | `8000` | Backend port |
| `AURA_DATABASE_URL` | `sqlite:///<project>/data/aura.db` | Database location |
| `AURA_TIMEZONE` | `Asia/Karachi` | Your IANA timezone |
| `AURA_LOG_LEVEL` | `INFO` | Logging verbosity |

Your data lives in `data/`, which is git-ignored. Never commit `.env` or `data/`.

## API

- `GET /api/health`: application and database status
- Interactive API docs (development only): <http://127.0.0.1:8000/api/docs>

## Project layout

```
backend/    FastAPI app (app/), migrations, tests
frontend/   React + Vite app
scripts/    PowerShell helpers (setup, dev, start)
docs/       Architecture and design notes
data/       Local database and logs (git-ignored)
```

## License

Not yet chosen; it will be decided before the first public release.
