"""Let the big cloud model work out what the user means.

The model only *classifies* and *extracts* (JSON). Code validates every field, and the
normal rules decide whenever the cloud model is not available. The model never runs anything.
"""

import logging
import re
from datetime import datetime
from typing import Any

from app.ai.cloud import FallbackProvider
from app.ai.provider import AIProvider, AIProviderError, ChatMessage
from app.assistant.intents import KNOWN_SITES, Intent

logger = logging.getLogger("aura.assistant")

KINDS = [
    "chat", "create_task", "list_tasks", "youtube_search", "youtube_play",
    "play_result", "media", "open_website", "confirm", "deny",
]
COMMANDS = ["volume_up", "volume_down", "set_volume", "mute", "play_pause", "next", "previous"]

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": KINDS},
        "title": {"type": "string"},
        "when": {"type": "string"},
        "recurrence": {"type": "string", "enum": ["none", "daily", "weekly"]},
        "scope": {"type": "string", "enum": ["today", "tomorrow", "upcoming"]},
        "query": {"type": "string"},
        "number": {"type": "integer"},
        "command": {"type": "string", "enum": COMMANDS},
        "amount": {"type": "integer"},
        "site_name": {"type": "string"},
        "site_url": {"type": "string"},
    },
    "required": ["intent"],
}

INSTRUCTIONS = """You are the command understanding step of AURA, a voice assistant on the user's Windows laptop.
The user speaks English, Urdu or Roman Urdu (often mixed). Speech-to-text may contain small mistakes: guess the meaning.
Classify the LAST user message into exactly one intent and extract its fields:

- create_task: the user wants to remember / be reminded of / schedule something. title = short task title in the user's language,
  WITHOUT time words. when = local date-time "YYYY-MM-DDTHH:MM" if any day or time is mentioned (else ""). recurrence if repeating.
- list_tasks: asks what they have to do / their schedule. scope = today | tomorrow | upcoming.
- youtube_search: wants to see / search videos or songs (a list). query = what to search, without words like youtube/search/karo.
- youtube_play: wants a song/video played right away (no list). query = what to play.
- play_result: picks one item from the YouTube list shown earlier ("teesra wala chala do" = 3). number = 1-based position.
- media: controls playback/volume. command: volume_up | volume_down | set_volume | mute | play_pause | next | previous.
  amount = percent change for volume_up/down ("thora" = 10, "bohat" = 30) or target for set_volume.
- open_website: wants a website or web app opened. site_name and site_url (https://...).
- confirm: says yes to the waiting approval ("haan kar do", "ok", "theek hai"). Only if an approval is waiting.
- deny: says no / cancel to the waiting approval. Only if an approval is waiting.
- chat: anything else (questions, conversation, advice, planning help).

Current local time: {now} ({timezone}). Approval waiting: {pending}.
{results}"""


def _results_block(results: list[dict[str, Any]] | None) -> str:
    if not results:
        return "No YouTube list is on screen."
    lines = [f"{i}. {r.get('title', '')}" for i, r in enumerate(results, 1)]
    return "YouTube list on screen:\n" + "\n".join(lines)


def _clean_str(value: Any, limit: int = 200) -> str | None:
    if not isinstance(value, str):
        return None
    value = re.sub(r"\s+", " ", value).strip()
    return value[:limit] or None


def _clean_int(value: Any, low: int, high: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = int(value)
    return number if low <= number <= high else None


def intent_from_json(
    data: dict[str, Any], *, has_pending: bool, results: list[dict[str, Any]] | None
) -> Intent | None:
    """Validate the model's answer. Returns None when it doesn't make sense (rules take over)."""
    kind = data.get("intent")
    if kind not in KINDS:
        return None
    if kind in ("confirm", "deny") and not has_pending:
        return None
    if kind == "create_task":
        recurrence = data.get("recurrence") if data.get("recurrence") in ("daily", "weekly") else "none"
        return Intent(
            "create_task",
            title=_clean_str(data.get("title")),
            when_iso=_clean_str(data.get("when"), 40),
            recurrence=recurrence,
        )
    if kind == "list_tasks":
        scope = data.get("scope") if data.get("scope") in ("today", "tomorrow", "upcoming") else "upcoming"
        return Intent("list_tasks", scope=scope)
    if kind in ("youtube_search", "youtube_play"):
        query = _clean_str(data.get("query"))
        return Intent(kind, query=query) if query else None
    if kind == "play_result":
        number = _clean_int(data.get("number"), 1, len(results or []))
        return Intent("play_result", number=number) if number else None
    if kind == "media":
        command = data.get("command")
        if command not in COMMANDS:
            return None
        amount = _clean_int(data.get("amount"), 0, 100)
        if command in ("volume_up", "volume_down") and not amount:
            amount = 10
        if command == "set_volume" and amount is None:
            return None
        return Intent("media", command=command, amount=amount)
    if kind == "open_website":
        url = _clean_str(data.get("site_url"), 2000) or ""
        name = _clean_str(data.get("site_name")) or url
        known = KNOWN_SITES.get((name or "").lower())
        if known:
            name, url = known
        if not re.match(r"^https?://[^\s/]+\.[^\s]+", url):
            return None
        return Intent("open_website", site_name=name, site_url=url)
    return Intent(kind)


async def understand(
    provider: AIProvider,
    text: str,
    *,
    now_local: datetime,
    timezone: str,
    has_pending: bool,
    results: list[dict[str, Any]] | None,
    history: list[ChatMessage] | None = None,
) -> Intent | None:
    """Ask the cloud model. Returns None (→ use rules) if there is no cloud model or it fails."""
    if not isinstance(provider, FallbackProvider):
        return None
    system = INSTRUCTIONS.format(
        now=now_local.strftime("%A %Y-%m-%d %H:%M"),
        timezone=timezone,
        pending="yes" if has_pending else "no",
        results=_results_block(results),
    )
    recent = [m for m in (history or []) if m.role in ("user", "assistant")][-4:]
    messages = [
        ChatMessage("system", system),
        *[ChatMessage(m.role, m.content[:500]) for m in recent],
        ChatMessage("user", text),
    ]
    try:
        data = await provider.primary.complete_json(messages, SCHEMA)
    except AIProviderError as exc:
        logger.info("Cloud understanding unavailable (%s); using rules", exc)
        return None
    intent = intent_from_json(data, has_pending=has_pending, results=results)
    logger.info("Understood as %s", intent.kind if intent else "invalid → rules")
    return intent
