"""Propose → approve → execute → verify. Nothing runs without an explicit approval."""

import logging

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.modules.actions.executors import EXECUTORS, ExecutionContext
from app.modules.actions.models import PendingAction

logger = logging.getLogger("alexa.actions")


class ActionStateError(Exception):
    """The action is not awaiting approval (already approved, rejected, ...)."""


class ActionEditError(ValueError):
    """The user's edits are not valid."""


def propose(
    db: Session,
    kind: str,
    payload: BaseModel,
    *,
    timezone: str,
    conversation_id: int | None = None,
) -> PendingAction:
    executor = EXECUTORS[kind]
    validated = executor.payload_model.model_validate(payload.model_dump())
    action = PendingAction(
        kind=kind,
        summary=executor.summarize(validated, timezone)[:300],
        payload=validated.model_dump(mode="json"),
        risk=executor.risk,
        conversation_id=conversation_id,
    )
    db.add(action)
    db.flush()
    return action


def reject(db: Session, action: PendingAction) -> PendingAction:
    if action.status != "awaiting":
        raise ActionStateError(f"Action is already {action.status}")
    action.status = "rejected"
    action.decided_at = utcnow()
    db.flush()
    return action


def approve(
    db: Session, action: PendingAction, ctx: ExecutionContext, edits: dict | None = None
) -> PendingAction:
    """Run exactly what the user approved (plus their edits), then verify it."""
    if action.status != "awaiting":
        raise ActionStateError(f"Action is already {action.status}")

    executor = EXECUTORS[action.kind]
    try:
        payload = executor.payload_model.model_validate({**action.payload, **(edits or {})})
        if getattr(payload, "time_guessed", False) and edits and "scheduled_at" in edits:
            original = executor.payload_model.model_validate(action.payload)
            if payload.scheduled_at != original.scheduled_at:  # the user picked the time in the card
                payload = payload.model_copy(update={"time_guessed": False})
    except ValidationError as exc:
        raise ActionEditError(exc.errors()[0]["msg"]) from exc

    action.payload = payload.model_dump(mode="json")
    action.summary = executor.summarize(payload, ctx.timezone)[:300]
    action.status = "executing"
    action.decided_at = utcnow()
    db.flush()

    try:
        result = executor.execute(ctx, payload)
        db.flush()
        verified, note = executor.verify(ctx, payload, result)
        action.result = result
        action.verified = verified
        action.verification_note = note[:300]
        action.status = "done"
    except Exception as exc:  # report any failure on the card instead of crashing
        logger.exception("Action %s (%s) failed", action.id, action.kind)
        db.rollback()
        db.add(action)
        action.status = "failed"
        action.decided_at = action.decided_at or utcnow()
        action.error = f"{type(exc).__name__}: {exc}"[:500]
    action.completed_at = utcnow()
    db.flush()
    return action


def run_now(
    db: Session,
    kind: str,
    payload: BaseModel,
    ctx: ExecutionContext,
    *,
    conversation_id: int | None = None,
) -> PendingAction:
    """For harmless actions (`executor.auto`): record, run and verify in one step.
    They still go through the same table, so there is a full history."""
    if not EXECUTORS[kind].auto:
        raise ValueError(f"{kind} needs the user's approval")
    action = propose(db, kind, payload, timezone=ctx.timezone, conversation_id=conversation_id)
    return approve(db, action, ctx)
