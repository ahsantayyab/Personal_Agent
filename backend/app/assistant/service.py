"""Turns an action intent into an approval card (or a direct answer from the database).

Roles:
- understand.py (cloud model) or intents.py (rules) decides WHAT the user wants.
- timeparse.py decides WHEN; a cloud-model time is used only if the rules found none.
- Harmless actions (volume, YouTube list, play a picked video) run directly.
- Everything else waits for the user's approval ("haan" or the card's button).
"""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from difflib import SequenceMatcher
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.provider import AIProvider, AIProviderError, ChatMessage
from app.core.time import as_utc
from app.assistant.intents import Intent, fallback_youtube_query
from app.assistant.timeparse import fallback_title, parse_when
from app.modules.actions import service as action_service
from app.modules.actions.executors import (
    CreateTaskPayload,
    ExecutionContext,
    MediaPayload,
    OpenUrlPayload,
    WebSearchPayload,
    ApplyPlanPayload,
    ForgetMemoryPayload,
    RescheduleTaskPayload,
    SaveMemoryPayload,
    YoutubePlayPayload,
    YoutubeResultsPayload,
    format_local,
)
from app.modules.actions.models import PendingAction
from app.modules.memory import service as memory_service
from app.modules.planning import service as planning_service
from app.modules.tasks.models import Task

logger = logging.getLogger("alexa.assistant")

TITLE_SCHEMA = {
    "type": "object",
    "properties": {"title": {"type": "string"}},
    "required": ["title"],
}
QUERY_SCHEMA = {
    "type": "object",
    "properties": {"query": {"type": "string"}},
    "required": ["query"],
}


@dataclass
class AssistantReply:
    text: str
    action_id: int | None = None
    used_model: bool = False


async def _extract(provider: AIProvider, instruction: str, text: str, schema: dict, key: str) -> str:
    try:
        data = await provider.complete_json(
            [ChatMessage("system", instruction), ChatMessage("user", text)], schema
        )
    except AIProviderError as exc:
        logger.info("Extraction fell back to rules: %s", exc)
        return ""
    value = data.get(key)
    return value.strip() if isinstance(value, str) else ""


async def extract_task_title(provider: AIProvider, text: str) -> str:
    title = await _extract(
        provider,
        "Extract the task the user wants to do as a short title (max 8 words), in the same "
        "language the user used. Do NOT include the date, time, or words like 'remind me'.",
        text, TITLE_SCHEMA, "title",
    )
    return title if 0 < len(title) <= 120 else ""


async def extract_youtube_query(provider: AIProvider, text: str) -> str:
    query = await _extract(
        provider,
        "The user wants something on YouTube. Return only the search query "
        "(what to search for), without words like 'youtube', 'play', 'open'.",
        text, QUERY_SCHEMA, "query",
    )
    return query if len(query) <= 200 else ""


def clean_task_title(title: str, text: str, spans: list[tuple[int, int]]) -> str:
    """Small models often leave time words in the title ("2 minute paani peena").
    Remove any word that belongs to a time phrase the parser already used."""
    if not title:
        return ""
    keep = {w.lower() for w in re.findall(r"\w+", fallback_title(text, spans))}
    time_words = {w.lower() for a, b in spans for w in re.findall(r"\w+", text[a:b])} - keep
    words = [w for w in title.split() if w.strip(",.!?:").lower() not in time_words]
    cleaned = " ".join(words).strip(" ,.!?-:")
    return (cleaned[0].upper() + cleaned[1:]) if cleaned else ""


def _day_bounds(day_start_local: datetime) -> tuple[datetime, datetime]:
    return day_start_local, day_start_local + timedelta(days=1)


def tasks_summary(db: Session, scope: str, now_local: datetime, timezone: str) -> str:
    """Answer 'what do I have to do?' from the database only (no LLM, so nothing is invented)."""
    today_start = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    query = select(Task).where(Task.status == "pending")
    if scope == "today":
        start, end = _day_bounds(today_start)
        label = "Aaj"
    elif scope == "tomorrow":
        start, end = _day_bounds(today_start + timedelta(days=1))
        label = "Kal"
    else:
        start, end = now_local - timedelta(hours=12), now_local + timedelta(days=7)
        label = "Agle 7 din"
    # SQLite stores UTC without an offset, so always compare in UTC.
    tasks = db.scalars(
        query.where(Task.scheduled_at >= as_utc(start), Task.scheduled_at < as_utc(end))
        .order_by(Task.scheduled_at)
    ).all()
    unscheduled = db.scalars(query.where(Task.scheduled_at.is_(None)).order_by(Task.id).limit(10)).all()

    if not tasks and not unscheduled:
        return f"{label} ke liye koi kaam scheduled nahi hai. Kuch add karna hai? Bas mujhe batayein, jaise: “Kal 10 baje research paper karna hai”."
    lines = [f"**{label} ke kaam:**"] if tasks else []
    lines += [f"- {format_local(t.scheduled_at, timezone)} — {t.title}" for t in tasks]
    if not tasks:
        lines.append(f"{label} ke liye koi time wala kaam nahi hai.")
    if unscheduled:
        lines.append("\n**Bina time ke:**")
        lines += [f"- {t.title}" for t in unscheduled]
    return "\n".join(lines)


def upcoming_for_prompt(db: Session, now_local: datetime, timezone: str, limit: int = 6) -> list[str]:
    tasks = db.scalars(
        select(Task)
        .where(Task.status == "pending", Task.scheduled_at >= as_utc(now_local - timedelta(hours=2)))
        .order_by(Task.scheduled_at)
        .limit(limit)
    ).all()
    return [f"{format_local(t.scheduled_at, timezone)}: {t.title}" for t in tasks]


@dataclass
class ConversationState:
    """What is on the user's screen right now (for "haan" and "teesra wala")."""

    pending: PendingAction | None = None
    results: list[dict[str, Any]] | None = None


def conversation_state(db: Session, conversation_id: int, now_utc: datetime) -> ConversationState:
    pending = db.scalars(
        select(PendingAction)
        .where(
            PendingAction.conversation_id == conversation_id,
            PendingAction.status == "awaiting",
            PendingAction.created_at >= now_utc - timedelta(minutes=30),
        )
        .order_by(PendingAction.id.desc())
        .limit(1)
    ).first()
    listing = db.scalars(
        select(PendingAction)
        .where(
            PendingAction.kind == "youtube_results",
            PendingAction.status == "done",
            PendingAction.created_at >= now_utc - timedelta(hours=6),
        )
        .order_by((PendingAction.conversation_id == conversation_id).desc(), PendingAction.id.desc())
        .limit(1)
    ).first()
    results = (listing.result or {}).get("results") if listing else None
    return ConversationState(pending=pending, results=results or None)


def _duration(seconds: Any) -> str:
    if not isinstance(seconds, (int, float)) or seconds <= 0:
        return "live"
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def _results_text(query: str, results: list[dict[str, Any]]) -> str:
    lines = [f"“{query}” ke liye ye mila:"]
    for number, video in enumerate(results, 1):
        channel = f" — {video['channel']}" if video.get("channel") else ""
        lines.append(f"{number}. **{video['title']}**{channel} ({_duration(video.get('duration'))})")
    lines.append("\nKaunsa chalaun? Bas boliye, jaise “teesra wala chala do”.")
    return "\n".join(lines)


MEDIA_REPLY = {
    "volume_up": "Awaz barha di 🔊",
    "volume_down": "Awaz kam kar di 🔉",
    "set_volume": "Volume {amount}% kar diya 🔊",
    "mute": "Sound mute/unmute kar diya 🔇",
    "play_pause": "Ho gaya ⏯️",
    "next": "Agla chala diya ⏭️",
    "previous": "Pichla chala diya ⏮️",
}


def _local_iso(value: str | None, now_local: datetime) -> datetime | None:
    """A model-given local time, accepted only if it is sane (not past, within 2 years)."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace(" ", "T"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=now_local.tzinfo)
    if parsed < now_local - timedelta(minutes=5) or parsed > now_local + timedelta(days=730):
        return None
    return parsed


ANSWER_PROMPT = """You are Alexa, a warm personal assistant. Answer the user's question in 1-3 short spoken \
sentences, in the same language and style they used (Roman Urdu if they wrote Roman Urdu). Use ONLY the facts \
below; if they don't answer the question, say briefly what you found. No lists, no links.

Facts found on the web:
{facts}"""

KNOWLEDGE_PROMPT = """You are Alexa, a warm personal assistant. A web lookup found nothing for the user's question. \
If you are SURE of the answer (a well-known, stable fact), answer in 1-2 short spoken sentences in the same \
language and style the user used. If you are not sure, or it depends on recent events, prices or news, reply with \
exactly: UNKNOWN"""


async def _web_answer(
    kind: str,
    query: str,
    text: str,
    *,
    provider: AIProvider,
    session_factory: sessionmaker[Session],
    make_context: Callable[[Session], ExecutionContext],
    conversation_id: int,
) -> AssistantReply:
    """Look it up; answer from the facts found, or open a Google search if nothing was found."""
    payload = WebSearchPayload(query=query)
    results: list[dict[str, Any]] = []
    if kind == "web_search":
        with session_factory() as db:
            action = action_service.run_now(db, "web_search", payload, make_context(db), conversation_id=conversation_id)
            db.commit()
            results = (action.result or {}).get("results") or [] if action.status == "done" else []
    if results:
        facts = "\n".join(f"- {r['snippet']}" for r in results)
        try:
            answer = (await provider.chat([
                ChatMessage("system", ANSWER_PROMPT.format(facts=facts)),
                ChatMessage("user", text),
            ])).strip()
        except AIProviderError:
            answer = results[0]["snippet"]
        sources = ", ".join(sorted({f"[{r['source']}]({r['url']})" for r in results if r.get("url")}))
        return AssistantReply(answer + (f"\n\nSource: {sources}" if sources else ""), used_model=True)

    if kind == "web_search" and hasattr(provider, "primary"):
        # Nothing found online, but the big cloud model knows many facts: let it answer if it is sure.
        try:
            known = (await provider.chat([
                ChatMessage("system", KNOWLEDGE_PROMPT),
                ChatMessage("user", text),
            ])).strip()
        except AIProviderError:
            known = ""
        if known and "UNKNOWN" not in known.upper() and getattr(provider, "smart", False):
            return AssistantReply(known, used_model=True)

    with session_factory() as db:
        action = action_service.run_now(db, "google_search", payload, make_context(db), conversation_id=conversation_id)
        db.commit()
        if action.status != "done":
            return AssistantReply("Maaf kijiye, search nahi khul saka.", action_id=action.id)
        prefix = "" if kind == "google_search" else "Iska pakka jawab mere paas nahi tha, is liye "
        return AssistantReply(f"{prefix}Google par “{query}” search khol diya hai. 🔎", action_id=action.id)


def _find_task(db: Session, title: str) -> Task | None:
    """Best match for a task the user named (pending tasks first)."""
    wanted = title.lower().strip()
    candidates = db.scalars(select(Task).order_by((Task.status == "pending").desc(), Task.id.desc()).limit(200)).all()
    best, best_score = None, 0.0
    for task in candidates:
        name = task.title.lower()
        score = SequenceMatcher(None, wanted, name).ratio()
        if wanted in name or name in wanted:
            score += 0.5
        if task.status == "pending":
            score += 0.1
        if score > best_score:
            best, best_score = task, score
    return best if best_score >= 0.55 else None


def _memory_or_planning(
    intent: Intent,
    text: str,
    session_factory: sessionmaker[Session],
    timezone: str,
    now_local: datetime,
    conversation_id: int,
) -> AssistantReply:
    with session_factory() as db:
        if intent.kind == "list_memories":
            memories = memory_service.list_memories(db)[:15]
            if not memories:
                return AssistantReply(
                    "Abhi mujhe aap ke baare mein kuch yaad nahi. Boliye, jaise: “yaad rakhna ke mujhe chai pasand hai”."
                )
            lines = [f"- {'🔒 ' if m.sensitive else ''}{m.content}" for m in memories]
            return AssistantReply("**Mujhe ye yaad hai:**\n" + "\n".join(lines))

        if intent.kind == "remember":
            content = (intent.content or "").strip()
            if not content:
                return AssistantReply("Kya yaad rakhna hai? Poori baat boliye.")
            sensitive = bool(intent.sensitive) or memory_service.looks_sensitive(content)
            payload = SaveMemoryPayload(content=content, category=intent.category or "other", sensitive=sensitive)
            note = (
                "\n\n🔒 Ye sensitive lag raha hai: main ise sirf is computer par rakhungi aur kisi AI ko nahi bhejungi."
                if sensitive else ""
            )
            action = action_service.propose(db, "save_memory", payload, timezone=timezone, conversation_id=conversation_id)
            db.commit()
            return AssistantReply(f"Kya mein ye yaad rakh loon?\n\n**{content}**{note}", action_id=action.id)

        if intent.kind == "forget":
            memory = memory_service.find_best(db, intent.query or text)
            if memory is None:
                return AssistantReply("Mujhe aisi koi baat yaad nahi. Memory page par sab dekh sakte hain.")
            payload = ForgetMemoryPayload(memory_id=memory.id, content=memory.content[:1000])
            action = action_service.propose(db, "forget_memory", payload, timezone=timezone, conversation_id=conversation_id)
            db.commit()
            return AssistantReply(f"Kya mein ye bhool jaoon?\n\n**{memory.content}**", action_id=action.id)

        if intent.kind == "reschedule_task":
            task = _find_task(db, intent.title or "")
            when = _local_iso(intent.when_iso, now_local)
            if when is None:  # rules: read the time from the sentence
                parsed = parse_when(text, now_local)
                when = parsed.at if parsed.at is not None and parsed.has_time else None
            if task is None:
                return AssistantReply(f"“{intent.title}” naam ka koi task nahi mila. Tasks page par check kar lein?")
            if when is None:
                return AssistantReply(f"**{task.title}** kis waqt kar doon? Din aur time boliye.")
            payload = RescheduleTaskPayload(task_id=task.id, title=task.title, scheduled_at=when)
            action = action_service.propose(db, "reschedule_task", payload, timezone=timezone, conversation_id=conversation_id)
            db.commit()
            old = format_local(task.scheduled_at, timezone) if task.scheduled_at else "bina time"
            return AssistantReply(
                f"Kya mein **{task.title}** ko {old} se {format_local(when, timezone)} par kar doon?", action_id=action.id
            )

        # plan_day
        day = now_local.date() + timedelta(days=1 if intent.scope == "tomorrow" else 0)
        start = intent.start
        if start is None:
            when = parse_when(text, now_local)
            if when.at is not None and when.has_time:
                start = when.at.astimezone(now_local.tzinfo).strftime("%H:%M")
        plan = planning_service.propose_plan(db, day, timezone=timezone, now_local=now_local, start_at=start)
        label = "Kal" if intent.scope == "tomorrow" else "Aaj"
        if not plan.items:
            db.commit()
            return AssistantReply(
                f"{label} ke liye plan karne ko koi kaam nahi hai. Pehle kaam batayein, jaise "
                "“research paper karna hai 2 ghante”, phir main plan bana doongi."
            )
        replaced = planning_service.approved_plan_for(db, plan.date)
        payload = ApplyPlanPayload(plan_id=plan.id, date=plan.date, count=len(plan.items))
        action = action_service.propose(db, "apply_plan", payload, timezone=timezone, conversation_id=conversation_id)
        db.commit()
        warning = "\n\n⚠️ Is din ka ek plan pehle se approved hai; “haan” bolne par ye naya plan us ki jagah le lega." if replaced else ""
        return AssistantReply(
            f"{label} ka plan ye raha:\n\n{planning_service.plan_text(plan)}{warning}\n\n"
            "Kya mein ye plan laga doon? Har kaam ka reminder set ho jayega.",
            action_id=action.id,
        )


async def handle_intent(
    intent: Intent,
    text: str,
    *,
    provider: AIProvider,
    session_factory: sessionmaker[Session],
    make_context: Callable[[Session], ExecutionContext],
    timezone: str,
    now_local: datetime,
    conversation_id: int,
    state: ConversationState | None = None,
) -> AssistantReply:
    state = state or ConversationState()

    if intent.kind == "list_tasks":
        with session_factory() as db:
            return AssistantReply(tasks_summary(db, intent.scope or "upcoming", now_local, timezone))

    if intent.kind in ("confirm", "deny"):
        if state.pending is None:
            return AssistantReply("Abhi koi kaam approval ke liye nahi ruka hua.")
        with session_factory() as db:
            action = db.get(PendingAction, state.pending.id)
            if action is None or action.status != "awaiting":
                return AssistantReply("Ye kaam pehle hi ho chuka ya cancel ho chuka hai.")
            if intent.kind == "deny":
                action_service.reject(db, action)
                db.commit()
                return AssistantReply("Theek hai, cancel kar diya. Kuch nahi kiya. 👍", action_id=action.id)
            action_service.approve(db, action, make_context(db))
            db.commit()
            if action.status == "done":
                note = action.verification_note or ""
                return AssistantReply(f"Ho gaya ✅ {note}".strip(), action_id=action.id)
            return AssistantReply(f"Maaf kijiye, ye nahi ho saka: {action.error}", action_id=action.id)

    # ----- harmless actions: run right away -----
    direct: tuple[str, BaseModel] | None = None
    if intent.kind == "media":
        direct = ("media", MediaPayload(command=intent.command, amount=intent.amount))
    elif intent.kind == "youtube_search":
        query = intent.query or fallback_youtube_query(text)
        if query:
            direct = ("youtube_results", YoutubeResultsPayload(query=query))
    elif intent.kind == "youtube_play":
        query = intent.query or fallback_youtube_query(text)
        if query:
            direct = ("youtube_play", YoutubePlayPayload(query=query))
    elif intent.kind == "play_result":
        results = state.results or []
        if not intent.number or not 1 <= intent.number <= len(results):
            return AssistantReply(
                f"List mein {len(results)} videos hain. Number dobara batayein?"
                if results else "Pehle YouTube par kuch search karwayein, phir number batayein."
            )
        video = results[intent.number - 1]
        duration = video.get("duration")
        direct = ("youtube_play", YoutubePlayPayload(
            video_id=video["id"], title=video["title"],
            duration=int(duration) if isinstance(duration, (int, float)) and duration > 0 else None,
        ))

    if intent.kind in ("remember", "forget", "list_memories", "plan_day", "reschedule_task"):
        return _memory_or_planning(intent, text, session_factory, timezone, now_local, conversation_id)

    if intent.kind in ("web_search", "google_search"):
        query = intent.query or text
        return await _web_answer(
            intent.kind, query, text, provider=provider, session_factory=session_factory,
            make_context=make_context, conversation_id=conversation_id,
        )

    if direct is not None:
        kind, payload = direct
        with session_factory() as db:
            action = action_service.run_now(
                db, kind, payload, make_context(db), conversation_id=conversation_id
            )
            db.commit()
            if action.status != "done":
                return AssistantReply(f"Maaf kijiye, ye nahi ho saka. {action.error or ''}".strip(), action_id=action.id)
            result = action.result or {}
            if kind == "youtube_results":
                if not result.get("results"):
                    return AssistantReply(f"“{payload.query}” ke liye YouTube par kuch nahi mila.", action_id=action.id)
                return AssistantReply(_results_text(payload.query, result["results"]), action_id=action.id)
            if kind == "youtube_play":
                return AssistantReply(f"Chala diya ▶️ **{result.get('title', '')}**", action_id=action.id)
            return AssistantReply(
                MEDIA_REPLY[payload.command].format(amount=payload.amount), action_id=action.id
            )

    if intent.kind in ("youtube_search", "youtube_play"):
        # No query at all: offer to open YouTube itself.
        intent = Intent("open_website", site_name="YouTube", site_url="https://www.youtube.com")

    # ----- important actions: approval card -----
    used_model = False
    if intent.kind == "create_task":
        when = parse_when(text, now_local)
        at = when.at
        guessed = when.at is not None and not when.has_time
        model_time = _local_iso(intent.when_iso, now_local)
        if model_time and not when.has_time and (model_time.hour, model_time.minute) == (0, 0):
            # "kal gym jana hai": the model gives 00:00 for a date without a time. Keep the
            # day, use the rules' placeholder time (09:00), and let the day planner move it.
            if at is None or as_utc(at).astimezone(model_time.tzinfo).date() != model_time.date():
                at = model_time.replace(hour=9)
            guessed = True
            model_time = None
        if model_time and (
            at is None or not when.has_date
            or as_utc(at).astimezone(model_time.tzinfo).date() == model_time.date()
        ):
            # The cloud model reads phrases like "saarhe aath" better; the rules act as a date check.
            at, guessed = model_time, False
        title = clean_task_title(intent.title or "", when.text, when.spans)
        if not title:
            title = clean_task_title(await extract_task_title(provider, text), when.text, when.spans)
            used_model = True
        payload = CreateTaskPayload(
            title=title or fallback_title(when.text, when.spans),
            scheduled_at=at,
            recurrence=intent.recurrence if intent.recurrence in ("daily", "weekly") else "none",
            priority=intent.priority or "normal",
            category=intent.task_category or "",
            duration_minutes=intent.duration,
            time_guessed=guessed,
        )
        if payload.scheduled_at:
            when_text = format_local(payload.scheduled_at, timezone)
            note = " (time maine 9 AM rakha hai, aap card mein badal sakte hain)" if payload.time_guessed else ""
            repeat = {"daily": ", roz", "weekly": ", har hafte"}.get(payload.recurrence, "")
            reply = (
                f"Kya mein ye task add kar doon?\n\n**{payload.title}** — {when_text}{repeat}{note}\n\n"
                "Us waqt main aapko yaad dila doongi. “Haan” bolein ya card par button dabayein."
            )
        else:
            reply = (
                f"Kya mein ye task add kar doon?\n\n**{payload.title}**\n\n"
                "Koi time nahi mila. Card mein time set kar dein taake main yaad dila sakoon."
            )
        kind = "create_task"
    elif intent.kind == "open_website":
        payload = OpenUrlPayload(url=intent.site_url or "", label=intent.site_name or "")
        reply = f"Kya mein **{intent.site_name}** aapke browser mein khol doon?"
        kind = "open_url"
    else:
        raise ValueError(f"Not an action intent: {intent.kind}")

    with session_factory() as db:
        action = action_service.propose(
            db, kind, payload, timezone=timezone, conversation_id=conversation_id
        )
        db.commit()
        return AssistantReply(reply, action_id=action.id, used_model=used_model)
