from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database.session import get_db
from app.models.entities import Alert, User
from app.schemas.schemas import AlertCreate, AlertOut
from app.services.alert_service import (
    create_alert_for_incident,
    get_unread_alert_count,
    list_alerts,
)

router = APIRouter(prefix="/api/alerts", tags=["Alerts Management"])


@router.get("", response_model=List[AlertOut])
def get_alerts(
    priority: Optional[str] = Query(default=None),
    is_read: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return list_alerts(db, priority=priority, is_read=is_read)


@router.get("/unread-count")
def unread_alert_count(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return {"unread_count": get_unread_alert_count(db)}


@router.post("", response_model=AlertOut, status_code=status.HTTP_201_CREATED)
def create_alert(
    payload: AlertCreate,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    try:
        return create_alert_for_incident(
            db,
            incident_id=payload.incident_id,
            message=payload.message,
            priority=payload.priority,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/{alert_id}/read", response_model=AlertOut)
def mark_alert_read(
    alert_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.is_read = True
    db.commit()
    db.refresh(alert)
    return alert


@router.patch("/read-all")
def mark_all_alerts_read(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    updated = db.query(Alert).filter(Alert.is_read.is_(False)).update({"is_read": True})
    db.commit()
    return {"marked_read": updated}
