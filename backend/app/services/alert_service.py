from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.entities import Alert, Incident


def create_alert_for_incident(
    db: Session,
    incident_id: int,
    message: str,
    priority: str = "MEDIUM",
) -> Alert:
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise ValueError(f"Incident {incident_id} not found")
    alert = Alert(
        incident_id=incident_id,
        message=message,
        priority=priority.upper(),
        is_read=False,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def list_alerts(
    db: Session,
    priority: Optional[str] = None,
    is_read: Optional[bool] = None,
) -> List[Alert]:
    q = db.query(Alert)
    if priority and priority.lower() != "all":
        q = q.filter(Alert.priority == priority.upper())
    if is_read is not None:
        q = q.filter(Alert.is_read == is_read)
    return q.order_by(Alert.created_at.desc()).all()


def get_unread_alert_count(db: Session) -> int:
    return db.query(Alert).filter(Alert.is_read.is_(False)).count()
