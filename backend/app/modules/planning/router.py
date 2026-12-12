"""Planning API: preferences, and proposing a plan for a day (applied only via its approval card)."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import local_now
from app.db.session import get_db
from app.modules.actions import service as action_service
from app.modules.actions.executors import ApplyPlanPayload
from app.modules.actions.schemas import ActionOut
from app.modules.planning import preferences as prefs_service
from app.modules.planning import service
from app.modules.planning.models import Plan

router = APIRouter(tags=["planning"])


class PlanOut(BaseModel):
    id: int
    date: str
    status: str
    items: list[dict]
    unplaced: list[dict]


class ProposeRequest(BaseModel):
    date: date
    start: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class ProposeResponse(BaseModel):
    plan: PlanOut
    action: ActionOut | None  # None when there was nothing to plan
    text: str


@router.get("/preferences", response_model=prefs_service.Preferences)
def get_preferences(db: Session = Depends(get_db)):
    return prefs_service.load(db)


@router.patch("/preferences", response_model=prefs_service.Preferences)
def update_preferences(body: prefs_service.PreferencesUpdate, db: Session = Depends(get_db)):
    try:
        result = prefs_service.save(db, body.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.commit()
    return result


@router.get("/plans", response_model=list[PlanOut])
def list_plans(day: date, db: Session = Depends(get_db)):
    return db.scalars(select(Plan).where(Plan.date == day.isoformat()).order_by(Plan.id.desc())).all()


@router.post("/plans/propose", response_model=ProposeResponse)
def propose(body: ProposeRequest, request: Request, db: Session = Depends(get_db)):
    settings = request.app.state.settings
    plan = service.propose_plan(
        db, body.date, timezone=settings.timezone, now_local=local_now(settings.timezone), start_at=body.start
    )
    action = None
    if plan.items:
        action = action_service.propose(
            db, "apply_plan", ApplyPlanPayload(plan_id=plan.id, date=plan.date, count=len(plan.items)),
            timezone=settings.timezone,
        )
    db.commit()
    return ProposeResponse(plan=PlanOut.model_validate(plan, from_attributes=True), action=action, text=service.plan_text(plan))
