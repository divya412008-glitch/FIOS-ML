import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import PROTECTED_WILDLIFE_DIR, settings
from app.ml.registry import MODEL_REGISTRY
from app.ml.wildlife.detector import (
    POTENTIAL_DETECTION_STATUS,
    PROTOTYPE_LIMITATIONS,
    PROTOTYPE_MODEL_CLASSES,
    SUPPORTED_WILDLIFE_CATEGORIES,
)
from app.models.entities import (
    Alert,
    CameraTrapStation,
    CameraTrapSubmission,
    Incident,
    IncidentHistory,
    User,
)
from app.utils.file_utils import ALLOWED_EXTENSIONS, ALLOWED_MIME_TYPES, MAX_IMAGE_SIZE_BYTES

WILDLIFE_INCIDENT_CATEGORIES = {
    "wildlife_sighting": "wildlife_sighting",
    "injured_animal": "injured_animal",
    "suspicious_hunting": "poaching_alert",
    "poaching_alert": "poaching_alert",
}


def resolve_protected_media_path(filename: str) -> Path:
    """Resolve a protected wildlife image safely inside PROTECTED_WILDLIFE_DIR."""
    if not filename or Path(filename).name != filename:
        raise HTTPException(status_code=400, detail="Invalid media filename")
    root = PROTECTED_WILDLIFE_DIR.resolve()
    target = (root / filename).resolve()
    try:
        if not target.is_relative_to(root):
            raise HTTPException(status_code=400, detail="Invalid media path")
    except AttributeError:
        if not str(target).startswith(str(root)):
            raise HTTPException(status_code=400, detail="Invalid media path")
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Protected wildlife media not found")
    return target


async def save_protected_wildlife_upload(
    file: UploadFile,
    prefix: str = "trap",
) -> Tuple[str, str, Path, int, int]:
    """Validate and save an uploaded wildlife image outside public static mounts."""
    orig_name = file.filename or "capture.jpg"
    ext = Path(orig_name).suffix.lower() or ".jpg"
    if ext not in ALLOWED_EXTENSIONS or ext in {".tif", ".tiff"}:
        raise HTTPException(
            status_code=400,
            detail="Unsupported wildlife image extension. Allowed: .jpg, .jpeg, .png, .webp",
        )
    if file.content_type and file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(status_code=400, detail=f"Unsupported MIME type '{file.content_type}'.")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > MAX_IMAGE_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds maximum allowed size of 15 MB.")

    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    decoded = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if decoded is None:
        raise HTTPException(status_code=400, detail="File could not be decoded as a valid image.")

    height, width = decoded.shape[:2]
    PROTECTED_WILDLIFE_DIR.mkdir(parents=True, exist_ok=True)
    safe_filename = f"{prefix}_{uuid.uuid4().hex[:12]}{ext}"
    disk_path = PROTECTED_WILDLIFE_DIR / safe_filename
    disk_path.write_bytes(raw_bytes)
    protected_url = f"/api/wildlife/media/{safe_filename}"
    return safe_filename, protected_url, disk_path, width, height


def get_wildlife_pipeline_status() -> Dict[str, Any]:
    wildlife_model = MODEL_REGISTRY["WILDLIFE_SIGHTING"]
    injury_model = MODEL_REGISTRY["INJURED_ANIMAL"]
    hunting_model = MODEL_REGISTRY["ANIMAL_HUNTING"]
    configured = wildlife_model.is_configured()
    runtime_mode = wildlife_model.runtime_mode() if hasattr(wildlife_model, "runtime_mode") else "unavailable"
    return {
        "model_status": "TRAINED_MODEL_READY" if configured else "MODEL_NOT_CONFIGURED",
        "yolo_configured": configured,
        "runtime_mode": runtime_mode,
        "weights_file": wildlife_model.weights_path.name if configured else wildlife_model.weights_filename,
        "confidence_threshold": float(settings.WILDLIFE_CONFIDENCE_THRESHOLD),
        "verification_status": POTENTIAL_DETECTION_STATUS,
        "supported_categories": SUPPORTED_WILDLIFE_CATEGORIES,
        "supported_prototype_classes": PROTOTYPE_MODEL_CLASSES,
        "prototype_limitations": PROTOTYPE_LIMITATIONS,
        "models": {
            "WILDLIFE_SIGHTING": {
                "model_name": wildlife_model.model_name,
                "expected_weights": wildlife_model.weights_path.name if configured else wildlife_model.weights_filename,
                "configured": configured,
                "runtime_mode": runtime_mode,
                "status": "TRAINED_MODEL_READY" if configured else "MODEL_NOT_CONFIGURED",
            },
            "INJURED_ANIMAL": {
                "model_name": injury_model.model_name,
                "expected_weights": injury_model.weights_filename,
                "configured": injury_model.is_configured(),
                "status": "TRAINED_MODEL_READY" if injury_model.is_configured() else "MODEL_NOT_CONFIGURED",
            },
            "ANIMAL_HUNTING": {
                "model_name": hunting_model.model_name,
                "expected_weights": hunting_model.weights_filename,
                "configured": hunting_model.is_configured(),
                "status": "TRAINED_MODEL_READY" if hunting_model.is_configured() else "MODEL_NOT_CONFIGURED",
            },
        },
        "safeguards": [
            POTENTIAL_DETECTION_STATUS,
            "Animal species classification and confidence scores are returned ONLY when trained YOLO weights and runtime exist.",
            "Configured confidence threshold (starting at 0.40) is not claimed to be statistically calibrated.",
            "Object detection alone never claims an animal is injured.",
            "Human detections or wildlife sightings never automatically label poaching or hunting.",
            "AI predictions never automatically create high-severity or verified incidents.",
            "Camera-trap uploads and manual field reports are stored with distinct data sources.",
        ],
    }


def _normalize_species_category(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    cleaned = raw.strip().lower().replace(" ", "_")
    aliases = {
        "elephants": "elephant",
        "tigers": "tiger",
        "leopards": "leopard",
        "sambar": "deer",
        "sambar_deer": "deer",
        "spotted_deer": "deer",
        "other": "other_animal",
    }
    cleaned = aliases.get(cleaned, cleaned)
    if cleaned in SUPPORTED_WILDLIFE_CATEGORIES:
        return cleaned
    return "other_animal"


def run_yolo_if_configured(
    disk_path: Path,
    safe_filename: str,
    conf_threshold: Optional[float] = None,
) -> Dict[str, Any]:
    """Run extensible YOLO inference ONLY when configured; never fabricate predictions."""
    detector = MODEL_REGISTRY["WILDLIFE_SIGHTING"]
    eff_conf = float(conf_threshold) if conf_threshold is not None else float(settings.WILDLIFE_CONFIDENCE_THRESHOLD)
    if eff_conf <= 0.0 or eff_conf >= 1.0:
        raise HTTPException(status_code=422, detail="confidence_threshold must be between 0 and 1 (exclusive).")

    ann_filename = f"ann_{Path(safe_filename).stem}.jpg"
    ann_disk_path = PROTECTED_WILDLIFE_DIR / ann_filename

    pred = detector.predict(
        disk_path,
        extra={"annotated_output_path": str(ann_disk_path), "conf_threshold": eff_conf},
    )
    proc = pred.processing_info or {}

    if not pred.model_configured:
        return {
            "yolo_configured": False,
            "model_status": "MODEL_NOT_CONFIGURED",
            "verification_status": POTENTIAL_DETECTION_STATUS,
            "confidence_threshold": eff_conf,
            "detected_species": None,
            "species_category": None,
            "confidence": None,
            "detections": [],
            "annotated_file_path": None,
            "human_presence_detected": False,
            "processing_status": "model_not_configured_manual_review",
            "message": pred.message,
            "quality": proc,
        }

    annotated_saved = bool(proc.get("annotated_saved")) and ann_disk_path.exists()
    detections = proc.get("detections", [])
    return {
        "yolo_configured": True,
        "model_status": proc.get("model_status", pred.status),
        "verification_status": proc.get("verification_status", POTENTIAL_DETECTION_STATUS),
        "confidence_threshold": proc.get("confidence_threshold", eff_conf),
        "detected_species": pred.prediction,
        "species_category": pred.prediction,
        "confidence": pred.confidence_score,
        "detections": detections,
        "annotated_file_path": f"/api/wildlife/media/{ann_filename}" if annotated_saved else None,
        "human_presence_detected": bool(proc.get("human_presence_detected")),
        "processing_status": (
            "yolo_analyzed_pending_review"
            if pred.status == "INFERENCE_COMPLETED"
            else "model_not_configured_manual_review"
        ),
        "message": pred.message,
        "quality": proc,
    }


def _create_linked_incident(
    db: Session,
    current_user: User,
    *,
    category: str,
    severity: str,
    title: str,
    data_source: str,
    analysis_method: str,
    confidence: Optional[float],
    latitude: float,
    longitude: float,
    location_name: str,
    sector_id: Optional[int],
    image_url: Optional[str],
    annotated_image_url: Optional[str],
    description: str,
    ai_summary: str,
    metadata: Dict[str, Any],
    alert_message: Optional[str] = None,
    alert_priority: Optional[str] = None,
) -> Incident:
    prefix = "WLD" if data_source.startswith("camera_trap") else "FLD"
    code = f"{prefix}-{datetime.now(timezone.utc).strftime('%y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    inc = Incident(
        incident_code=code,
        title=title,
        category=category,
        severity=severity,
        status="pending",
        data_source=data_source,
        analysis_method=analysis_method,
        is_demo=False,
        confidence=confidence,
        latitude=latitude,
        longitude=longitude,
        location_name=location_name,
        sector_id=sector_id,
        detected_at=datetime.now(timezone.utc),
        image_url=image_url,
        annotated_image_url=annotated_image_url,
        description=description,
        ai_summary=ai_summary,
        metadata_json=json.dumps(metadata),
    )
    db.add(inc)
    db.commit()
    db.refresh(inc)

    db.add(
        IncidentHistory(
            incident_id=inc.id,
            updated_by=current_user.id,
            actor_name=f"{current_user.full_name} ({current_user.badge_id})",
            previous_status=None,
            new_status="pending",
            remarks=f"Logged from {data_source.replace('_', ' ')} workflow.",
        )
    )
    if alert_message:
        db.add(
            Alert(
                incident_id=inc.id,
                message=alert_message,
                priority=(alert_priority or severity).upper(),
                is_read=False,
            )
        )
    db.commit()
    db.refresh(inc)
    return inc


async def upload_camera_trap_observation(
    db: Session,
    current_user: User,
    file: UploadFile,
    station_code: str = "CT-WYD-04",
    submission_kind: str = "wildlife_sighting",
    officer_notes: str = "",
    species_hint: Optional[str] = None,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    location_name: Optional[str] = None,
    captured_at: Optional[datetime] = None,
    create_incident: bool = True,
    confidence_threshold: Optional[float] = None,
) -> CameraTrapSubmission:
    if submission_kind not in ("wildlife_sighting", "injured_animal", "suspicious_hunting"):
        raise HTTPException(status_code=422, detail="Invalid submission_kind")

    safe_name, protected_url, disk_path, w, h = await save_protected_wildlife_upload(file, prefix="trap")

    station = (
        db.query(CameraTrapStation)
        .filter(CameraTrapStation.station_code == station_code)
        .first()
    )
    if not station:
        station = db.query(CameraTrapStation).first()

    lat = latitude if latitude is not None else (station.latitude if station else 11.6921)
    lng = longitude if longitude is not None else (station.longitude if station else 76.1408)
    loc = (location_name or "").strip() or (station.name if station else f"Station {station_code}")

    yolo_out = run_yolo_if_configured(disk_path, safe_name, conf_threshold=confidence_threshold)

    # AI NEVER claims injury from object detection alone; injury status only reflects explicit officer triage context
    if submission_kind == "injured_animal":
        injury_status = "pending_veterinary_review"
    else:
        injury_status = "not_evaluated"

    # Human presence detected by YOLO is flagged neutrally in summary/detections; never auto-labeled "poacher"
    hunting_flag = submission_kind == "suspicious_hunting"
    norm_hint = _normalize_species_category(species_hint)

    summary_text = (
        f"Camera-trap image ({w}x{h}) stored securely at {loc}. "
        f"[{yolo_out['verification_status']}] "
        + yolo_out["message"]
    )

    incident_id: Optional[int] = None
    if create_incident:
        inc_cat = WILDLIFE_INCIDENT_CATEGORIES[submission_kind]
        # AI model detections NEVER escalate incident severity to high/critical or verify incidents automatically
        sev = (
            "high"
            if submission_kind in ("injured_animal", "suspicious_hunting")
            else "medium"
        )
        species_disp = yolo_out["detected_species"] or norm_hint or "Unclassified Subject"
        inc_title = (
            f"Potential AI Detection ({species_disp}) — {station.station_code if station else station_code} (Pending Verification)"
            if submission_kind == "wildlife_sighting"
            else f"Camera-Trap Possible Injured Wildlife ({species_disp}) — Officer Review Required"
            if submission_kind == "injured_animal"
            else "Camera-Trap Suspicious Activity Capture — Officer Review Required"
        )
        inc = _create_linked_incident(
            db,
            current_user,
            category=inc_cat,
            severity=sev,
            title=inc_title,
            data_source="camera_trap_upload",
            analysis_method="yolov8_camera_trap" if yolo_out["yolo_configured"] else "camera_trap_manual_review",
            confidence=yolo_out["confidence"],
            latitude=lat,
            longitude=lng,
            location_name=loc,
            sector_id=station.sector_id if station else None,
            image_url=protected_url,
            annotated_image_url=yolo_out["annotated_file_path"],
            description=officer_notes or summary_text,
            ai_summary=summary_text,
            metadata={
                "source_type": "camera_trap_upload",
                "station_code": station.station_code if station else station_code,
                "model_status": yolo_out["model_status"],
                "verification_status": yolo_out["verification_status"],
                "confidence_threshold": yolo_out["confidence_threshold"],
                "detected_species_ai": yolo_out["detected_species"],
                "officer_observed_category": norm_hint,
                "human_presence_detected": yolo_out["human_presence_detected"],
                "detections": yolo_out["detections"],
            },
            alert_message=(
                f"Camera-Trap Alert ({submission_kind.replace('_', ' ').title()}): {loc}"
                if submission_kind in ("injured_animal", "suspicious_hunting")
                else None
            ),
            alert_priority=sev.upper(),
        )
        incident_id = inc.id

    sub = CameraTrapSubmission(
        station_id=station.id if station else None,
        source_type="camera_trap_upload",
        submission_kind=submission_kind,
        filename=safe_name,
        file_path=protected_url,
        annotated_file_path=yolo_out["annotated_file_path"],
        captured_at=captured_at or datetime.now(timezone.utc),
        yolo_configured=yolo_out["yolo_configured"],
        model_status=yolo_out["model_status"],
        detected_species=yolo_out["detected_species"],
        species_category=yolo_out["species_category"] or norm_hint,
        confidence=yolo_out["confidence"],
        detections_json=json.dumps(yolo_out["detections"]),
        injury_status=injury_status,
        hunting_flag=hunting_flag,
        officer_notes=officer_notes,
        latitude=lat,
        longitude=lng,
        location_name=loc,
        processing_status=yolo_out["processing_status"],
        review_status="pending",
        uploaded_by_id=current_user.id,
        summary=summary_text,
        incident_id=incident_id,
    )
    db.add(sub)
    if station:
        station.last_trigger_at = datetime.now(timezone.utc)
        station.total_captures = (station.total_captures or 0) + 1
    db.commit()
    db.refresh(sub)
    return sub


async def create_manual_wildlife_report(
    db: Session,
    current_user: User,
    *,
    report_type: str,
    title: str,
    species_category: Optional[str],
    species_detail: str,
    severity: str,
    latitude: float,
    longitude: float,
    location_name: str,
    evidence_notes: str,
    station_code: str = "",
    requires_immediate_attention: bool = False,
    file: Optional[UploadFile] = None,
) -> CameraTrapSubmission:
    if report_type not in ("wildlife_sighting", "injured_animal", "suspicious_hunting"):
        raise HTTPException(status_code=422, detail="Invalid manual report_type")

    station = (
        db.query(CameraTrapStation)
        .filter(CameraTrapStation.station_code == station_code)
        .first()
        if station_code
        else None
    )

    protected_url: Optional[str] = None
    safe_name = f"manual_{uuid.uuid4().hex[:12]}.record"
    yolo_out: Dict[str, Any] = {
        "yolo_configured": MODEL_REGISTRY["WILDLIFE_SIGHTING"].is_configured(),
        "model_status": "TRAINED_MODEL_READY" if MODEL_REGISTRY["WILDLIFE_SIGHTING"].is_configured() else "MODEL_NOT_CONFIGURED",
        "detected_species": None,
        "confidence": None,
        "detections": [],
        "annotated_file_path": None,
        "human_presence_detected": False,
    }

    if file is not None and file.filename:
        safe_name, protected_url, disk_path, _, _ = await save_protected_wildlife_upload(file, prefix="manual")
        yolo_out = run_yolo_if_configured(disk_path, safe_name)

    norm_cat = _normalize_species_category(species_category)
    inc_cat = WILDLIFE_INCIDENT_CATEGORIES[report_type]
    eff_severity = "critical" if (report_type == "injured_animal" and requires_immediate_attention) else severity

    summary_text = (
        f"Manual officer field report ({report_type.replace('_', ' ')}; species category: "
        f"{norm_cat or 'unspecified'}{f' - {species_detail}' if species_detail else ''}). "
        f"{evidence_notes}"
    )

    alert_msg = None
    if report_type == "injured_animal":
        alert_msg = (
            f"URGENT INJURED WILDLIFE REPORT: {title} at {location_name} — Verification & Veterinary Triage Needed"
            if requires_immediate_attention or eff_severity in ("high", "critical")
            else f"Injured Wildlife Report: {title} at {location_name}"
        )
    elif report_type == "suspicious_hunting":
        alert_msg = f"Suspicious Hunting Activity Report (Unverified): {title} at {location_name}"

    inc = _create_linked_incident(
        db,
        current_user,
        category=inc_cat,
        severity=eff_severity,
        title=title,
        data_source="manual_field_report",
        analysis_method="officer_field_report",
        confidence=yolo_out["confidence"],
        latitude=latitude,
        longitude=longitude,
        location_name=location_name,
        sector_id=station.sector_id if station else None,
        image_url=protected_url,
        annotated_image_url=yolo_out["annotated_file_path"],
        description=evidence_notes,
        ai_summary=summary_text,
        metadata={
            "source_type": "manual_field_report",
            "report_type": report_type,
            "species_category": norm_cat,
            "species_detail": species_detail,
            "station_code": station_code or "Field Patrol",
            "requires_immediate_attention": requires_immediate_attention,
            "model_status": yolo_out["model_status"],
            "detected_species_ai": yolo_out["detected_species"],
        },
        alert_message=alert_msg,
        alert_priority="CRITICAL" if requires_immediate_attention else eff_severity.upper(),
    )

    sub = CameraTrapSubmission(
        station_id=station.id if station else None,
        source_type="manual_field_report",
        submission_kind=report_type,
        filename=safe_name,
        file_path=protected_url or "",
        annotated_file_path=yolo_out["annotated_file_path"],
        captured_at=datetime.now(timezone.utc),
        yolo_configured=yolo_out["yolo_configured"],
        model_status=yolo_out["model_status"],
        detected_species=yolo_out["detected_species"],
        species_category=norm_cat,
        confidence=yolo_out["confidence"],
        detections_json=json.dumps(yolo_out["detections"]),
        injury_status="reported_injured_pending_triage" if report_type == "injured_animal" else "not_evaluated",
        hunting_flag=report_type == "suspicious_hunting",
        officer_notes=evidence_notes,
        latitude=latitude,
        longitude=longitude,
        location_name=location_name,
        processing_status="manual_report_logged",
        review_status="pending",
        uploaded_by_id=current_user.id,
        summary=summary_text,
        incident_id=inc.id,
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return sub


_GENERIC_AUDIT_NOTE_RE = re.compile(
    r"^(?:officer\s+(?:set|updated\s+review)\s+status\s+to\s+.+|status\s+updated\s+from\s+.+\s+to\s+.+)\.?$",
    re.IGNORECASE,
)


def is_meaningful_note(note: Optional[str]) -> bool:
    """Return True when the officer supplied non-empty text that isn't a generic status placeholder."""
    text = (note or "").strip()
    if not text:
        return False
    return not bool(_GENERIC_AUDIT_NOTE_RE.match(text))


def create_injured_animal_emergency_alert(
    db: Session,
    incident: Incident,
    remarks: str = "",
) -> Alert:
    existing = (
        db.query(Alert)
        .filter(
            Alert.incident_id == incident.id,
            Alert.priority == "CRITICAL",
            Alert.message.like("EMERGENCY VETERINARY ALERT:%"),
        )
        .first()
    )
    if existing:
        return existing
    msg = (
        f"EMERGENCY VETERINARY ALERT: Verified injured wildlife ({incident.title}) at "
        f"{incident.location_name}. Immediate veterinary response required."
    )
    if remarks:
        msg = f"{msg} Notes: {remarks}"
    alert = Alert(
        incident_id=incident.id,
        message=msg,
        priority="CRITICAL",
        is_read=False,
    )
    db.add(alert)
    return alert


def review_wildlife_submission(
    db: Session,
    current_user: User,
    submission_id: int,
    *,
    review_status: str,
    review_notes: str = "",
    assigned_unit: str = "",
    species_category: Optional[str] = None,
    species_label: Optional[str] = None,
    requires_immediate_attention: bool = False,
) -> CameraTrapSubmission:
    sub = db.query(CameraTrapSubmission).filter(CameraTrapSubmission.id == submission_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Wildlife submission not found")

    now = datetime.now(timezone.utc)
    actor_label = f"{current_user.full_name} ({current_user.badge_id})"

    if species_category:
        sub.species_category = _normalize_species_category(species_category)

    cleaned_note = (review_notes or "").strip()
    meaningful_note = is_meaningful_note(cleaned_note)
    audit_remark = (
        cleaned_note
        if meaningful_note
        else (cleaned_note or f"Officer updated review status to {review_status}.")
    )

    sub.review_status = review_status
    sub.reviewed_by_id = current_user.id
    sub.reviewed_by_name = actor_label
    if meaningful_note:
        sub.review_notes = cleaned_note
    sub.reviewed_at = now

    if sub.submission_kind == "injured_animal":
        if review_status in ("verified", "responding"):
            sub.injury_status = "confirmed_injured_veterinary_alert"
        elif review_status == "resolved":
            sub.injury_status = "resolved"
        elif review_status == "rejected":
            sub.injury_status = "cleared_false_positive"

    inc: Optional[Incident] = None
    if sub.incident_id:
        inc = db.query(Incident).filter(Incident.id == sub.incident_id).first()

    if inc is None:
        inc_cat = WILDLIFE_INCIDENT_CATEGORIES.get(sub.submission_kind, "wildlife_sighting")
        species_disp = sub.detected_species or species_label or sub.species_category or "Wildlife Subject"
        inc = Incident(
            incident_code=f"WLD-{now.strftime('%y%m%d')}-{uuid.uuid4().hex[:4].upper()}",
            title=f"Officer Reviewed Wildlife ({species_disp}) at {sub.location_name or 'Camera Trap'}",
            category=inc_cat,
            severity="critical" if (sub.submission_kind == "injured_animal" and requires_immediate_attention) else "high" if sub.submission_kind != "wildlife_sighting" else "medium",
            status=review_status,
            data_source=sub.source_type,
            analysis_method="yolov8_camera_trap" if sub.yolo_configured else "officer_review",
            is_demo=False,
            confidence=sub.confidence,
            latitude=sub.latitude or 11.6921,
            longitude=sub.longitude or 76.1408,
            location_name=sub.location_name or "Wayanad Wildlife Sector",
            image_url=sub.file_path or None,
            annotated_image_url=sub.annotated_file_path,
            description=sub.officer_notes or sub.summary,
            ai_summary=sub.summary,
            assigned_unit=assigned_unit,
            verified_by_id=current_user.id,
            verified_at=now,
            verification_notes=sub.review_notes,
            metadata_json=json.dumps({
                "source_type": sub.source_type,
                "species_category": sub.species_category,
                "species_label": species_label,
                "submission_id": sub.id,
            }),
        )
        db.add(inc)
        db.commit()
        db.refresh(inc)
        sub.incident_id = inc.id
        prev_status = None
    else:
        prev_status = inc.status
        inc.status = review_status
        if meaningful_note:
            inc.verification_notes = cleaned_note
        if assigned_unit:
            inc.assigned_unit = assigned_unit
        if requires_immediate_attention and sub.submission_kind == "injured_animal":
            inc.severity = "critical"
        if review_status in ("verified", "responding", "resolved", "rejected"):
            inc.verified_by_id = current_user.id
            inc.verified_at = now

    db.add(
        IncidentHistory(
            incident_id=inc.id,
            updated_by=current_user.id,
            actor_name=actor_label,
            previous_status=prev_status,
            new_status=review_status,
            remarks=audit_remark,
        )
    )

    if sub.submission_kind == "injured_animal" and review_status in ("verified", "responding"):
        if requires_immediate_attention or inc.severity in ("high", "critical"):
            create_injured_animal_emergency_alert(db, inc, remarks=audit_remark)

    db.commit()
    db.refresh(sub)
    return sub
