from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_roles
from app.database.session import get_db
from app.models.entities import CameraTrapSubmission, User
from app.schemas.schemas import (
    CameraTrapSubmissionOut,
    FieldReportCreate,
    IncidentOut,
    WildlifeReviewRequest,
    normalize_category,
    normalize_severity,
)
from app.services.wildlife_service import (
    create_manual_wildlife_report,
    get_wildlife_pipeline_status,
    resolve_protected_media_path,
    review_wildlife_submission,
    upload_camera_trap_observation,
)
from app.services.wildlife_sync_service import create_wildlife_field_report

router = APIRouter(prefix="/api/wildlife", tags=["Camera-Trap & Wildlife Pipeline"])


@router.get("/status")
def wildlife_pipeline_status(_: User = Depends(get_current_user)):
    return get_wildlife_pipeline_status()


@router.get("/media/{filename}")
def get_protected_wildlife_media(
    filename: str,
    _: User = Depends(get_current_user),
):
    """Serve uploaded wildlife evidence images ONLY to authenticated officers."""
    disk_path = resolve_protected_media_path(filename)
    return FileResponse(path=str(disk_path))


@router.get("/submissions", response_model=List[CameraTrapSubmissionOut])
def list_camera_trap_submissions(
    source_type: Optional[str] = Query(default=None),
    submission_kind: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(CameraTrapSubmission)
    if source_type and source_type != "all":
        q = q.filter(CameraTrapSubmission.source_type == source_type)
    if submission_kind and submission_kind != "all":
        q = q.filter(CameraTrapSubmission.submission_kind == submission_kind)
    if review_status and review_status != "all":
        q = q.filter(CameraTrapSubmission.review_status == review_status)
    return q.order_by(CameraTrapSubmission.captured_at.desc()).limit(100).all()


@router.post("/camera-trap/upload", response_model=CameraTrapSubmissionOut, status_code=status.HTTP_201_CREATED)
async def upload_camera_trap_image(
    file: UploadFile = File(...),
    station_code: str = Form(default="CT-WYD-04"),
    submission_kind: str = Form(default="wildlife_sighting"),
    officer_notes: str = Form(default=""),
    species_hint: Optional[str] = Form(default=None),
    latitude: Optional[float] = Form(default=None),
    longitude: Optional[float] = Form(default=None),
    location_name: Optional[str] = Form(default=None),
    captured_at: Optional[datetime] = Form(default=None),
    create_incident: bool = Form(default=True),
    confidence_threshold: Optional[float] = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await upload_camera_trap_observation(
        db=db,
        current_user=current_user,
        file=file,
        station_code=station_code,
        submission_kind=submission_kind,
        officer_notes=officer_notes,
        species_hint=species_hint,
        latitude=latitude,
        longitude=longitude,
        location_name=location_name,
        captured_at=captured_at,
        create_incident=create_incident,
        confidence_threshold=confidence_threshold,
    )


@router.post("/detect", response_model=CameraTrapSubmissionOut, status_code=status.HTTP_201_CREATED)
async def detect_camera_trap_wildlife(
    file: UploadFile = File(...),
    station_code: str = Form(default="CT-WYD-04"),
    officer_notes: str = Form(default=""),
    confidence_threshold: Optional[float] = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run wildlife prototype detection without automatically creating an incident."""
    return await upload_camera_trap_observation(
        db=db,
        current_user=current_user,
        file=file,
        station_code=station_code,
        submission_kind="wildlife_sighting",
        officer_notes=officer_notes,
        create_incident=False,
        confidence_threshold=confidence_threshold,
    )


@router.post("/ingest", response_model=CameraTrapSubmissionOut, status_code=status.HTTP_201_CREATED)
async def ingest_camera_trap_image(
    file: UploadFile = File(...),
    station_code: str = Form(default="CT-WYD-04"),
    confidence_threshold: Optional[float] = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await upload_camera_trap_observation(
        db=db,
        current_user=current_user,
        file=file,
        station_code=station_code,
        submission_kind="wildlife_sighting",
        create_incident=False,
        confidence_threshold=confidence_threshold,
    )


@router.post("/reports/manual", response_model=CameraTrapSubmissionOut, status_code=status.HTTP_201_CREATED)
async def submit_manual_wildlife_report(
    report_type: str = Form(default="injured_animal"),
    title: str = Form(...),
    species_category: Optional[str] = Form(default=None),
    species_detail: str = Form(default=""),
    severity: str = Form(default="high"),
    latitude: float = Form(default=11.6921),
    longitude: float = Form(default=76.1408),
    location_name: str = Form(default="Wayanad Kurichiat Beat"),
    evidence_notes: str = Form(...),
    station_code: str = Form(default=""),
    requires_immediate_attention: bool = Form(default=False),
    file: Optional[UploadFile] = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        sev = normalize_severity(severity)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return await create_manual_wildlife_report(
        db=db,
        current_user=current_user,
        report_type=report_type,
        title=title.strip(),
        species_category=species_category,
        species_detail=species_detail.strip(),
        severity=sev,
        latitude=latitude,
        longitude=longitude,
        location_name=location_name.strip(),
        evidence_notes=evidence_notes.strip(),
        station_code=station_code.strip(),
        requires_immediate_attention=requires_immediate_attention,
        file=file,
    )


@router.patch("/submissions/{submission_id}/review", response_model=CameraTrapSubmissionOut)
def review_wildlife_observation(
    submission_id: int,
    payload: WildlifeReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "senior_ranger", "officer"])),
):
    return review_wildlife_submission(
        db=db,
        current_user=current_user,
        submission_id=submission_id,
        review_status=payload.review_status,
        review_notes=payload.review_notes,
        assigned_unit=payload.assigned_unit,
        species_category=payload.species_category,
        species_label=payload.species_label,
        requires_immediate_attention=payload.requires_immediate_attention,
    )


@router.post("/field-report", response_model=IncidentOut, status_code=status.HTTP_201_CREATED)
def submit_wildlife_field_report(
    payload: FieldReportCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        cat = normalize_category(payload.category)
        sev = normalize_severity(payload.severity)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return create_wildlife_field_report(
        db=db,
        actor_id=current_user.id,
        actor_label=f"{current_user.full_name} ({current_user.badge_id})",
        title=payload.title,
        category=cat,
        severity=sev,
        latitude=payload.latitude,
        longitude=payload.longitude,
        location_name=payload.location_name,
        species=payload.species or "",
        evidence_notes=payload.evidence_notes,
        station_code=payload.station_code or "",
    )
