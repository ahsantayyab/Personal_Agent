"""Memory storage and retrieval."""

import re
from collections.abc import Sequence

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.modules.memory.models import CATEGORIES, Memory

SENSITIVE_RE = re.compile(
    r"\b(?:password|passcode|pass\s*word|pin|otp|cnic|nic\s*(?:no|number)|id\s*card|passport|"
    r"bank|account\s*(?:no|number)|iban|card\s*(?:no|number)|cvv|credit\s*card|debit\s*card|"
    r"salary|tankhwah|loan|qarz|medical|medicine|dawai|disease|bimari|illness|diagnos\w*|"
    r"address|ghar\s+ka\s+pata|phone\s*(?:no|number)|mobile\s*(?:no|number)|\d{5}-\d{7}-\d)\b",
    re.IGNORECASE,
)


def looks_sensitive(content: str) -> bool:
    return bool(SENSITIVE_RE.search(content))


def list_memories(db: Session, category: str | None = None, query: str | None = None) -> Sequence[Memory]:
    if query:
        ids = search_ids(db, query, limit=100)
        if not ids:
            return []
        memories = db.scalars(select(Memory).where(Memory.id.in_(ids))).all()
        order = {memory_id: i for i, memory_id in enumerate(ids)}
        result = sorted(memories, key=lambda m: order[m.id])
    else:
        result = list(db.scalars(select(Memory).order_by(Memory.updated_at.desc(), Memory.id.desc())).all())
    return [m for m in result if not category or m.category == category]


def create_memory(
    db: Session, content: str, category: str = "other", sensitive: bool | None = None, source: str = "chat"
) -> Memory:
    content = content.strip()
    memory = Memory(
        content=content,
        category=category if category in CATEGORIES else "other",
        sensitive=looks_sensitive(content) if sensitive is None else sensitive,
        source=source,
    )
    db.add(memory)
    db.flush()
    return memory


def update_memory(db: Session, memory: Memory, changes: dict) -> Memory:
    for field in ("content", "category", "sensitive"):
        if changes.get(field) is not None:
            setattr(memory, field, changes[field])
    memory.updated_at = utcnow()
    db.flush()
    return memory


def _fts_query(query: str) -> str:
    words = [w for w in re.findall(r"\w+", query.lower()) if len(w) > 1][:12]
    # Each word as a quoted prefix term, OR-ed: "ammi"* OR "birthday"*
    return " OR ".join(f'"{w}"*' for w in words)


def search_ids(db: Session, query: str, limit: int = 5) -> list[int]:
    match = _fts_query(query)
    if not match:
        return []
    rows = db.execute(
        text("SELECT rowid FROM memories_fts WHERE memories_fts MATCH :q ORDER BY rank LIMIT :n"),
        {"q": match, "n": limit},
    ).all()
    return [row[0] for row in rows]


def find_best(db: Session, query: str) -> Memory | None:
    ids = search_ids(db, query, limit=1)
    return db.get(Memory, ids[0]) if ids else None


def relevant_for_prompt(db: Session, message: str, limit: int = 6) -> list[str]:
    """Memories to give the AI for this message: best matches + a few recent ones. Never sensitive ones."""
    chosen: list[Memory] = []
    for memory_id in search_ids(db, message, limit=limit * 2):
        memory = db.get(Memory, memory_id)
        if memory and not memory.sensitive:
            chosen.append(memory)
    recent = db.scalars(
        select(Memory).where(Memory.sensitive.is_(False)).order_by(Memory.updated_at.desc()).limit(3)
    ).all()
    for memory in recent:
        if memory not in chosen:
            chosen.append(memory)
    return [m.content for m in chosen[:limit]]
