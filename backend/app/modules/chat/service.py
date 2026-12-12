"""Conversation storage and prompt assembly. No HTTP here."""

import re
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.provider import ChatMessage
from app.core.time import utcnow
from app.modules.chat.models import DEFAULT_TITLE, Conversation, Message

TITLE_LENGTH = 60


def list_conversations(db: Session, limit: int = 100) -> Sequence[Conversation]:
    query = select(Conversation).order_by(Conversation.updated_at.desc()).limit(limit)
    return db.scalars(query).all()


def create_conversation(db: Session) -> Conversation:
    conversation = Conversation()
    db.add(conversation)
    db.flush()
    return conversation


def get_conversation(db: Session, conversation_id: int) -> Conversation | None:
    return db.get(Conversation, conversation_id)


def delete_conversation(db: Session, conversation: Conversation) -> None:
    db.delete(conversation)


def make_title(text: str) -> str:
    title = re.sub(r"\s+", " ", text).strip()
    return title if len(title) <= TITLE_LENGTH else title[: TITLE_LENGTH - 1].rstrip() + "…"


def add_message(
    db: Session,
    conversation: Conversation,
    *,
    role: str,
    content: str,
    status: str = "complete",
    model: str | None = None,
    action_id: int | None = None,
) -> Message:
    message = Message(role=role, content=content, status=status, model=model, action_id=action_id)
    conversation.messages.append(message)
    conversation.updated_at = utcnow()
    if role == "user" and conversation.title == DEFAULT_TITLE:
        conversation.title = make_title(content)
    db.flush()
    return message


def build_history(messages: Sequence[Message], limit: int) -> list[ChatMessage]:
    """The most recent usable messages, oldest first. Failed replies are left out."""
    if limit <= 0:
        return []
    usable = [m for m in messages if m.status != "error" and m.content.strip()]
    return [ChatMessage(role=m.role, content=m.content) for m in usable[-limit:]]  # type: ignore[arg-type]
