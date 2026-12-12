"""Decide whether a chat message asks Alexa to *do* something.

Deterministic keyword rules (English + Roman Urdu), not the LLM: predictable,
instant and testable. Anything not matched is ordinary conversation.
"""

import re
from dataclasses import dataclass
from typing import Literal

IntentKind = Literal[
    "chat",
    "create_task",
    "list_tasks",
    "youtube_search",  # show a numbered list of videos
    "youtube_play",    # play the top result for a query
    "play_result",     # "teesra wala chala do": play result N from the last list
    "media",           # volume / pause / next
    "open_website",
    "web_search",      # look something up and answer from it
    "google_search",   # open a Google search in the browser
    "remember",        # "yaad rakhna ke ..." → save a memory (asks first)
    "forget",          # "bhool jao ..." → delete a memory (asks first)
    "list_memories",   # "mere baare mein kya yaad hai?"
    "plan_day",        # "kal ka plan banao"
    "reschedule_task", # "gym ko 7 baje kar do" (cloud model only)
    "confirm",         # "haan kar do": approve the waiting card
    "deny",            # "nahi": cancel the waiting card
]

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
RESCHEDULE_RE = re.compile(
    r"\b(?:reschedule|shift|postpone)\b"
    r"|\b(?:wala|wali|wale)\s+(?:kaam|task)\b.*\b(?:kar|kr)\s*(?:do|dein|dena|dijiye)\b"
    r"|\b(?:time|waqt)\s+(?:badal|change)",
    re.IGNORECASE,
)
_RESCHEDULE_TITLE = re.compile(r"^(.*?)\s+(?:wala|wali|wale|ko|ka\s+time|ki\s+time)\b", re.IGNORECASE)


def reschedule_title(text: str) -> str:
    match = _RESCHEDULE_TITLE.search(text.strip())
    return match.group(1).strip(" ,.!?") if match else ""


TOMORROW_RE = re.compile(r"\b(?:tomorrow|kal)\b", re.IGNORECASE)
TODAY_RE = re.compile(r"\b(?:today|aaj|aj)\b", re.IGNORECASE)


YT_SEARCH_VERB_RE = re.compile(r"\b(?:search|dhundo|dhoondo|dhoondho|dhundho|find|dikhao|list)\b", re.IGNORECASE)
PLAY_VERB_RE = re.compile(
    r"\b(?:play|chalao|chala\s*do|chla\s*do|lagao|laga\s*do|sunao|suna\s*do|bajao|baja\s*do)\b",
    re.IGNORECASE,
)
MEDIA_THING_RE = re.compile(r"\b(?:songs?|gaana|gana|gaane|gane|music|naat|qawwali|video|nasheed)\b", re.IGNORECASE)

ORDINALS = {
    1: r"pehla|pehli|pehle|pahla|pahli|first|1st|ek",
    2: r"dusra|doosra|dusri|doosri|second|2nd|do",
    3: r"teesra|tisra|teesri|tisri|third|3rd|teen",
    4: r"chautha|chotha|chauthi|chothi|fourth|4th|char|chaar",
    5: r"panchwa|paanchwa|panchwan|paanchwan|panchwi|fifth|5th|panch|paanch",
}
PLAY_RESULT_RE = re.compile(
    r"\b(?:(?P<word>" + "|".join(ORDINALS.values()) + r")|(?:number|no\.?|#)\s*(?P<num1>\d)|(?P<num2>\d))\s*"
    r"(?:wala|wali|wale|number|no\b|result|video|song|gaana)?\b.{0,20}?"
    r"(?:play|chalao|chala\s*do|chla\s*do|lagao|laga\s*do|kholo|sunao|bajao|wala|wali)",
    re.IGNORECASE,
)

VOLUME_RE = re.compile(r"\b(?:volume|awaz|aawaz|awaaz|aavaz|sound|avaz)\b", re.IGNORECASE)
UP_RE = re.compile(r"\b(?:barhao|barha|badhao|badha|zyada|ziada|zyda|ziyada|up|increase|tez|ooncha|uncha|oonchi|unchi|louder|high)\b", re.IGNORECASE)
DOWN_RE = re.compile(r"\b(?:kam|kum|ghatao|down|decrease|halka|halki|dheema|dheemi|low|lower|quiet)\b", re.IGNORECASE)
SOUND_MUTE_RE = re.compile(r"\b(?:mute|band|bnd|off)\b", re.IGNORECASE)
PERCENT_RE = re.compile(r"\b(\d{1,3})\s*(?:%|percent|fisad)?", re.IGNORECASE)
PAUSE_RE = re.compile(r"^\W*(?:(?:video|song|gaana|music)\s+)?(?:pause|ruko|roko|rok\s*do|ruk\s*jao|stop|resume|play|chalao|dobara\s+chalao|wapis\s+chalao)(?:\s+(?:karo|kar\s*do|kr\s*do|it|music|video|song|gaana))?\W*$", re.IGNORECASE)
NEXT_RE = re.compile(r"^\W*(?:next|agla|agli|agle)(?:\s+(?:song|gaana|video|track|wala|chalao|lagao|karo|chala\s*do))*\W*$", re.IGNORECASE)
PREV_RE = re.compile(r"^\W*(?:previous|prev|pichla|pichli|pichle|peechay\s+wala)(?:\s+(?:song|gaana|video|track|wala|chalao|lagao|karo|chala\s*do))*\W*$", re.IGNORECASE)

GOOGLE_RE = re.compile(r"\b(?:google|internet|net|web|online)\b", re.IGNORECASE)
WEB_VERB_RE = re.compile(r"\b(?:search|dhundo|dhoondo|dhoondho|dhundho|google\s+karo|look\s+up|find)\b", re.IGNORECASE)
_WEB_NOISE = re.compile(
    r"\b(?:google|internet|net|web|online|pe|par|per|on|mein|me|search|karo|kro|kar\s*do|kr\s*do|dhundo|dhoondo|"
    r"dhoondho|dhundho|look\s+up|find|please|plz|mujhe|mere\s+liye|zara|about|ke\s+baare\s+mein)\b",
    re.IGNORECASE,
)


def web_query(text: str) -> str:
    return re.sub(r"\s+", " ", _WEB_NOISE.sub(" ", text)).strip(" ,.!?-:")[:200]


REMEMBER_RE = re.compile(
    r"\b(?:yaad\s+(?:rakh(?:na|o|ein|en|lo|lena|naa|iye)|kar\s*lo|karlo|kar\s*lein)|remember\s+(?:that|this)|"
    r"note\s+kar\s*(?:lo|lein|lijiye)|mat\s+bhoolna|dhyan\s+rakhna)\b",
    re.IGNORECASE,
)
REMEMBER_PREFIX = re.compile(
    r"^.*?\b(?:yaad\s+(?:rakh\w*|kar\s*lo|karlo|kar\s*lein)|remember\s+(?:that|this)|note\s+kar\s*\w*|"
    r"mat\s+bhoolna|dhyan\s+rakhna)\b[\s:,]*(?:(?:ke|ki|that|k)\b[\s:,]*)?",
    re.IGNORECASE,
)
FORGET_RE = re.compile(
    r"\b(?:bhool\s+ja(?:o|ao|na|iye)|bhula\s+do|forget(?:\s+(?:that|about))?|memory\s+(?:se|say)\s+(?:hata|nikal|delete)\w*)\b",
    re.IGNORECASE,
)
LIST_MEMORIES_RE = re.compile(
    r"(?:kya\s+(?:yaad|pata|maloom)\s+(?:hai\s+)?(?:mere|meray)\s+(?:baare|bare))|"
    r"(?:(?:mere|meray)\s+(?:baare|bare)\s+(?:mein|me|main)\s+(?:kya|kia)\s+(?:yaad|pata|jaanti|janti|maloom))|"
    r"what\s+do\s+you\s+(?:remember|know)\s+about\s+me|\b(?:my|meri)\s+memories\b",
    re.IGNORECASE,
)
PLAN_RE = re.compile(
    r"\b(?:plan|schedule)\b.{0,30}\b(?:banao|bana\s*do|bnao|bna\s*do|karo|kar\s*do|make|create|build)\b|"
    r"\bplan\s+(?:my|mera|meri)\s+(?:day|din)\b|\b(?:din|day)\s+(?:ka\s+)?plan\b",
    re.IGNORECASE,
)


def memory_content(text: str) -> str:
    """The fact to remember: after "yaad rakhna ke ..." or before "... yaad rakhna"."""
    content = REMEMBER_PREFIX.sub("", text).strip(" ,.!?-:")
    if not content:
        content = REMEMBER_RE.sub(" ", text)
        content = re.sub(r"\b(?:please|plz|mujhe|ye|yeh|baat|bhi)\b", " ", content, flags=re.IGNORECASE)
        content = re.sub(r"\s+", " ", content).strip(" ,.!?-:")
    return content[:1000]


YES_RE = re.compile(
    r"^\W*(?:haan|han|ha|haa|haaan|hn|ji|jee|ji\s+haan|yes|yeah|yep|ok|okay|theek|thik|sure|done|kar\s*do|kardo|krdo|kr\s*do|"
    r"haan\s+kar\s*do|haan\s+ji|bilkul|zaroor|go\s+ahead|confirm|approve)"
    r"(?:\s+(?:hai|he|h|kar\s*do|kardo|krdo|ji|please|plz|do|karo|kro|haan|kar\s*lo))*\W*$",
    re.IGNORECASE,
)
# A yes-word anywhere in the sentence. The cloud model may only approve a card when one is present,
# so a misheard or echoed sentence can never approve an action.
YES_WORD_RE = re.compile(
    r"\b(?:haan|han|haa|ha|ji|jee|yes|yeah|yep|ok|okay|theek|thik|sure|done|bilkul|zaroor|approve|confirm|"
    r"kar\s*do|kardo|krdo|kr\s*do|laga\s*do|chala\s*do|khol\s*do|go\s+ahead)\b",
    re.IGNORECASE,
)
NO_RE = re.compile(
    r"^\W*(?:nahi|nahin|nai|na|no|nope|mat|mat\s+karo|rehne\s+do|rehnay\s+do|cancel|chhoro|chodo|chhor\s*do|reject)"
    r"(?:\s+(?:karo|kro|do|ji|please|yaar|isay|ise|isko|rehne\s+do|rehnay\s+do|mat\s+karo|cancel\s+karo|thanks))*\W*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Intent:
    kind: IntentKind
    scope: Literal["today", "tomorrow", "upcoming"] | None = None
    site_name: str | None = None
    site_url: str | None = None
    query: str | None = None
    number: int | None = None
    command: str | None = None
    amount: int | None = None
    content: str | None = None
    category: str | None = None
    sensitive: bool | None = None
    start: str | None = None  # "HH:MM" for plan_day
    priority: str | None = None
    duration: int | None = None
    task_category: str | None = None
    # Filled by the cloud model's understanding (rules leave them empty):
    title: str | None = None
    when_text: str | None = None
    when_iso: str | None = None
    recurrence: str | None = None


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


def _ordinal(match: re.Match[str]) -> int | None:
    if match.group("num1") or match.group("num2"):
        return int(match.group("num1") or match.group("num2"))
    word = match.group("word").lower()
    for number, pattern in ORDINALS.items():
        if re.fullmatch(pattern, word):
            return number
    return None


# "awaz aa rahi hai?", "awaz nahi aa rahi", "kuch bolo": the user can't hear Alexa. That is a
# question to answer out loud, never a reason to press volume or mute keys.
HEARING_RE = re.compile(
    r"\b(?:awaz|aawaz|awaaz|aavaz|avaz|voice|sound)\b.*\b(?:aa|aati|aata|aa\s*rahi|aa\s*raha|sunai|sunayi|"
    r"sun\s*(?:nahi|nahin)|nahi\s+hai|nahin\s+hai)\b"
    r"|\b(?:kuch|kuchh|kch)\s+bolo\b|\bbolo\s+na\b|\bbol\s*(?:kyun|kyon)\s+nahi\b|\bcan'?t\s+hear\s+you\b",
    re.IGNORECASE,
)
CONTROL_VERB_RE = re.compile(
    r"\b(?:barhao|barha|badhao|badha|tez|kam|kum|ghatao|up|down|increase|decrease|mute\s+karo|band\s+karo|"
    r"full|set|\d{1,3})\b",
    re.IGNORECASE,
)


def is_hearing_question(text: str) -> bool:
    return bool(HEARING_RE.search(text)) and not CONTROL_VERB_RE.search(text)


def detect_media(text: str) -> Intent | None:
    if is_hearing_question(text):
        return None
    if VOLUME_RE.search(text):
        number = PERCENT_RE.search(text)
        amount = int(number.group(1)) if number and int(number.group(1)) <= 100 else None
        if UP_RE.search(text):
            return Intent("media", command="volume_up", amount=amount or 10)
        if DOWN_RE.search(text):
            return Intent("media", command="volume_down", amount=amount or 10)
        if SOUND_MUTE_RE.search(text):
            return Intent("media", command="mute")
        if amount is not None:
            return Intent("media", command="set_volume", amount=amount)
    if PAUSE_RE.search(text):
        return Intent("media", command="play_pause")
    if NEXT_RE.search(text):
        return Intent("media", command="next")
    if PREV_RE.search(text):
        return Intent("media", command="previous")
    return None


def detect_intent(text: str, *, has_pending: bool = False, has_results: bool = False) -> Intent:
    """`has_pending`: an approval card is waiting. `has_results`: a YouTube list was shown."""
    if has_pending:
        if YES_RE.search(text):
            return Intent("confirm")
        if NO_RE.search(text):
            return Intent("deny")

    if has_results and (m := PLAY_RESULT_RE.search(text)) and (n := _ordinal(m)):
        return Intent("play_result", number=n)

    if media := detect_media(text):
        return media

    if LIST_MEMORIES_RE.search(text):
        return Intent("list_memories")
    if FORGET_RE.search(text):
        query = FORGET_RE.sub(" ", text).strip(" ,.!?-:")
        return Intent("forget", query=query or text)
    if REMEMBER_RE.search(text) and (content := memory_content(text)):
        return Intent("remember", content=content)
    if PLAN_RE.search(text):
        return Intent("plan_day", scope="tomorrow" if TOMORROW_RE.search(text) else "today")

    if YOUTUBE_RE.search(text):
        query = fallback_youtube_query(text)
        if PLAY_VERB_RE.search(text) and not YT_SEARCH_VERB_RE.search(text) and query:
            return Intent("youtube_play", query=query)
        return Intent("youtube_search", query=query)

    if WEB_VERB_RE.search(text) and (query := web_query(text)):
        return Intent("google_search" if GOOGLE_RE.search(text) else "web_search", query=query)

    if PLAY_VERB_RE.search(text) and MEDIA_THING_RE.search(text):
        query = fallback_youtube_query(text)
        if query:
            return Intent("youtube_play", query=query)

    if OPEN_VERB_RE.search(text) and (site := _find_site(text)):
        return Intent("open_website", site_name=site[0], site_url=site[1])

    if LIST_TASKS_RE.search(text) and not WANTS_ADD_RE.search(text):
        scope = "tomorrow" if TOMORROW_RE.search(text) else "today" if TODAY_RE.search(text) else "upcoming"
        return Intent("list_tasks", scope=scope)

    if RESCHEDULE_RE.search(text) and (title := reschedule_title(text)):
        return Intent("reschedule_task", title=title)

    if CREATE_TASK_RE.search(text):
        return Intent("create_task")

    return Intent("chat")


_YT_NOISE = re.compile(
    r"\b(?:youtube|you tube|yt|on|pe|par|per|play|chalao|chala do|chalado|lagao|laga do|"
    r"search|dhundo|dhoondo|dhoondho|dhundho|find|open|kholo|khol|karo|kar do|kr do|please|plz|mujhe|"
    r"video|videos|song|gana|gaana|sunao|suna do|bajao|baja do|dikhao|list|ka|ki|ke|koi|ek|kuch)\b",
    re.IGNORECASE,
)


def fallback_youtube_query(text: str) -> str:
    query = _YT_NOISE.sub(" ", text)
    return re.sub(r"\s+", " ", query).strip(" ,.!?-:")[:200]
