import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.entities import Alert, ForestSector, Incident, IncidentHistory, User
from app.schemas.schemas import AnalysisResponse, IncidentOut
from app.services.image_analysis import (
    analyze_deforestation_pair,
    analyze_fire_image,
    analyze_landslide_image,
    analyze_wildlife_image,
)

router = APIRouter(prefix="/api/analysis", tags=["AI & CV Image Analysis"])


def _maybe_create_incident(
    db: Session,
    current_user: User,
    result: dict,
    create_incident: bool,
    title: Optional[str],
    location_name: str,
    latitude: float,
    longitude: float,
    sector_id: Optional[int],
    notes: str,
    extra_metadata: Optional[dict] = None,
):
    if not create_incident:
        return None

    merged_meta = dict(result.get("metrics", {}))
    if extra_metadata:
        merged_meta.update(extra_metadata)

    code = f"INC-{datetime.now(timezone.utc).strftime('%y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    incident = Incident(
        incident_code=code,
        title=title or f"Uploaded Analysis: {result['suggested_category'].replace('_', ' ').title()}",
        category=result["suggested_category"],
        severity=result["suggested_severity"],
        status="pending",
        data_source="uploaded_analysis",
        analysis_method=result["analysis_mode"],
        is_demo=False,
        confidence=result["confidence"],
        latitude=latitude,
        longitude=longitude,
        location_name=location_name,
        sector_id=sector_id,
        image_url=result["original_image_url"],
        annotated_image_url=result["annotated_image_url"],
        secondary_image_url=result.get("secondary_image_url"),
        description=notes or result["model_notice"],
        ai_summary=result["summary"],
        metadata_json=json.dumps(merged_meta),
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
            remarks=f"Created from {result['analysis_mode']} upload for officer verification.",
        )
    )
    db.add(
        Alert(
            incident_id=incident.id,
            message=f"New CV analysis alert: {incident.title} ({incident.location_name})",
            priority=incident.severity.upper(),
            is_read=False,
        )
    )
    db.commit()
    db.refresh(incident)
    return IncidentOut.model_validate(incident)


@router.post("/fire", response_model=AnalysisResponse)
async def run_fire_analysis(
    file: UploadFile = File(...),
    create_incident: bool = Form(default=False),
    title: Optional[str] = Form(default=None),
    location_name: str = Form(default="Nilambur North Forest Beat"),
    latitude: float = Form(default=11.2756),
    longitude: float = Form(default=76.2244),
    sector_id: Optional[int] = Form(default=None),
    notes: str = Form(default=""),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    content = await file.read()
    try:
        result = analyze_fire_image(content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if sector_id is None:
        first_sector = db.query(ForestSector).first()
        sector_id = first_sector.id if first_sector else None

    inc = _maybe_create_incident(
        db, current_user, result, create_incident, title, location_name, latitude, longitude, sector_id, notes
    )
    result["incident"] = inc
    return result


@router.post("/deforestation", response_model=AnalysisResponse)
async def run_deforestation_analysis(
    before_file: UploadFile = File(...),
    after_file: UploadFile = File(...),
    create_incident: bool = Form(default=False),
    title: Optional[str] = Form(default=None),
    location_name: str = Form(default="Parambikulam East Corridor"),
    latitude: float = Form(default=10.3928),
    longitude: float = Form(default=76.7756),
    sector_id: Optional[int] = Form(default=None),
    notes: str = Form(default=""),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    before_bytes = await before_file.read()
    after_bytes = await after_file.read()
    try:
        result = analyze_deforestation_pair(before_bytes, after_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    inc = _maybe_create_incident(
        db, current_user, result, create_incident, title, location_name, latitude, longitude, sector_id, notes
    )
    result["incident"] = inc
    return result


@router.post("/landslide", response_model=AnalysisResponse)
async def run_landslide_analysis(
    file: UploadFile = File(...),
    create_incident: bool = Form(default=False),
    title: Optional[str] = Form(default=None),
    location_name: str = Form(default="Silent Valley Buffer Slope"),
    latitude: float = Form(default=11.1245),
    longitude: float = Form(default=76.4472),
    sector_id: Optional[int] = Form(default=None),
    notes: str = Form(default=""),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    content = await file.read()
    try:
        result = analyze_landslide_image(content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    inc = _maybe_create_incident(
        db, current_user, result, create_incident, title, location_name, latitude, longitude, sector_id, notes
    )
    result["incident"] = inc
    return result


@router.post("/wildlife", response_model=AnalysisResponse)
async def run_wildlife_analysis(
    file: UploadFile = File(...),
    focus: str = Form(default="wildlife_sighting"),
    species: str = Form(default=""),
    injury_notes: str = Form(default=""),
    station_code: str = Form(default="CT-WYD-04"),
    create_incident: bool = Form(default=False),
    title: Optional[str] = Form(default=None),
    location_name: str = Form(default="Wayanad Kurichiat Camera Trap"),
    latitude: float = Form(default=11.6921),
    longitude: float = Form(default=76.1408),
    sector_id: Optional[int] = Form(default=None),
    notes: str = Form(default=""),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if focus not in ("wildlife_sighting", "injured_animal", "poaching_alert"):
        raise HTTPException(status_code=400, detail="Invalid wildlife analysis focus")

    content = await file.read()
    try:
        result = analyze_wildlife_image(content, focus=focus)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    extra = {"station_code": station_code}
    if species:
        extra["observed_species"] = species
    if injury_notes:
        extra["injury_notes"] = injury_notes

    inc = _maybe_create_incident(
        db,
        current_user,
        result,
        create_incident,
        title,
        location_name,
        latitude,
        longitude,
        sector_id,
        notes or injury_notes,
        extra_metadata=extra,
    )
    result["incident"] = inc
    return result
