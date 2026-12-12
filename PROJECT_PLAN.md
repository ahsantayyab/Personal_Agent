# Alexa SNA — Project Plan

> Status: **Approved** (2026-12-12). Milestones 1–5 implemented (see [TASKS.md](TASKS.md)); the project is now called **Alexa SNA** ("Alexa").
> Last updated: 2026-12-12

---

## 1. Project Overview

Alexa SNA is an open-source, privacy-first personal AI assistant that runs on the user's own hardware. It holds natural conversations, remembers useful personal context, manages tasks, plans the user's day, sends reminders and follows up on progress. Users can reach it from a phone (PWA) or a computer.

**Design goals**

| Goal | What it means in practice |
|---|---|
| Local-first | The AI model runs locally (Ollama). It needs no paid cloud AI subscription. |
| Reliable | Reminders and schedules come from deterministic code and the database. They never depend on the LLM. |
| Private | Personal data stays on the host machine. Remote access goes over a private network (Tailscale). |
| Lightweight | The whole stack must run comfortably on an 8 GB RAM laptop with integrated graphics. |
| Modular | The AI provider, the database, notification channels and voice engines can each be swapped. |
| Open source | Clean code, documented setup, example config, and no secrets in the repo. |

**What the LLM is (and is not) responsible for**

- ✅ Understanding what the user means, extracting structured data (tasks, dates, preferences), writing natural replies, and asking follow-up questions.
- ❌ Executing scheduled jobs, deciding when reminders fire, being the source of truth for data, or changing data without validation.

The core rule is: **the LLM proposes, code validates, the user confirms, and the services execute.**

---

## 2. Environment Inspection Results (2026-12-12)

| Item | Found | Status |
|---|---|---|
| OS | Windows 11 Pro Education 10.0.26300, 64-bit | ✅ |
| CPU | AMD Ryzen 5 7430U (6 cores / 12 threads) | ✅ Good for CPU inference of small models |
| RAM | **7.4 GB usable, ~1 GB free** while Chrome and VS Code are open | ⚠️ Main constraint |
| GPU | AMD Radeon integrated (shared memory) | ⚠️ Not usable for practical LLM acceleration. Plan for CPU inference. |
| Disk C: | **33.8 GB free** | ⚠️ Keep models off C: |
| Disk D: | 106 GB free | ✅ Use for the project and for model storage |
| Timezone | Pakistan Standard Time (UTC+5) | ✅ Used as the default user timezone |
| Python | 3.11.2 (default), 3.14.4 (via `py -3.14`) | ✅ Use **3.11** for wheel compatibility |
| pip | `pip.exe` is **blocked** by Application Control. `python -m pip` works. | ⚠️ See §8.1 |
| venv | Creating a venv and running its Python works | ✅ |
| SQLite | 3.39.4 (bundled with Python) | ✅ Supports FTS5 and JSON |
| Node.js | v24.14.0 | ✅ |
| npm | 11.9.0 | ✅ |
| Git | 2.53.0, global user configured | ✅ |
| VS Code | Installed | ✅ |
| winget | Present | ✅ |
| Ollama | Installed (qwen3:1.7b) | ✅ Milestone 2 |
| Tailscale | Not installed | ⏳ Needed in Milestone 6 |
| ffmpeg | Not installed | ⏳ Possibly needed in Milestone 7 (voice) |
| Docker | Not installed | ✅ Not needed: we deliberately avoid it to save RAM |
| Workspace | Empty, not a git repository | ⏳ `git init` during setup |

**Smart App Control is enabled (enforcing).** It blocks unsigned or unknown `.exe` files. This is why `pip.exe` failed. The same applies to other console-script launchers that pip generates, such as `uvicorn.exe`, `pytest.exe` and `alembic.exe`. **The project therefore always runs tools as `python -m <tool>`**, which works because `python.exe` is signed. ✅ Verified: compiled extensions (`pydantic-core`, SQLAlchemy) and the native frontend tooling (TypeScript 7, Vite 8 / Rolldown) all run.

---

## 3. System Architecture

### 3.1 High-level diagram

```
 ┌───────────────────────┐        ┌────────────────────────────┐
 │ iPhone 13 Pro (PWA)   │        │ Browser on laptop / Mac    │
 │ Safari, Home Screen   │        │                            │
 └──────────┬────────────┘        └─────────────┬──────────────┘
            │  HTTPS over Tailscale (private tailnet)
            └───────────────┬──────────────────┘
                            ▼
 ┌──────────────────────────────────────────────────────────────────┐
 │                 Windows laptop (always-on host)                  │
 │                                                                  │
 │  tailscale serve (HTTPS, valid *.ts.net cert) ─► 127.0.0.1:8000  │
 │                                                                  │
 │  ┌────────────────── FastAPI process (one app) ────────────────┐ │
 │  │  Static frontend (built React PWA)                          │ │
 │  │  /api/*  REST + streaming endpoints                         │ │
 │  │                                                             │ │
 │  │  ┌──────────┐ ┌─────────┐ ┌────────┐ ┌──────────┐           │ │
 │  │  │  Chat /  │ │ Memory  │ │ Tasks  │ │ Planning │           │ │
 │  │  │Orchestr. │ │ service │ │service │ │ service  │           │ │
 │  │  └────┬─────┘ └────┬────┘ └───┬────┘ └────┬─────┘           │ │
 │  │       │            │          │           │                 │ │
 │  │  ┌────▼─────────┐  │   ┌──────▼───────────▼───┐ ┌──────────┐│ │
 │  │  │ AI provider  │  │   │ Scheduler worker     │►│Notifier  ││ │
 │  │  │ abstraction  │  │   │ (deterministic loop) │ │channels  ││ │
 │  │  └────┬─────────┘  │   └──────────┬───────────┘ └────┬─────┘│ │
 │  └───────┼────────────┼──────────────┼──────────────────┼──────┘ │
 │          │            ▼              ▼                  │        │
 │          │     ┌───────────────────────────┐            │        │
 │          │     │ SQLite (data/alexa.db)     │            │        │
 │          │     │ source of truth           │            │        │
 │          │     └───────────────────────────┘            │        │
 │          ▼                                              ▼        │
 │  Ollama (127.0.0.1:11434)                 Web Push / Telegram /  │
 │  small quantized model                    email (opt-in)         │
 └──────────────────────────────────────────────────────────────────┘
```

### 3.2 Components and responsibilities

| Component | Responsibility | Depends on |
|---|---|---|
| **Frontend (PWA)** | Chat UI, task list, schedule view, memory manager, settings. Mobile-first. | REST API |
| **API layer** (`routers`) | HTTP endpoints, input validation (Pydantic), authentication checks. No business logic. | Services |
| **Chat orchestrator** | Builds the prompt from the conversation, relevant memories and today's tasks. Calls the model, streams the reply, and extracts structured *proposals* (new task, memory to save, schedule change). | AI provider, Memory, Tasks |
| **AI provider abstraction** | One interface (`chat`, `stream_chat`, `embed`, `structured_output`). The Ollama implementation comes first. More providers can be added later without touching other modules. | Ollama HTTP API |
| **Memory service** | Stores, retrieves, edits and deletes memories by category. Retrieval is separate from the LLM: it is a database and search query. | DB |
| **Task service** | Task CRUD, priorities, due dates, recurrence and status history. | DB |
| **Planning service** | Deterministic schedule builder: turns tasks, durations, priorities, start time and breaks into time blocks. Runs the approve, edit and reschedule workflow. The LLM only gathers input and explains the result. | Tasks, DB |
| **Scheduler worker** | A background loop inside the FastAPI process. Every ~30 s it reads due `reminders` rows from the DB, sends them through the notifier and marks them sent. It survives restarts and catches up on missed reminders. | DB, Notifier |
| **Notifier** | One interface over channels: in-app (first), Web Push (iOS PWA), and later Telegram or email if you opt in. Honors quiet hours and frequency limits. | Channel adapters |
| **Auth** | Single-owner account, password hashing, server-side sessions, HttpOnly secure cookies, rate-limited login. | DB |
| **Voice (later)** | Speech-to-text and text-to-speech adapters behind an interface (browser-native or local Whisper and Piper). | — |

### 3.3 How the components communicate

1. **Browser → backend:** JSON over HTTPS (`/api/...`). Chat replies stream over **Server-Sent Events (SSE)**, which is simpler than WebSockets and works well in iOS Safari.
2. **Backend → model:** HTTP to Ollama at `127.0.0.1:11434`, which is never exposed to the network. All calls go through `AIProvider`.
3. **Modules → each other:** direct Python service calls inside one process (a *modular monolith*). We will not use microservices or a message broker; they add RAM cost and complexity with no benefit for a single user.
4. **Scheduler → users:** the worker reads the DB and pushes through the notifier. The LLM is never in the loop for timing. If the model is down, reminders still fire with templated text.
5. **Chat → data changes:** the model returns a validated JSON *proposal*. Low-risk actions (creating a task) run with a visible confirmation in the chat. Significant actions (overwriting an approved schedule, saving sensitive memory) require an explicit user "yes".

### 3.4 Key design decisions

| Decision | Choice | Reason |
|---|---|---|
| Architecture style | Modular monolith (one FastAPI process) | Lowest RAM, simplest to run and debug, easy to split later |
| Single origin | FastAPI serves the built frontend | No CORS, one port to expose over Tailscale, simple secure cookies |
| Scheduling | DB `reminders` table plus a polling worker | The DB is the only source of truth, and it is restart-safe and testable. APScheduler would add a second job store. |
| Small-model reliability | Structured JSON output validated by Pydantic, deterministic services, and user confirmation | 1–4B models get dates and tool calls wrong fairly often. We never trust their output blindly. |
| Memory retrieval | SQLite FTS5 keyword search first, then optional embeddings via Ollama | FTS5 needs no extra RAM or dependencies. Embeddings come only if quality requires them. |
| Time | Store UTC in the DB and convert using the user's IANA timezone | Correct across DST and travel |

---

## 4. Technology Stack

| Layer | Choice | Notes |
|---|---|---|
| Backend language | **Python 3.11** | Installed. Mature wheel support. Supported until Oct 2027. |
| Web framework | **FastAPI** + **Uvicorn** | Async, typed, SSE-friendly |
| Validation / settings | **Pydantic v2**, **pydantic-settings** | Config comes from `.env`, never hardcoded |
| ORM / DB | **SQLAlchemy 2.0** + **SQLite** (WAL mode) | The data layer is written so that PostgreSQL works by changing `DATABASE_URL` |
| Migrations | **Alembic** | Schema changes never destroy user data |
| HTTP client | **httpx2** (tests now). App client chosen in M2. | Starlette's TestClient now prefers `httpx2` |
| Password hashing | Python stdlib `hashlib.scrypt` | No native dependency (avoids Smart App Control issues) |
| AI runtime | **Ollama** (Milestone 2) | Signed Windows installer, simple model management, JSON/structured output, embeddings |
| Frontend | **React 19 + TypeScript + Vite** ✅ *approved* | |
| PWA | `vite-plugin-pwa` (manifest + service worker) | Added in M6 |
| Styling | Plain CSS with design tokens (light and dark) | No UI kit; ~5 KB of CSS |
| Backend tests | **pytest**, `httpx` test client | Run as `python -m pytest` |
| Frontend tests | **Vitest** + React Testing Library | Shares the Vite config |
| Remote access | **Tailscale** (free Personal plan) + `tailscale serve` | Private HTTPS with no public exposure |
| Notifications | In-app → **Web Push (VAPID)** → optional Telegram or email | All free. Discussed in §8.2. |
| Voice (later) | Browser Web Speech API first. Then **faster-whisper** (STT) and **Piper** (TTS) locally. | Evaluated in Milestone 7 |

### ✅ Approved change: Vite + React instead of Next.js

**Decision (2026-12-12):** use **Vite + React + TypeScript** (a static single-page app served by FastAPI) instead of Next.js.

**Reasons:**
1. **RAM:** the Next.js dev server typically uses 500 MB to over 1 GB. The Vite dev server uses roughly 100–200 MB. With ~1 GB free, this matters, because the model needs that memory.
2. **No SSR needed:** Alexa is a private, logged-in app with a Python backend. Next.js's main strengths (SSR, SEO, server components, API routes) would go unused or would duplicate FastAPI.
3. **Single process in production:** `npm run build` produces static files that FastAPI serves. Production needs no Node.js process, which means less RAM, one port, and no CORS.
4. **PWA:** `vite-plugin-pwa` is mature and simple.

The React skills you already have carry over completely. Measured: the Vite dev server uses ~100 MB and the backend ~80 MB.

---

## 5. Folder Structure

```
Personal Agent/
├── README.md                  # Overview + quick start
├── PROJECT_PLAN.md            # This document
├── TASKS.md                   # Milestone checklist
├── LICENSE                    # Added in M8 after you choose
├── .gitignore                 # Ignores .env, data/, venvs, node_modules, builds
├── .env.example               # Every setting documented, no real secrets
│
├── backend/
│   ├── pyproject.toml         # Dependencies + tool config (pytest, ruff)
│   ├── alembic.ini
│   ├── migrations/            # Alembic migration scripts
│   ├── app/
│   │   ├── main.py            # App factory, router registration, static files, lifespan
│   │   ├── core/
│   │   │   ├── config.py      # Settings (pydantic-settings, reads .env)
│   │   │   ├── logging.py     # Structured logging, secret redaction
│   │   │   ├── security.py    # Password hashing, session tokens
│   │   │   └── time.py        # UTC/timezone helpers
│   │   ├── db/
│   │   │   ├── base.py        # Declarative base, common columns
│   │   │   └── session.py     # Engine (SQLite WAL), session dependency
│   │   ├── ai/
│   │   │   ├── provider.py    # AIProvider interface
│   │   │   ├── ollama.py      # Ollama implementation
│   │   │   ├── registry.py    # Pick provider/model from config
│   │   │   └── prompts/       # System prompt + extraction prompts
│   │   ├── modules/           # One folder per domain: models/schemas/service/router
│   │   │   ├── health/
│   │   │   ├── auth/
│   │   │   ├── chat/          # Conversations, messages, orchestrator
│   │   │   ├── memory/
│   │   │   ├── tasks/
│   │   │   ├── planning/      # Schedule builder + approval workflow
│   │   │   ├── notifications/ # Notifier + channels (in_app, webpush, ...)
│   │   │   └── voice/         # Later
│   │   └── scheduler/
│   │       └── worker.py      # Deterministic reminder loop
│   └── tests/
│       ├── conftest.py        # Temp DB, test client, fake AI provider
│       ├── unit/
│       └── integration/
│
├── frontend/
│   ├── package.json
│   ├── vite.config.ts         # Dev proxy /api → :8000, PWA plugin
│   ├── index.html
│   ├── public/                # Manifest icons, apple-touch-icon
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── api/               # Typed API client
│       ├── components/
│       ├── pages/             # Chat, Today, Tasks, Memory, Settings
│       ├── hooks/
│       └── styles/
│
├── scripts/                   # PowerShell helpers
│   ├── setup.ps1              # Create venv, install deps
│   ├── dev.ps1                # Run backend + frontend in dev mode
│   └── start.ps1              # Production-style run (built frontend)
│
├── docs/
│   ├── architecture.md
│   ├── configuration.md
│   └── decisions/             # Short ADRs for major choices
│
└── data/                      # GIT-IGNORED: alexa.db, logs, backups
```

---

## 6. Development Milestones

| # | Milestone | Goal | Key deliverables |
|---|---|---|---|
| 1 | Foundation | Working skeleton | Backend + frontend scaffolds, config, SQLite + Alembic, `/api/health`, responsive shell UI, front↔back connection, tests, README |
| 2 | Local AI | Real conversations | Ollama install, model benchmark on this laptop, provider abstraction, SSE streaming chat, conversation persistence |
| 3 | Memory | Remembers across conversations | Memory schema + categories, extraction proposals with confirmation, FTS5 retrieval, memory manager UI |
| 4 | Tasks | Manages tasks | Task model, natural-language creation via structured output, priorities, due dates, recurrence, history, UI |
| 5 | Planning & Scheduling | Organizes the day | Planning conversation, deterministic schedule builder, approval workflow, reminder worker, follow-ups, rescheduling |
| 6 | iPhone Access | Use from iPhone | Auth, PWA install, Tailscale + `tailscale serve` HTTPS, Web Push, remote testing |
| 7 | Voice | Voice interaction | STT/TTS adapters (browser first, then local Whisper and Piper), voice UI |
| 8 | Open-Source Release | Others can install it | Install and config docs, security review, CI tests, license (your choice), repo preparation |

**Approved adjustment:** **basic authentication is implemented at the end of Milestone 2**, before any personal data accumulates, instead of waiting for Milestone 6. Until then, the server binds only to `127.0.0.1`.

---

## 7. Hardware Limitations and the Model Strategy

### 7.1 RAM budget (7.4 GB usable)

| Consumer | Approximate RAM |
|---|---|
| Windows 11 + background services | 2.5–3.0 GB |
| VS Code (development only) | 0.8–1.2 GB |
| Chrome / browser | 0.5–1.5 GB |
| FastAPI backend + SQLite | 0.1–0.2 GB |
| Vite dev server (development only) | 0.1–0.2 GB |
| **Remaining for the LLM** | **≈ 1.5–3 GB** |

**Conclusion:** a quantized model of **about 1.5–3B parameters (Q4)** is the realistic ceiling while developing. A ~4B model may fit when VS Code and Chrome are closed. **7B+ models are not viable** on this laptop.

### 7.2 Candidate models (to benchmark in Milestone 2, nothing is downloaded yet)

Model sizes are approximate Q4 downloads. We will check current availability in the Ollama library before choosing.

| Model | Approx. size | Notes |
|---|---|---|
| Qwen3 1.7B | ~1.4 GB | Strong instruction following and JSON for its size. Likely first choice. |
| Llama 3.2 3B | ~2.0 GB | Good conversational quality, but tight on RAM |
| Gemma 3 1B | ~0.8 GB | Very light fallback |
| Qwen3 4B / Phi-4-mini | ~2.5 GB | Only with other apps closed. Also a candidate for the MacBook. |
| nomic-embed-text | ~0.3 GB | Embeddings, only if FTS5 retrieval is not good enough |

**Expected performance (CPU-only, Ryzen 5 7430U):** roughly 8–20 tokens/s for 1–3B Q4 models, plus a few seconds of prompt processing. That is acceptable for chat with streaming. We will measure it, not assume it.

### 7.3 Settings to protect RAM

- `OLLAMA_MODELS=D:\AI\ollama\models`: store models on D:, because C: has only 33.8 GB free.
- `OLLAMA_MAX_LOADED_MODELS=1` and `OLLAMA_NUM_PARALLEL=1`: keep one model in memory.
- `OLLAMA_KEEP_ALIVE=10m`: unload the model when idle to free RAM.
- A context window of **4096 tokens**: a larger context costs RAM. Retrieval keeps prompts small.

### 7.4 Using the MacBook (16 GB)

Because of the provider abstraction, `AI_BASE_URL` can point at an Ollama instance on the MacBook over Tailscale when the Mac is on. It could run a 4–8B model and fall back to the laptop model otherwise. This is an optional enhancement for later. Note that a 2017 Intel Mac has no Apple Silicon acceleration, so it would also run on the CPU; the gain comes from the extra RAM, not from speed.

### 7.5 Always-on host

Reminders only fire while the laptop is **awake** and the backend is running. We will need to:
- Configure Windows power settings (no sleep when plugged in, and decide what closing the lid does).
- Auto-start the backend at login (Task Scheduler) in Milestone 5 or 6.
- On startup, the scheduler sends missed reminders as one summary instead of a flood of notifications.

---

## 8. Known Technical Limitations

### 8.1 Smart App Control (Windows)

- Unsigned `.exe` launchers are blocked. **Workaround:** always use `python -m pip`, `python -m uvicorn`, `python -m pytest` and `python -m alembic`.
- **Risk to verify:** compiled extensions (`.pyd`) from some packages may be blocked. If that happens, the options are (a) pick pure-Python alternatives, or (b) you turn off Smart App Control (Windows Security → App & browser control). Turning it off is a security trade-off, and Windows does not allow turning it back on without a reset. That decision is yours, and we try alternatives first.
- npm packages are JavaScript run by the signed `node.exe`, so they are mostly unaffected. Packages with native binaries (such as `esbuild`, which Vite uses) need to be verified during scaffolding.

### 8.2 iPhone notifications (verified requirements, nothing promised yet)

iOS supports Web Push for web apps **since iOS 16.4**, with these conditions:
1. The PWA must be **added to the Home Screen** from Safari. Push does not work in a regular Safari tab.
2. It must be served over **HTTPS with a valid certificate**. `tailscale serve` provides a real Let's Encrypt certificate for `*.ts.net`, which satisfies this.
3. Permission must be requested from a **user gesture** (a button tap).
4. The server sends pushes through **Apple's push service** (`web.push.apple.com`). The laptop needs internet access. The iPhone does **not** need to be connected to Tailscale to receive the notification, but it does need it to open the app. Payloads are end-to-end encrypted by the Web Push protocol.
5. Delivery is **best effort**. iOS may throttle notifications, Focus modes can silence them, and there are no background timers in the PWA, so **all timing must come from the server**.
6. **If the laptop is asleep or off, nothing is sent.** This is the largest practical limitation.

**Fallback channels (free, opt-in, discussed before adding):** a Telegram bot (very reliable, free, but messages pass through Telegram's servers) or email over SMTP (for example a Gmail app password).

We will build and test Web Push on your iPhone in Milestone 6 before relying on it.

### 8.3 Small-model quality

1–3B models can misread dates, invent facts and follow instructions inconsistently. Our mitigations:
- Structured JSON output (Ollama `format` with a JSON schema) validated by Pydantic, with a retry or clarifying question on failure.
- Deterministic date parsing and validation in code. The model never computes times on its own.
- The system prompt tells the model to say "I don't know" rather than invent, and only retrieved memories are presented as facts.
- User confirmation before significant changes.
- An evaluation script with sample conversations so we can compare models objectively.

### 8.4 Voice

- Whisper (`faster-whisper`, tiny or base model) on the CPU is workable for short utterances, but it adds 0.3–1 GB of RAM while running alongside the LLM.
- The browser Web Speech API in iOS Safari is free and light, but it may send audio to Apple for recognition. That privacy trade-off will be documented.
- Wake-word detection is out of scope until after the core features work.

---

## 9. Security Considerations

| Area | Measure |
|---|---|
| Network exposure | The backend binds to `127.0.0.1` only. Remote access only via `tailscale serve` (tailnet-only). **Never `tailscale funnel`** (public). Ollama is never exposed. |
| Authentication | Required before remote access is enabled. Single-owner account, scrypt password hash, server-side sessions, `HttpOnly; Secure; SameSite=Strict` cookies, login rate limiting, session expiry. |
| Secrets | Only in `.env` (git-ignored). `.env.example` contains placeholders. VAPID keys and the session secret are generated locally by a setup script. |
| Input validation | Pydantic schemas on every endpoint. Length limits on messages. LLM output treated as untrusted and validated. |
| Prompt injection | Memory and task content is passed to the model as data. The model cannot execute actions directly; services validate and the user confirms. |
| Personal data | Stored locally in `data/alexa.db`. A sensitive-memory confirmation flow. Users can view, export and delete their data. Logs never contain message bodies or secrets by default. |
| Data durability | SQLite WAL mode, Alembic migrations (no destructive schema changes), and a simple scheduled backup of `data/` (planned in M5). |
| Dependencies | Minimal, pinned versions, and a periodic `pip-audit` / `npm audit`. |
| Repository | `.gitignore` for `.env`, `data/`, venvs and builds. A secret scan before publishing (M8). |

---

## 10. Initial Setup Instructions (Milestone 1)

> ✅ Done on 2026-12-12: the Smart App Control check passed, git was initialized, and the environment was set up. To set up again (or on another machine):

```powershell
cd "D:\Projects\Personal Agent"
.\scripts\setup.ps1     # venv + backend deps + npm install + .env (safe to re-run)
.\scripts\dev.ps1       # backend window + Vite dev server -> http://localhost:5173
.\scripts\start.ps1 -Build   # single-process mode -> http://127.0.0.1:8000
```

Manual equivalents are in [README.md](README.md).

**Later milestones (each needs your approval):**
- **M2:** install Ollama with `winget install Ollama.Ollama`, set `OLLAMA_MODELS` to D:, and pull one small model (about 1–2 GB).
- **M6:** install Tailscale on the laptop and the iPhone, enable MagicDNS and HTTPS certificates in the admin console, and run `tailscale serve`.
- **M7:** possibly ffmpeg, faster-whisper and Piper voices.

---

## 11. Decisions

| # | Decision | Outcome |
|---|---|---|
| 1 | Frontend framework | ✅ Vite + React + TypeScript (2026-12-12) |
| 2 | Smart App Control | ✅ Keep on; use `python -m` (2026-12-12) |
| 3 | Basic authentication timing | ✅ Moved to the end of Milestone 2 (2026-12-12) |
| 4 | License | ⏳ To be chosen in M8 (candidates: MIT, Apache-2.0, AGPL-3.0) |
