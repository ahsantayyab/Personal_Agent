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

## AI layer (`backend/app/ai`)

| File | Role |
|---|---|
| `provider.py` | `AIProvider` interface (`stream_chat`, `status`) plus errors whose messages are safe to show users |
| `ollama.py` | Ollama implementation: streams `/api/chat` (NDJSON) and sends `think: false` (faster on CPU) |
| `fake.py` | Scripted provider used by all tests, so tests never need a model |
| `registry.py` | Builds the provider from settings; `get_ai_provider` FastAPI dependency |
| `prompts.py` | Short system prompt with the current local date and time |

**Chat request flow:** the router saves the user message, then builds the prompt (system prompt, the last `AURA_AI_HISTORY_MESSAGES` usable messages, and the new message) and streams Server-Sent Events: `user_message`, then `token`… and finally `done` or `error`. The assistant reply is saved when the stream ends, using its own DB session. If the client disconnects (Stop button), the partial text is saved with status `interrupted`. Replies with status `error` are never sent back to the model as history.

**Windows dev note:** stopping uvicorn's reloader process can leave its worker running and holding port 8000. Stop the whole process tree (close the window, or `taskkill /T /F /PID <window pid>`). The reloader also doesn't notice brand-new migration files, so restart the backend after adding a migration.

## Assistant, actions and reminders

**Rule: the LLM proposes, code validates, you confirm, services execute.**

1. `app/assistant/intents.py` decides what a message is (add task, list tasks, YouTube, open site, chat) with plain rules, not the model.
2. `app/assistant/timeparse.py` turns "kal 10 baje" / "2 ghante baad" into a datetime with plain rules. The model never computes dates.
3. The model only tidies wording (task title, search query) through `complete_json`; its output is cleaned again, and rule-based fallbacks run if it fails.
4. The proposal becomes a `pending_actions` row and an approval card in chat. Nothing runs until `POST /api/actions/{id}/approve`.
5. An executor (`app/modules/actions/executors.py`) runs the frozen, re-validated payload and then **verifies** it (for example, re-reads the task and its reminder from the database). There is no generic "run a command" executor.

**Reminders** live in the `reminders` table. `app/scheduler/worker.py` polls every 20 s in the FastAPI lifespan, so the model is never responsible for timing. Each due reminder creates a `notifications` row and a Windows toast (PowerShell WinRT, data passed as base64 JSON, so text can't inject script). The start reminder schedules a follow-up; a reminder more than 2 h late (laptop asleep) is marked "missed". Recurring tasks spawn the next occurrence when completed or skipped.

**Times** are stored as UTC. SQLite drops the offset, so always convert with `as_utc()` before comparing.

**Security (local):** the server binds to 127.0.0.1, `TrustedHostMiddleware` rejects unknown Host headers (DNS rebinding), and every non-GET `/api/` request needs `X-AURA-Client` (a web page on another site cannot add custom headers without a CORS preflight, which is not allowed). Real login comes before any remote access.

**24/7:** `scripts/run-forever.ps1` restarts the server with back-off; `install-autostart.ps1` registers it as a per-user logon Scheduled Task.

## Hands-free voice and the cloud brain

- **Brain:** `app/ai/cloud.py` talks to any OpenAI-compatible API (default Groq). `FallbackProvider` tries it first and switches to Ollama if it fails before replying. Without `AURA_CLOUD_API_KEY`, only Ollama is used.
- **Understanding:** `app/assistant/understand.py` asks the cloud model to classify a message into a fixed set of intents (JSON). `intent_from_json` validates every field (range checks, http(s) only, "confirm" only when a card is waiting). Short unambiguous commands (volume, "haan", "teesra wala") go through the rules first for speed. If the cloud is unavailable, the rules decide.
- **Direct vs approval:** executors marked `auto` (YouTube list, play a video, media keys) run immediately through `action_service.run_now` and are still recorded in `pending_actions`. Everything else waits for approval.
- **Media keys:** `app/modules/desktop/media.py` sends the Windows volume / play-pause / next keys (`keybd_event`), which control whatever is playing, including YouTube in the browser.
- **YouTube:** `app/modules/desktop/youtube.py` uses yt-dlp's search (no API key, nothing downloaded). The last list is read back from the `youtube_results` action, so "teesra wala" works across restarts.
- **Voice (frontend):** `hooks/voice.tsx` runs continuous Web Speech recognition that restarts itself, pauses while speaking, and handles mute/unmute and the wake word locally (`lib/voiceCommands.ts`). The desktop window is Edge in app mode (`scripts/open-aura.ps1`) with its own profile, so the mic permission and autoplay apply to AURA only.

## Upcoming architecture (summary)

- **The LLM proposes, code validates, the user confirms:** the model returns structured JSON proposals, which are validated with Pydantic and carried out by services.
- **Scheduler** (Milestone 5): a `reminders` table plus a polling worker. It is restart-safe and never depends on the LLM.
- **Auth** (end of Milestone 2): a single owner, scrypt password hash, server-side sessions, HttpOnly cookies.
