"""Turns an action intent into an approval card (or a direct answer from the database).

Roles:
- intents.py decides WHAT the user wants (deterministic).
- timeparse.py decides WHEN (deterministic).
- The LLM only tidies wording (task title, search query); if it fails, rule-based fallbacks are used.
- The user approves before anything happens.
"""

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.provider import AIProvider, AIProviderError, ChatMessage
from app.core.time import as_utc
from app.assistant.intents import Intent, fallback_youtube_query
from app.assistant.timeparse import fallback_title, parse_when
from app.modules.actions import service as action_service
from app.modules.actions.executors import (
    CreateTaskPayload,
    OpenUrlPayload,
    YoutubeSearchPayload,
    format_local,
)
from app.modules.tasks.models import Task

logger = logging.getLogger("aura.assistant")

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


async def handle_intent(
    intent: Intent,
    text: str,
    *,
    provider: AIProvider,
    session_factory: sessionmaker[Session],
    timezone: str,
    now_local: datetime,
    conversation_id: int,
) -> AssistantReply:
    if intent.kind == "list_tasks":
        with session_factory() as db:
            return AssistantReply(tasks_summary(db, intent.scope or "upcoming", now_local, timezone))

    used_model = False
    if intent.kind == "create_task":
        when = parse_when(text, now_local)
        title = clean_task_title(await extract_task_title(provider, text), text, when.spans)
        used_model = True
        payload = CreateTaskPayload(
            title=title or fallback_title(text, when.spans),
            scheduled_at=when.at,
            time_guessed=when.at is not None and not when.has_time,
        )
        if payload.scheduled_at:
            when_text = format_local(payload.scheduled_at, timezone)
            note = " (time maine 9 AM rakha hai, aap card mein badal sakte hain)" if payload.time_guessed else ""
            reply = (
                f"Kya mein ye task add kar doon?\n\n**{payload.title}** — {when_text}{note}\n\n"
                "Us waqt main aapko yaad dila dunga."
            )
        else:
            reply = (
                f"Kya mein ye task add kar doon?\n\n**{payload.title}**\n\n"
                "Koi time nahi mila. Card mein time set kar dein taake main yaad dila sakoon."
            )
        kind = "create_task"
    elif intent.kind == "youtube":
        # Run the model's answer through the same filter: it sometimes keeps "chalao", "play", ...
        query = fallback_youtube_query(await extract_youtube_query(provider, text)) or fallback_youtube_query(text)
        used_model = True
        payload = YoutubeSearchPayload(query=query)
        reply = (
            f"Kya mein YouTube par **“{query}”** search kar doon?" if query else "Kya mein YouTube khol doon?"
        )
        kind = "youtube_search"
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
