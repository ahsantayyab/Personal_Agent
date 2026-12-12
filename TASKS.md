# AURA AI — Task Tracker

Legend: `[x]` done · `[ ]` pending · `[!]` blocked / needs decision

Last updated: 2026-12-12

---

## Milestone 1 — Foundation  ✅ *complete (awaiting your review)*

### Planning
- [x] Inspect workspace and OS
- [x] Check Python, Node.js, npm, Git and other tools
- [x] Identify missing prerequisites (Ollama, Tailscale, ffmpeg: not needed yet)
- [x] Discover Smart App Control restriction (`pip.exe` blocked; `python -m pip` works)
- [x] Review architecture against hardware limits
- [x] Write `PROJECT_PLAN.md` and `TASKS.md`
- [x] Plan approved; Vite + React chosen; auth moved to end of M2; Smart App Control stays on

### Setup
- [x] Verify compiled Python extensions load under Smart App Control
- [x] `git init` (branch `main`) + `.gitignore` + `.env.example`
- [x] Backend scaffold: `pyproject.toml`, app factory, settings (pydantic-settings), logging with secret masking
- [x] Database: SQLAlchemy engine (SQLite WAL, foreign keys), Alembic, baseline migration, auto-migrate on startup
- [x] `GET /api/health` (app, version, DB status, timezone; 503 when degraded)
- [x] Backend tests: 13 passing (health, DB, config, SPA serving, path traversal)
- [x] Frontend scaffold: React 19 + TypeScript 7 + Vite 8
- [x] Responsive app shell: sidebar on desktop, bottom tab bar on mobile, light/dark, iPhone safe areas
- [x] Frontend shows live backend status (polls `/api/health`)
- [x] Dev proxy (5173 → 8000) and FastAPI serves the built frontend; both verified
- [x] Frontend tests: 4 passing (Vitest + Testing Library); typecheck clean
- [x] PowerShell scripts: `setup.ps1`, `dev.ps1`, `start.ps1`
- [x] README with quick start
- [x] `docs/architecture.md`
- [x] First commit pushed to GitHub (`ahsantayyab/Personal_Agent`, branch `main`)

---

## Milestone 2 — Local AI Integration
- [x] Ollama 0.40.21 installed; models on `D:\AI\ollama\models`; bound to 127.0.0.1; 1 model / 1 request; 10 min keep-alive
- [x] Pulled `qwen3:1.7b` (Q4_K_M, 1.27 GB)
- [x] Benchmark script `backend/tools/benchmark_model.py` (2026-12-12 result for qwen3:1.7b: ~15 tok/s output, ~160 tok/s prompt, 1.76 GiB RAM, 3–4 s cold load, JSON task extraction 3/3)
- [x] `AIProvider` interface + Ollama implementation (httpx2) + fake provider for tests
- [x] Conversation + message tables (migration 0002), message status: complete / interrupted / error
- [x] Chat API with SSE streaming; Stop keeps partial replies; failed replies excluded from model history
- [x] `GET /api/ai/status` (runtime reachable, model installed)
- [x] Chat UI: live streaming, safe Markdown, Stop, history drawer, delete, suggestions, mobile-friendly composer
- [x] Graceful handling when Ollama is down or the model is missing (banner + disabled composer)
- [x] AI model info in Settings; model configured via `AURA_AI_MODEL`
- [x] Tests: backend 30, frontend 14; live-verified with qwen3:1.7b (first token 0.3 s when warm)
- [ ] Basic single-owner authentication (approved: end of M2)

## Milestone 3 — Memory Engine
- [ ] Memory schema (category, content, source, sensitivity, timestamps)
- [ ] Categories: conversational context, long-term, project, preferences/routines, activity history
- [ ] Memory extraction proposals from chat, with user confirmation
- [ ] Sensitive-information confirmation flow
- [ ] FTS5 retrieval + relevance limit in prompts
- [ ] Memory manager UI (view, edit, delete, export)
- [ ] Evaluate whether embeddings are needed

## Milestone 4 — Task Management
- [ ] Task schema (title, description, due, priority, category, status, estimate, recurrence)
- [ ] Task history / status events
- [ ] Natural-language task creation via structured output + clarifying questions
- [ ] Deterministic date/time parsing and validation
- [ ] Recurring tasks
- [ ] Task UI (daily list, filters, quick actions)

## Milestone 5 — Planning and Scheduling
- [ ] Planning conversation flow (at a user-chosen time)
- [ ] Deterministic schedule builder (priorities, durations, breaks, start time)
- [ ] Approve / edit workflow; approved schedules are never silently overwritten
- [ ] Reminders table + scheduler worker (restart-safe, catch-up)
- [ ] Completion follow-ups: complete / postpone / skip
- [ ] Rescheduling with user consent
- [ ] Quiet hours, notification frequency, timezone settings
- [ ] Backend auto-start + Windows power settings guide
- [ ] Database backup routine

## Milestone 6 — iPhone Access
- [ ] Authentication hardening
- [ ] PWA manifest, icons, service worker, iOS meta tags
- [ ] Get approval, then install Tailscale (laptop + iPhone); enable MagicDNS + HTTPS
- [ ] `tailscale serve` HTTPS setup
- [ ] Web Push (VAPID) + iPhone Home Screen test
- [ ] Remote access test from mobile data
- [ ] Decide on fallback channel (Telegram / email), no paid services

## Milestone 7 — Voice
- [ ] Browser speech recognition + synthesis (prototype)
- [ ] Evaluate faster-whisper + Piper on this laptop (RAM/latency)
- [ ] STT/TTS adapter interface
- [ ] Voice UI (push-to-talk)
- [ ] Wake-word investigation (research only)

## Milestone 8 — Open-Source Release
- [ ] Installation guide (Windows / macOS / Linux)
- [ ] Configuration reference
- [ ] Security review + secret scan + dependency audit
- [ ] CI (GitHub Actions: tests, lint)
- [!] License selection (needs your approval)
- [ ] Repository preparation (README, CONTRIBUTING, screenshots)

---

## Blocked / Waiting on Decisions
| Item | Waiting on |
|---|---|
| Ollama install + model download (M2) | Your approval |
| License | Your choice (M8) |
