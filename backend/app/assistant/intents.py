"""Decide whether a chat message asks AURA to *do* something.

Deterministic keyword rules (English + Roman Urdu), not the LLM: predictable,
instant and testable. Anything not matched is ordinary conversation.
"""

import re
from dataclasses import dataclass
from typing import Literal

IntentKind = Literal["chat", "create_task", "list_tasks", "youtube", "open_website"]

KNOWN_SITES = {
    "gmail": ("Gmail", "https://mail.google.com"),
    "google calendar": ("Google Calendar", "https://calendar.google.com"),
    "google drive": ("Google Drive", "https://drive.google.com"),
    "google": ("Google", "https://www.google.com"),
    "linkedin": ("LinkedIn", "https://www.linkedin.com"),
    "github": ("GitHub", "https://github.com"),
    "whatsapp": ("WhatsApp Web", "https://web.whatsapp.com"),
    "facebook": ("Facebook", "https://www.facebook.com"),
    "instagram": ("Instagram", "https://www.instagram.com"),
    "twitter": ("X (Twitter)", "https://x.com"),
    "chatgpt": ("ChatGPT", "https://chatgpt.com"),
    "netflix": ("Netflix", "https://www.netflix.com"),
}

YOUTUBE_RE = re.compile(r"\b(?:youtube|you tube|yt)\b", re.IGNORECASE)
OPEN_VERB_RE = re.compile(
    r"\b(?:open|kholo|khol|kholdo|launch|go to|chalao|chala do|visit)\b", re.IGNORECASE
)
DOMAIN_RE = re.compile(r"\b((?:https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?)", re.IGNORECASE)
LIST_TASKS_RE = re.compile(
    r"(?:\b(?:what|kya|kia|show|list|batao|bataao|btao|dikhao|dikha)\b.{0,40}"
    r"\b(?:tasks?|kaam|kam|schedule|plan|reminders?|karna|krna)\b)"
    r"|(?:\b(?:tasks?|kaam|schedule|plan|reminders?)\b.{0,30}"
    r"\b(?:batao|bataao|btao|dikhao|dikha|kya\s+hain?)\b)"
    r"|(?:\b(?:my|mere|meray|mera|meri)\s+(?:tasks?|schedule|kaam|reminders?|plan)\b)",
    re.IGNORECASE,
)
CREATE_TASK_RE = re.compile(
    r"\b(?:remind|reminder|yaad|tasks?|todo|to-do|meeting|appointment|deadline|"
    r"schedule kar|add kar|add to)\b"
    # Urdu obligation: "karna hai", "jana hai", "padhni hai", "milne hain"...
    r"|\b\w+(?:na|ni|ne)\s+(?:hai|h|hain|he)\b",
    re.IGNORECASE,
)
WANTS_ADD_RE = re.compile(
    r"\b(?:add|remind|reminder|set|yaad\s+(?:dila|karwa|krwa)\w*)\b", re.IGNORECASE
)
TOMORROW_RE =re.compile(r"\b(?:tomorrow|kal)\b", re.IGNORECASE)
TODAY_RE = re.compile(r"\b(?:today|aaj|aj)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Intent:
    kind: IntentKind
    scope: Literal["today", "tomorrow", "upcoming"] | None = None
    site_name: str | None = None
    site_url: str | None = None


def _find_site(text: str) -> tuple[str, str] | None:
    # An explicit address wins over a known name ("github.com/user" > "github").
    if m := DOMAIN_RE.search(text):
        raw = m.group(1).rstrip(".,!?")
        url = raw if raw.lower().startswith("http") else f"https://{raw}"
        return raw, url
    lowered = text.lower()
    for key, site in KNOWN_SITES.items():
        if re.search(rf"\b{re.escape(key)}\b", lowered):
            return site
    return None


def detect_intent(text: str) -> Intent:
    if YOUTUBE_RE.search(text):
        return Intent("youtube")

    if OPEN_VERB_RE.search(text) and (site := _find_site(text)):
        return Intent("open_website", site_name=site[0], site_url=site[1])

    if LIST_TASKS_RE.search(text) and not WANTS_ADD_RE.search(text):
        scope = "tomorrow" if TOMORROW_RE.search(text) else "today" if TODAY_RE.search(text) else "upcoming"
        return Intent("list_tasks", scope=scope)

    if CREATE_TASK_RE.search(text):
        return Intent("create_task")

    return Intent("chat")


_YT_NOISE = re.compile(
    r"\b(?:youtube|you tube|yt|on|pe|par|per|play|chalao|chala do|chalado|lagao|laga do|"
    r"search|dhundo|dhoondo|find|open|kholo|khol|karo|kar do|please|plz|mujhe|video|videos|"
    r"song|gana|gaana)\b",
    re.IGNORECASE,
)


def fallback_youtube_query(text: str) -> str:
    query = _YT_NOISE.sub(" ", text)
    return re.sub(r"\s+", " ", query).strip(" ,.!?-:")[:200]
