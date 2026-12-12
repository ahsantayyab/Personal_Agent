"""Chat API. Replies stream as Server-Sent Events (SSE).

Messages that ask Alexa to *do* something get a single reply instead of an LLM stream:
harmless things (volume, YouTube list, playing a picked video) are done directly; anything
important gets an approval card (`message.action`) that waits for "haan" or the button.

Event sequence for POST /api/chat/conversations/{id}/messages:
    user_message  {"message": MessageOut, "conversation_title": str}
    intent        {"kind": "chat" | "create_task" | ...}
    token         {"text": "..."}               (repeated)
    done          {"message": MessageOut}       on success
    error         {"error": str, "message": MessageOut | null}   if the model fails
"""

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, sessionmaker

from app.ai.prompts import build_system_prompt
from app.assistant import service as assistant
from app.assistant.intents import Intent, detect_intent
from app.assistant.understand import understand
from app.ai.provider import AIProvider, AIProviderError, ChatMessage
from app.ai.registry import get_ai_provider
from app.core.time import local_now, utcnow
from app.db.session import get_db
from app.modules.actions.executors import context_from_app
from app.modules.chat import service
from app.modules.memory import service as memory_service
from app.modules.chat.models import Conversation
from app.modules.chat.schemas import (
    ConversationDetail,
    ConversationOut,
    MessageCreate,
    MessageOut,
)

logger = logging.getLogger("alexa.chat")

router = APIRouter(prefix="/chat", tags=["chat"])


def _get_or_404(db: Session, conversation_id: int) -> Conversation:
    conversation = service.get_conversation(db, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(db: Session = Depends(get_db)):
    return service.list_conversations(db)


@router.post("/conversations", response_model=ConversationOut, status_code=201)
def create_conversation(db: Session = Depends(get_db)):
    conversation = service.create_conversation(db)
    db.commit()
    return conversation


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, conversation_id)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int, db: Session = Depends(get_db)) -> Response:
    service.delete_conversation(db, _get_or_404(db, conversation_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


FAST_KINDS = {"confirm", "deny", "media", "play_result"}


def _model_name(provider: AIProvider) -> str:
    """The model that actually answered (cloud, or the local fallback)."""
    return getattr(provider, "answered_by", provider).model


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _save_assistant_reply(
    session_factory: sessionmaker[Session],
    conversation_id: int,
    *,
    content: str,
    reply_status: str,
    model: str | None,
    action_id: int | None = None,
) -> dict[str, Any] | None:
    """Store the reply in its own session (the request's session is closed by now)."""
    with session_factory() as db:
        conversation = service.get_conversation(db, conversation_id)
        if conversation is None:  # deleted while the reply was streaming
            return None
        message = service.add_message(
            db, conversation, role="assistant", content=content,
            status=reply_status, model=model, action_id=action_id,
        )
        db.commit()
        return MessageOut.model_validate(message).model_dump(mode="json")


@router.post("/conversations/{conversation_id}/messages")
def send_message(
    conversation_id: int,
    body: MessageCreate,
    request: Request,
    db: Session = Depends(get_db),
    provider: AIProvider = Depends(get_ai_provider),
) -> StreamingResponse:
    settings = request.app.state.settings
    session_factory = request.app.state.session_factory
    conversation = _get_or_404(db, conversation_id)

    history = service.build_history(conversation.messages, settings.ai_history_messages)
    user_message = service.add_message(db, conversation, role="user", content=body.content)
    db.commit()

    now_local = local_now(settings.timezone)
    state = assistant.conversation_state(db, conversation_id, utcnow())
    upcoming = assistant.upcoming_for_prompt(db, now_local, settings.timezone)
    memories = memory_service.relevant_for_prompt(db, body.content)
    prompt = [
        ChatMessage("system", build_system_prompt(now_local, settings.timezone, upcoming, memories)),
        *history,
        ChatMessage("user", body.content),
    ]
    first_event = {
        "message": MessageOut.model_validate(user_message).model_dump(mode="json"),
        "conversation_title": conversation.title,
    }
    app = request.app

    async def decide() -> Intent:
        rules = detect_intent(
            body.content, has_pending=state.pending is not None, has_results=bool(state.results)
        )
        # Short, unambiguous commands are answered by the rules instantly.
        if rules.kind in FAST_KINDS:
            return rules
        understood = await understand(
            provider, body.content, now_local=now_local, timezone=settings.timezone,
            has_pending=state.pending is not None, results=state.results, history=history,
            tasks=upcoming,
        )
        return understood or rules

    async def action_reply(intent: Intent) -> AsyncIterator[str]:
        """Requests to *do* something: act directly (harmless) or show an approval card."""
        reply = await assistant.handle_intent(
            intent, body.content,
            provider=provider, session_factory=session_factory,
            make_context=lambda session: context_from_app(app, session),
            timezone=settings.timezone, now_local=now_local, conversation_id=conversation_id,
            state=state,
        )
        yield _sse("token", {"text": reply.text})
        saved = _save_assistant_reply(
            session_factory, conversation_id, content=reply.text, reply_status="complete",
            model=_model_name(provider) if reply.used_model else None, action_id=reply.action_id,
        )
        yield _sse("done", {"message": saved})

    async def chat_reply() -> AsyncIterator[str]:
        parts: list[str] = []
        error: str | None = None
        try:
            try:
                async for chunk in provider.stream_chat(prompt):
                    parts.append(chunk)
                    yield _sse("token", {"text": chunk})
            except AIProviderError as exc:
                error = str(exc)
                logger.warning("Chat reply failed: %s", error)
        except BaseException:
            # The client went away (Stop button, closed tab): keep what was written.
            if parts:
                _save_assistant_reply(
                    session_factory, conversation_id,
                    content="".join(parts), reply_status="interrupted", model=_model_name(provider),
                )
            raise

        saved = _save_assistant_reply(
            session_factory, conversation_id,
            content="".join(parts),
            reply_status="error" if error else "complete",
            model=_model_name(provider),
        )
        if error:
            yield _sse("error", {"error": error, "message": saved})
        else:
            yield _sse("done", {"message": saved})

    async def event_stream() -> AsyncIterator[str]:
        yield _sse("user_message", first_event)
        intent = await decide()
        # Tells the page early whether this is a normal (streamed) reply, so it can start speaking at once.
        yield _sse("intent", {"kind": intent.kind})
        body_stream = chat_reply() if intent.kind == "chat" else action_reply(intent)
        async for event in body_stream:
            yield event

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
