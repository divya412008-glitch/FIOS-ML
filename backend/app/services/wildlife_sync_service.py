import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

import cv2
from sqlalchemy.orm import Session

from app.core.config import CAMERA_TRAP_INBOX_DIR, PROTECTED_WILDLIFE_DIR
from app.ml.registry import MODEL_REGISTRY
from app.models.entities import (
    Alert,
    CameraTrapStation,
    CameraTrapSubmission,
    Incident,
    IncidentHistory,
    SyncLog,
)
from app.services.wildlife_service import run_yolo_if_configured

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def process_camera_trap_file(
    db: Session,
    file_path: Path,
    station_code: str = "CT-WYD-04",
    move_from_inbox: bool = True,
) -> CameraTrapSubmission:
    """
    Process a received camera-trap image:
    - Validates image readability via OpenCV
    - Checks whether trained YOLO wildlife weights are configured
    - Never fabricates species, injury, or hunting detections when weights are absent
    """
    existing = (
        db.query(CameraTrapSubmission)
        .filter(CameraTrapSubmission.filename == file_path.name)
        .first()
    )
    if existing:
        return existing

    img = cv2.imread(str(file_path))
    if img is None:
        raise ValueError(f"Unreadable image file: {file_path.name}")
    h, w = img.shape[:2]

    station = (
        db.query(CameraTrapStation)
        .filter(CameraTrapStation.station_code == station_code)
        .first()
    )
    if not station:
        station = db.query(CameraTrapStation).first()

    PROTECTED_WILDLIFE_DIR.mkdir(parents=True, exist_ok=True)
    dest_name = f"trap_{uuid.uuid4().hex[:8]}_{file_path.name}"
    dest_path = PROTECTED_WILDLIFE_DIR / dest_name
    if move_from_inbox:
        shutil.move(str(file_path), str(dest_path))
    else:
        shutil.copy2(str(file_path), str(dest_path))

    public_path = f"/api/wildlife/media/{dest_name}"
    yolo_out = run_yolo_if_configured(dest_path, dest_name)

    submission = CameraTrapSubmission(
        station_id=station.id if station else None,
        source_type="camera_trap_inbox" if move_from_inbox else "camera_trap_upload",
        submission_kind="wildlife_sighting",
        filename=file_path.name,
        file_path=public_path,
        annotated_file_path=yolo_out["annotated_file_path"],
        captured_at=datetime.now(timezone.utc),
        yolo_configured=yolo_out["yolo_configured"],
        model_status=yolo_out["model_status"],
        detected_species=yolo_out["detected_species"],
        species_category=yolo_out["species_category"],
        confidence=yolo_out["confidence"],
        detections_json=json.dumps(yolo_out["detections"]),
        injury_status="not_evaluated",
        hunting_flag=False,
        latitude=station.latitude if station else None,
        longitude=station.longitude if station else None,
        location_name=station.name if station else f"Station {station_code}",
        processing_status=yolo_out["processing_status"],
        review_status="pending",
        summary=(
            f"Ingested {w}x{h} camera-trap capture from {station.station_code if station else station_code}. "
            + yolo_out["message"]
        ),
    )
    db.add(submission)
    if station:
        station.last_trigger_at = datetime.now(timezone.utc)
        station.total_captures = (station.total_captures or 0) + 1
    db.commit()
    db.refresh(submission)
    return submission


def sync_camera_trap_inbox(db: Session) -> Dict[str, Any]:
    """Automatically scan backend/uploads/camera_trap_inbox/ for newly arrived camera-trap captures."""
    started_at = datetime.now(timezone.utc)
    CAMERA_TRAP_INBOX_DIR.mkdir(parents=True, exist_ok=True)
    files = [
        p
        for p in CAMERA_TRAP_INBOX_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    ]

    processed = 0
    errors = 0
    for fpath in files:
        try:
            process_camera_trap_file(db, fpath, move_from_inbox=True)
            processed += 1
        except Exception:
            errors += 1

    completed_at = datetime.now(timezone.utc)
    msg = (
        f"Scanned camera-trap inbox: {len(files)} file(s) found, {processed} processed, {errors} failed."
    )
    log = SyncLog(
        job_name="camera_trap_sync",
        status="failed" if errors and processed == 0 else "success",
        records_fetched=len(files),
        new_incidents_created=0,
        duplicates_skipped=0,
        message=msg,
        started_at=started_at,
        completed_at=completed_at,
    )
    db.add(log)
    db.commit()
    return {
        "status": log.status,
        "files_found": len(files),
        "processed": processed,
        "errors": errors,
        "message": msg,
        "completed_at": completed_at.isoformat(),
    }


def create_wildlife_field_report(
    db: Session,
    actor_id: int,
    actor_label: str,
    title: str,
    category: str,
    severity: str,
    latitude: float,
    longitude: float,
    location_name: str,
    species: str,
    evidence_notes: str,
    station_code: str = "",
) -> Incident:
    """Create a field staff report for hunting/injury/wildlife verification (evidence-backed)."""
    code = f"FLD-{datetime.now(timezone.utc).strftime('%y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    inc = Incident(
        incident_code=code,
        title=title,
        category=category,
        severity=severity,
        status="pending",
        data_source="field_report",
        analysis_method="ranger_field_evidence",
        is_demo=False,
        confidence=None,
        latitude=latitude,
        longitude=longitude,
        location_name=location_name,
        description=evidence_notes,
        ai_summary=f"Field staff evidence report ({species or 'wildlife observation'}): {evidence_notes}",
        metadata_json=json.dumps(
            {
                "species": species or "Unspecified",
                "station_code": station_code or "Field Patrol",
                "evidence_source": "Forest Staff Report",
            }
        ),
    )
    db.add(inc)
    db.commit()
    db.refresh(inc)

    db.add(
        IncidentHistory(
            incident_id=inc.id,
            updated_by=actor_id,
            actor_name=actor_label,
            previous_status=None,
            new_status="pending",
            remarks=f"Field staff report logged: {evidence_notes}",
        )
    )
    db.add(
        Alert(
            incident_id=inc.id,
            message=f"Field Report ({category.replace('_', ' ').title()}): {title} at {location_name}",
            priority=severity.upper(),
            is_read=False,
        )
    )
    db.commit()
    db.refresh(inc)
    return inc
