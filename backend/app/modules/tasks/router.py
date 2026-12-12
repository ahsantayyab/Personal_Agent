"""Tasks API. Buttons in the app (done, snooze, add) are direct user actions, so no approval card."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.tasks import service
from app.modules.tasks.models import Task
from app.modules.tasks.schemas import SnoozeRequest, TaskCreate, TaskEventOut, TaskOut, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _get_or_404(db: Session, task_id: int) -> Task:
    task = service.get_task(db, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.get("", response_model=list[TaskOut])
def list_tasks(
    status_filter: Literal["pending", "done", "skipped"] | None = Query(default=None, alias="status"),
    start: datetime | None = None,
    end: datetime | None = None,
    priority: Literal["low", "normal", "high"] | None = None,
    category: str | None = Query(default=None, max_length=40),
    q: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
):
    return service.list_tasks(
        db, status=status_filter, start=start, end=end, priority=priority, category=category, q=q
    )


@router.post("", response_model=TaskOut, status_code=201)
def create_task(body: TaskCreate, db: Session = Depends(get_db)):
    task = service.create_task(db, **body.model_dump())
    db.commit()
    return task


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, task_id)


@router.get("/{task_id}/events", response_model=list[TaskEventOut])
def task_history(task_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, task_id).events


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(task_id: int, body: TaskUpdate, db: Session = Depends(get_db)):
    task = service.update_task(db, _get_or_404(db, task_id), body.model_dump(exclude_unset=True))
    db.commit()
    return task


@router.post("/{task_id}/complete", response_model=TaskOut)
def complete_task(task_id: int, db: Session = Depends(get_db)):
    task = service.finish_task(db, _get_or_404(db, task_id), "done")
    db.commit()
    return task


@router.post("/{task_id}/skip", response_model=TaskOut)
def skip_task(task_id: int, db: Session = Depends(get_db)):
    task = service.finish_task(db, _get_or_404(db, task_id), "skipped")
    db.commit()
    return task


@router.post("/{task_id}/reopen", response_model=TaskOut)
def reopen_task(task_id: int, db: Session = Depends(get_db)):
    task = service.reopen_task(db, _get_or_404(db, task_id))
    db.commit()
    return task


@router.post("/{task_id}/snooze", response_model=TaskOut)
def snooze_task(task_id: int, body: SnoozeRequest, db: Session = Depends(get_db)):
    task = service.snooze_task(db, _get_or_404(db, task_id), body.minutes)
    db.commit()
    return task


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: int, db: Session = Depends(get_db)) -> Response:
    service.delete_task(db, _get_or_404(db, task_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
