from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.actions import service
from app.modules.actions.executors import ExecutionContext
from app.modules.actions.models import PendingAction
from app.modules.actions.schemas import ActionOut, ApproveRequest

router = APIRouter(prefix="/actions", tags=["actions"])


def _get_or_404(db: Session, action_id: int) -> PendingAction:
    action = db.get(PendingAction, action_id)
    if action is None:
        raise HTTPException(status_code=404, detail="Action not found")
    return action


@router.get("", response_model=list[ActionOut])
def list_actions(status: str | None = None, db: Session = Depends(get_db)):
    """Audit log of everything AURA proposed and did (newest first)."""
    query = select(PendingAction).order_by(PendingAction.id.desc()).limit(200)
    if status:
        query = query.where(PendingAction.status == status)
    return db.scalars(query).all()


@router.get("/{action_id}", response_model=ActionOut)
def get_action(action_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, action_id)


@router.post("/{action_id}/approve", response_model=ActionOut)
def approve_action(
    action_id: int, body: ApproveRequest, request: Request, db: Session = Depends(get_db)
):
    action = _get_or_404(db, action_id)
    ctx = ExecutionContext(
        db=db,
        timezone=request.app.state.settings.timezone,
        open_url=request.app.state.open_url,
    )
    try:
        service.approve(db, action, ctx, body.edits)
    except service.ActionStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except service.ActionEditError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.commit()
    return action


@router.post("/{action_id}/reject", response_model=ActionOut)
def reject_action(action_id: int, db: Session = Depends(get_db)):
    action = _get_or_404(db, action_id)
    try:
        service.reject(db, action)
    except service.ActionStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.commit()
    return action
