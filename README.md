# Alexa SNA

**A private, local-first personal AI assistant**, called **Alexa** for short. Alexa holds natural conversations, remembers what matters to you, manages tasks, plans your day and follows up on progress. It runs on your own computer with a small open-source AI model, so it needs no paid AI subscription.

> **Status:** early development. Login, memory, tasks with priorities, day planning, reminders, hands-free voice and YouTube control work. iPhone access is next. See [TASKS.md](TASKS.md) for progress and [PROJECT_PLAN.md](PROJECT_PLAN.md) for the full design.

## Features (roadmap)

| Feature | Status |
|---|---|
| App foundation (API, database, responsive UI) | ✅ Done |
| Chat with a local AI model (Ollama), streaming, saved history | ✅ Done |
| Calendar, tasks and reminders (Windows notifications, follow-ups, recurring) | ✅ Done |
| Approval cards: Alexa asks "Kya mein ye kaam kar loon?" before every action | ✅ Done |
| Open YouTube searches and websites (after approval) | ✅ Done |
| Hands-free voice: always listening, "mute" / "Alexa suno", natural Microsoft voices | ✅ Done |
| YouTube: "search karo" → numbered list → "teesra wala chala do"; volume, pause, next | ✅ Done |
| Smart cloud brain (free Groq key) with automatic fallback to the local model | ✅ Done (needs your key) |
| Desktop app window (Edge app mode), opens at login | ✅ Done |
| Run 24/7 (auto-start + auto-restart) | ✅ Script ready |
| Login (single owner password, sessions, lockout after wrong guesses) | ✅ Done |
| Memory: "yaad rakhna ke …", forget, search, Memory page, export; sensitive items never sent to any AI | ✅ Done |
| Tasks: priority, category, duration, edit, history | ✅ Done |
| Day planning ("kal ka plan banao"), rescheduling, quiet hours, evening planning prompt | ✅ Done |
| Web answers: looks things up (DuckDuckGo), else answers from the cloud model, else opens Google | ✅ Done |
| Talk over Alexa to interrupt her; replies start speaking sentence by sentence | ✅ Done |
| Daily database backup (`data/backups`, last 7 kept) | ✅ Done |
| iPhone access (PWA over Tailscale) | ⏳ Milestone 6 |
| Private offline voice (Whisper) | ⏳ Milestone 7 |

## Architecture at a glance

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy 2, Alembic, SQLite
- **Frontend:** React + TypeScript + Vite (served by FastAPI in production, so the app uses a single port)
- **AI:** a free cloud model (Groq) when a key is set, otherwise a local model through Ollama, behind a provider abstraction
- **Principle:** the database is the source of truth, and reminders and schedules are run by deterministic code, never by the LLM.

Details: [docs/architecture.md](docs/architecture.md).

## Prerequisites

- **Python 3.11 or newer**: <https://www.python.org/downloads/>
- **Node.js 20 or newer** (with npm): <https://nodejs.org/>
- **Git**
- **Ollama**: <https://ollama.com/download> (Windows: `winget install Ollama.Ollama`)
- About 500 MB of disk space for dependencies, plus about 1.3 GB for the default model

### Set up the AI model

```powershell
ollama pull qwen3:1.7b
```

On a laptop with a small C: drive, set `OLLAMA_MODELS` (a user environment variable) to a folder on another drive **before** pulling. Restart Ollama afterwards. To use a different model, pull it and set `ALEXA_AI_MODEL` in `.env`.

Check that the model runs well on your machine:

```powershell
cd backend
.\.venv\Scripts\python.exe tools\benchmark_model.py qwen3:1.7b
```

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
| `ALEXA_HOST` | `127.0.0.1` | Bind address. Keep it local; remote access goes through Tailscale. |
| `ALEXA_PORT` | `8000` | Backend port |
| `ALEXA_DATABASE_URL` | `sqlite:///<project>/data/alexa.db` | Database location |
| `ALEXA_TIMEZONE` | `Asia/Karachi` | Your IANA timezone |
| `ALEXA_LOG_LEVEL` | `INFO` | Logging verbosity |
| `ALEXA_SCHEDULER_INTERVAL_SECONDS` | `20` | How often reminders are checked |
| `ALEXA_FOLLOW_UP_MINUTES` | `30` | When Alexa asks "did you do it?" |
| `ALEXA_MISSED_AFTER_MINUTES` | `120` | Late reminders (laptop asleep) are shown as missed |
| `ALEXA_DESKTOP_NOTIFICATIONS` | `true` | Windows toast notifications |
| `ALEXA_CLOUD_API_KEY` | (none) | Free Groq key for the smart cloud model |
| `ALEXA_CLOUD_MODEL` / `ALEXA_CLOUD_BACKUP_MODEL` | `openai/gpt-oss-120b` / `openai/gpt-oss-20b` | Main cloud model; backup used while the main one is rate-limited |
| `ALEXA_AUTH_ENABLED` | `true` | Require the login password |
| `ALEXA_BACKUP_ENABLED` | `true` | Daily copy of the database to `data/backups` |

Planning times (your day, breaks, quiet hours, evening planning prompt) are set in **Settings → Planning & quiet hours**.

## Login

The first time you open Alexa, it asks you to choose a password. This only works on the computer running Alexa. The password is stored as a scrypt hash; sessions last 30 days and are logged out on every other device when you change the password. After 5 wrong guesses, login is locked for a minute (doubling, up to 15 minutes).

Forgot it? In the `backend` folder run `.venv\Scripts\python.exe -m app.modules.auth.reset`. That removes only the password; your tasks, memories and chats stay.

Your data lives in `data/`, which is git-ignored. Never commit `.env` or `data/`.

## Run Alexa 24/7

Reminders only fire while Alexa is running. To start it automatically at login and restart it if it crashes:

```powershell
.\scripts\install-autostart.ps1     # creates a Scheduled Task "Alexa SNA" for your user (no admin)
.\scripts\uninstall-autostart.ps1   # removes it
```

Logs go to `data\logs\alexa.log`. A sleeping or shut-down laptop cannot fire reminders; anything missed is shown when it wakes up.

## Desktop app

```powershell
.\scripts\install-desktop-app.ps1     # "Alexa" on Desktop + Start menu, opens at login (-NoStartup to skip)
.\scripts\uninstall-desktop-app.ps1   # remove the shortcuts
```

Alexa opens in its own Microsoft Edge window (separate profile in `data\edge-profile`). Allow the microphone once, then press 🎤 once: from then on Alexa keeps listening, also after restarts.

## Smarter understanding (free cloud brain)

1. Create a free key at <https://console.groq.com/keys>.
2. Put it in `.env` (never share it or commit it): `ALEXA_CLOUD_API_KEY=gsk_...`
3. Run `.\scripts\restart-alexa.ps1`.

With the key, a large model (default `openai/gpt-oss-120b`) understands your requests and writes replies. Your messages, upcoming task list and the non-sensitive memories relevant to the message are sent to Groq; memories marked 🔒 sensitive never are. Groq lists the same limits for gpt-oss-120b and gpt-oss-20b (30 requests and 8K tokens per minute, 1K requests per day; check your own plan on Groq's rate-limits page). Each model has its own quota, so when the big one hits its limit Alexa switches to `openai/gpt-oss-20b`, and only then to the local model.

## Using it

Type or speak (🎤) in Chat, in English or Roman Urdu:

- "kal 10 baje research paper karna hai" → approval card → task + reminder
- "aaj kya karna hai?" → today's tasks, straight from the database
- "youtube pe Atif Aslam ke songs search karo" → numbered list → "teesra wala chala do" → plays
- "awaz kam karo", "volume 40 kar do", "pause karo", "agla song" → done directly
- "mute" / "chup ho jao" → Alexa stops listening; "Alexa suno" / "ab mujhe suno" → listens again
- While music plays, start commands with "Alexa, …" so song lyrics aren't taken as commands
- "yaad rakhna ke ammi ka birthday 5 march ko hai" → card → saved; "chai wali baat bhool jao"; "tumhe mere baare mein kya yaad hai?"
- "kal research paper likhna hai 2 ghante, important hai" → then "kal ka plan banao subah 9 baje se" → plan card → reminders for each task
- "research paper wala kaam kal 4 baje kar do" → reschedule card
- "Quaid-e-Azam kab paida hue?" → short answer (with source when found online)
- Start talking while Alexa speaks and she stops to listen (switch off in Settings if loud speakers trigger it)

Small, harmless things (volume, playback, playing a video you picked) happen directly. Anything important (adding or moving tasks, plans, saving or forgetting memories, opening a website) shows a card and waits for **"haan"** (spoken or the button); **"nahi"** cancels.

Voice uses your browser's speech engine. In Chrome and Edge your audio is sent to Google/Microsoft for recognition.

## API

- `GET /api/health`: application and database status
- `GET /api/ai/status`: whether Ollama is reachable and the model is installed
- `GET|POST /api/chat/conversations`, `GET|DELETE /api/chat/conversations/{id}`
- `POST /api/chat/conversations/{id}/messages`: send a message; the reply streams back as Server-Sent Events
- `GET|POST /api/tasks`, `GET|PATCH|DELETE /api/tasks/{id}`, `POST /api/tasks/{id}/complete|skip|reopen|snooze`
- `GET /api/actions`, `POST /api/actions/{id}/approve|reject`: approval queue
- `GET /api/notifications`, `POST /api/notifications/{id}/read`, `POST /api/notifications/read-all`
- `GET /api/auth/status`, `POST /api/auth/setup|login|logout|password`
- `GET|POST /api/memories`, `PATCH|DELETE /api/memories/{id}`, `GET /api/memories/export`
- `GET /api/tasks/{id}/events`: task history; `GET /api/tasks?priority=&category=&q=` filters
- `GET|PATCH /api/preferences`, `GET /api/plans?day=`, `POST /api/plans/propose`
- Everything except health and the login endpoints needs the session cookie (401 "Login required")
- All non-GET requests need the header `X-Alexa-Client` (blocks cross-site requests from other web pages)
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
