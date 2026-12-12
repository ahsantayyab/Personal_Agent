# Alexa SNA — Task Tracker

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
- [x] AI model info in Settings; model configured via `ALEXA_AI_MODEL`
- [x] Tests: backend 30, frontend 14; live-verified with qwen3:1.7b (first token 0.3 s when warm)
- [x] Single-owner login: scrypt password, 30-day HttpOnly session cookie, lockout after 5 wrong guesses, change password logs out other devices, first password only from this computer, reset command (2026-12-12)

## Milestone 2C — Calendar, Reminders, Voice  ✅ *built 2026-12-12 (awaiting your review)*
- [x] Tasks + reminders + notifications + pending actions tables (migration 0003)
- [x] Deterministic time parser (English + Roman Urdu: "kal 10 baje", "2 ghante baad", "agle juma sham")
- [x] Intent detection: add task, list tasks, YouTube search, open website, normal chat
- [x] Approval engine: every action shows a card ("Haan, kar do" / "Nahi"); nothing runs without approval; result is verified
- [x] Scheduler worker (every 20 s, restart-safe): start reminder → "did you do it?" follow-up → "missed" if the laptop was asleep
- [x] Windows toast notifications from the backend + in-app reminder toasts (Done / Snooze / Skip)
- [x] Recurring tasks (daily / weekly), snooze, skip, reopen
- [x] Calendar page (week strip + day agenda) and Tasks page (overdue / today / upcoming / anytime)
- [x] Voice: mic input + spoken replies and reminders (browser speech; en-US, en-IN, ur-PK)
- [x] Security: Host-header allowlist + `X-Alexa-Client` header on all write requests (CSRF protection)
- [x] 24/7: `scripts/run-forever.ps1` (auto-restart) + `install-autostart.ps1` / `uninstall-autostart.ps1` (logon task)
- [x] Tests: backend 101, frontend 17; live-verified chat → approval → reminder
- [x] Auto-start installed (Scheduled Task "Alexa SNA", verified auto-restart after a crash)
- [ ] Private offline speech (Whisper) instead of browser cloud speech

## Milestone 2D — Hands-free assistant  ✅ *built 2026-12-12 (awaiting your review)*
- [x] Cloud brain: OpenAI-compatible provider (Groq, `openai/gpt-oss-120b`) + automatic fallback to Ollama; key only in `.env`, redacted from logs
- [x] Cloud understanding of free-form English / Urdu / Roman Urdu requests (JSON, validated by code; rules as fallback)
- [x] Always-on listening (Edge speech), auto-restart, pauses while Alexa speaks; "mute" / "Alexa suno"; music mode (wake word "Alexa" while a song plays)
- [x] Natural voices (Microsoft Edge ★ voices), voice picker, speed and pitch, sentence chunking
- [x] YouTube results via yt-dlp → "teesra wala chala do"; play directly ("Atif Aslam ka gaana chalao")
- [x] Media keys: volume up/down/set, mute sound, pause/play, next/previous (no extra packages)
- [x] Voice approvals: "haan kar do" approves, "nahi" cancels the waiting card
- [x] Desktop app window (Edge app mode) + Desktop/Start menu/Startup shortcuts; `restart-alexa.ps1`
- [x] Tests: backend 130, frontend 39; live-verified YouTube list and volume keys
- [ ] You: add a free Groq key to `.env` (see README) and try it hands-free
- [ ] Later: private offline recognition (Whisper or Groq Whisper) and a wake word that works with the window closed

## Milestone 2E — Faster, interruptible, renamed  ✅ *built 2026-12-12 (awaiting your review)*
- [x] New name **Alexa SNA** ("Alexa" for short) everywhere: code, docs, `ALEXA_` settings, database/log files, Scheduled Task, shortcuts; all data kept (safety copy in `data/backups`)
- [x] Barge-in: start talking and Alexa stops speaking (echo filter so she doesn't interrupt herself); toggle in Settings
- [x] Replies are spoken sentence by sentence while they stream (no wait for the full answer)
- [x] Groq backup model `gpt-oss-20b` + 429 cooldown: no slow fallback to the local model when the big model is busy
- [x] Not understood / factual question → DuckDuckGo facts → else the cloud model's own knowledge → else opens Google
- [x] Fix "atak jati hai": her own voice arriving ~1 s after she stopped is ignored (4 s echo window); an echo can never approve a card (cloud "yes" needs a yes-word); recognizer watchdog restarts a silent mic; music mode ends with the song, and "pause karo" / "awaz kam karo" work without "Alexa"
- [x] 24/7 hardening: supervisor ignores Ctrl+C; Task Scheduler restarts it within 5 minutes if it ever dies; the Alexa shortcut opens only one window
- [x] Tests: backend 190, frontend 60; live-verified with Groq (replies 0.5–1.3 s)

## Milestone 2B — Agent Actions & Desktop  *(proposed, see docs/agent-actions-plan.md)*
- [!] Your review of the plan and the order of steps
- [x] Approval engine: pending actions, approval cards ("Kya mein ye kaam kar loon?"), executor, verifier, audit log
- [ ] Windows tools (allowed folders only, Recycle Bin for deletes, open app/URL, system info)
- [x] Desktop: app window, auto-start, Windows notifications
- [ ] Tray icon
- [ ] Encrypted token storage (Windows Credential Manager key)
- [ ] Google OAuth (your own Cloud project): Gmail read/draft/send, Calendar
- [ ] LinkedIn: drafts + official "Share on LinkedIn" (no scraping/automation)

## Milestone 3 — Memory Engine  ✅ *built 2026-12-12 (awaiting your review)*
- [x] Memory schema (category, content, source, sensitive, timestamps), migration 0004
- [x] Categories: personal, likes & dislikes, routine, projects, people, other
- [x] "yaad rakhna ke …" / "bhool jao" / "kya yaad hai?" by chat or voice, always with an approval card
- [x] Sensitive detection (passwords, bank, health, ID numbers…): 🔒, kept local, never sent to any AI
- [x] FTS5 search; up to 6 relevant non-sensitive memories added to the AI prompt
- [x] Memory page: list, search, filter, add, edit, delete, export JSON
- [ ] Evaluate whether embeddings are needed (FTS is enough so far)

## Milestone 4 — Task Management  ✅ *built 2026-12-12 (awaiting your review)*
- [x] Priority, category, duration; "time not fixed yet" for tasks given only a day (migrations 0004, 0005)
- [x] Task history (created, edited, rescheduled, done, skipped, reopened, snoozed)
- [x] Natural-language creation (cloud model + rules) incl. "important hai", "2 ghante"
- [x] Deterministic time parsing incl. Urdu number words ("saarhe saat", "paune 9", "dedh ghante")
- [x] Recurring tasks
- [x] Task UI: priority badge, inline edit, filters in the API

## Milestone 5 — Planning and Scheduling  ✅ *built 2026-12-12 (awaiting your review)*
- [x] Evening prompt "Kal ka plan banayein?" at your chosen time (once a day, never in quiet hours)
- [x] Deterministic planner: fixed times stay, flexible tasks fill gaps by priority with breaks, inside your day
- [x] "kal ka plan banao (subah 9 baje se)" / Calendar "✨ Plan this day" → card; a new plan replacing an approved one warns first
- [x] Reminders + scheduler worker (restart-safe, catch-up)
- [x] Follow-ups: done / snooze / skip
- [x] Rescheduling with approval ("X wala kaam 4 baje kar do")
- [x] Quiet hours: "did you finish?" questions wait until morning
- [x] Auto-start (Scheduled Task) and daily database backup (last 7 kept)
- [ ] Windows power/sleep settings guide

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
| License | Your choice (M8) |
| Name "Alexa" is an Amazon trademark: rename or keep before a public release? | Your choice (M8) |
