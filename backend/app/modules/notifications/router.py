from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.db.session import get_db
from app.modules.notifications.models import Notification
from app.modules.notifications.schemas import NotificationOut

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(unread_only: bool = False, limit: int = 50, db: Session = Depends(get_db)):
    query = select(Notification).order_by(Notification.id.desc()).limit(min(max(limit, 1), 200))
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    return db.scalars(query).all()


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: int, db: Session = Depends(get_db)):
    notification = db.get(Notification, notification_id)
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    notification.read_at = notification.read_at or utcnow()
    db.commit()
    return notification


@router.post("/read-all", status_code=204)
def mark_all_read(db: Session = Depends(get_db)) -> None:
    db.execute(update(Notification).where(Notification.read_at.is_(None)).values(read_at=utcnow()))
    db.commit()
