import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.security import get_current_user, require_roles
from app.database.session import get_db
from app.models.entities import Alert, CameraTrapSubmission, Incident, IncidentHistory, User
from app.schemas.schemas import (
    IncidentCreate,
    IncidentOut,
    IncidentStatusUpdate,
    IncidentUpdate,
    normalize_category,
    normalize_severity,
    normalize_status,
)
from app.utils.geo_utils import validate_coordinates
from app.services.wildlife_service import (
    create_injured_animal_emergency_alert,
    is_meaningful_note,
)

router = APIRouter(prefix="/api/incidents", tags=["Incidents & History"])


def _generate_incident_code(is_demo: bool = False) -> str:
    prefix = "DEMO-INC" if is_demo else "INC"
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%y%m%d')}-{uuid.uuid4().hex[:4].upper()}"


@router.get("", response_model=List[IncidentOut])
def list_incidents(
    category: Optional[str] = Query(default=None),
    incident_type: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    severity: Optional[str] = Query(default=None),
    sector_id: Optional[int] = Query(default=None),
    is_demo: Optional[bool] = Query(default=None),
    location: Optional[str] = Query(default=None),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    query = db.query(Incident).options(joinedload(Incident.action_logs))

    raw_cat = incident_type or category
    if raw_cat and raw_cat.lower() != "all":
        try:
            query = query.filter(Incident.category == normalize_category(raw_cat))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    if status_filter and status_filter.lower() != "all":
        try:
            query = query.filter(Incident.status == normalize_status(status_filter))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    if severity and severity.lower() != "all":
        try:
            query = query.filter(Incident.severity == normalize_severity(severity))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    if sector_id is not None:
        query = query.filter(Incident.sector_id == sector_id)
    if is_demo is not None:
        query = query.filter(Incident.is_demo == is_demo)
    if date_from is not None:
        query = query.filter(Incident.detected_at >= date_from)
    if date_to is not None:
        query = query.filter(Incident.detected_at <= date_to)
    if location:
        query = query.filter(Incident.location_name.ilike(f"%{location.strip()}%"))
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Incident.title.ilike(pattern),
                Incident.incident_code.ilike(pattern),
                Incident.location_name.ilike(pattern),
                Incident.description.ilike(pattern),
            )
        )

    return query.order_by(Incident.detected_at.desc()).all()


@router.get("/{incident_id}", response_model=IncidentOut)
def get_incident(
    incident_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    incident = (
        db.query(Incident)
        .options(joinedload(Incident.action_logs))
        .filter(Incident.id == incident_id)
        .first()
    )
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


@router.post("", response_model=IncidentOut, status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    validate_coordinates(payload.latitude, payload.longitude)
    raw_cat = payload.incident_type or payload.category
    if not raw_cat:
        raise HTTPException(status_code=422, detail="Either category or incident_type is required")
    try:
        cat = normalize_category(raw_cat)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    conf = payload.confidence_score if payload.confidence_score is not None else (payload.confidence or 0.75)
    src = payload.detection_source or payload.data_source or "field_report"
    img = payload.image_path or payload.image_url

    incident = Incident(
        incident_code=_generate_incident_code(payload.is_demo),
        title=payload.title,
        category=cat,
        severity=payload.severity,
        status="pending",
        data_source=src,
        analysis_method=payload.analysis_method,
        is_demo=payload.is_demo,
        confidence=conf,
        latitude=payload.latitude,
        longitude=payload.longitude,
        location_name=payload.location_name,
        sector_id=payload.sector_id,
        image_url=img,
        annotated_image_url=payload.annotated_image_url,
        secondary_image_url=payload.secondary_image_url,
        description=payload.description,
        ai_summary=payload.ai_summary,
        metadata_json=payload.metadata_json,
        assigned_unit=payload.assigned_unit,
    )
    db.add(incident)
    db.commit()
    db.refresh(incident)

    db.add(
        IncidentHistory(
            incident_id=incident.id,
            updated_by=current_user.id,
            actor_name=f"{current_user.full_name} ({current_user.badge_id})",
            previous_status=None,
            new_status="pending",
            remarks=f"Incident created from {src} ({payload.analysis_method}).",
        )
    )
    db.add(
        Alert(
            incident_id=incident.id,
            message=f"New {incident.severity.upper()} incident: {incident.title} at {incident.location_name}",
            priority=incident.severity.upper(),
            is_read=False,
        )
    )
    db.commit()
    db.refresh(incident)
    return incident


@router.put("/{incident_id}", response_model=IncidentOut)
def update_incident(
    incident_id: int,
    payload: IncidentUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "senior_ranger", "officer"])),
):
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    data = payload.model_dump(exclude_unset=True)
    if "latitude" in data and "longitude" in data:
        validate_coordinates(data["latitude"], data["longitude"])
    elif "latitude" in data:
        validate_coordinates(data["latitude"], incident.longitude)
    elif "longitude" in data:
        validate_coordinates(incident.latitude, data["longitude"])

    raw_cat = data.pop("incident_type", None) or data.pop("category", None)
    if raw_cat:
        try:
            incident.category = normalize_category(raw_cat)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    if "severity" in data and data["severity"]:
        try:
            data["severity"] = normalize_severity(data["severity"])
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    for field, value in data.items():
        setattr(incident, field, value)

    db.commit()
    return (
        db.query(Incident)
        .options(joinedload(Incident.action_logs))
        .filter(Incident.id == incident_id)
        .first()
    )


@router.patch("/{incident_id}/status", response_model=IncidentOut)
def update_incident_status(
    incident_id: int,
    payload: IncidentStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "senior_ranger", "officer"])),
):
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    previous_status = incident.status
    now = datetime.now(timezone.utc)
    actor_label = f"{current_user.full_name} ({current_user.badge_id})"
    raw_note = (
        payload.remarks if payload.remarks is not None else payload.verification_notes
    ) or ""
    cleaned_note = raw_note.strip()
    meaningful_note = is_meaningful_note(cleaned_note)
    audit_remark = (
        cleaned_note
        if meaningful_note
        else (cleaned_note or f"Status updated from {previous_status} to {payload.status}.")
    )

    incident.status = payload.status
    if meaningful_note:
        incident.verification_notes = cleaned_note
    if payload.assigned_unit is not None:
        incident.assigned_unit = payload.assigned_unit

    if payload.status in ("verified", "responding", "resolved", "rejected"):
        incident.verified_by_id = current_user.id
        incident.verified_at = now

    # Keep any linked CameraTrapSubmission row consistent within the same DB transaction
    linked_submissions = (
        db.query(CameraTrapSubmission)
        .filter(CameraTrapSubmission.incident_id == incident.id)
        .all()
    )
    for sub in linked_submissions:
        sub.review_status = payload.status
        if meaningful_note:
            sub.review_notes = cleaned_note
        if payload.status in ("verified", "responding", "resolved", "rejected"):
            sub.reviewed_by_id = current_user.id
            sub.reviewed_by_name = actor_label
            sub.reviewed_at = now
        if sub.submission_kind == "injured_animal":
            if payload.status in ("verified", "responding"):
                sub.injury_status = "confirmed_injured_veterinary_alert"
            elif payload.status == "resolved":
                sub.injury_status = "resolved"
            elif payload.status == "rejected":
                sub.injury_status = "cleared_false_positive"
            elif payload.status == "pending":
                sub.injury_status = (
                    "reported_injured_pending_triage"
                    if sub.source_type == "manual_field_report"
                    else "pending_veterinary_review"
                )

    db.add(
        IncidentHistory(
            incident_id=incident.id,
            updated_by=current_user.id,
            actor_name=actor_label,
            previous_status=previous_status,
            new_status=payload.status,
            remarks=audit_remark,
        )
    )
    if (
        incident.category == "injured_animal"
        and payload.status in ("verified", "responding")
        and incident.severity in ("high", "critical")
    ):
        create_injured_animal_emergency_alert(db, incident, remarks=audit_remark)
    db.commit()

    return (
        db.query(Incident)
        .options(joinedload(Incident.action_logs))
        .filter(Incident.id == incident_id)
        .first()
    )


@router.delete("/{incident_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_incident(
    incident_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "senior_ranger"])),
):
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    db.delete(incident)
    db.commit()
    return None
