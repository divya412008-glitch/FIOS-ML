import csv
import io
from collections import Counter, defaultdict

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database.session import ACTIVE_DB_BACKEND, get_db
from app.models.entities import CameraTrapStation, ForestSector, Incident, User
from app.services.image_analysis import get_model_registry_status

router = APIRouter(prefix="/api/reports", tags=["Reports & Analytics"])


@router.get("/summary")
def get_dashboard_summary(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    incidents = db.query(Incident).order_by(Incident.detected_at.desc()).all()
    sectors = db.query(ForestSector).all()
    traps = db.query(CameraTrapStation).all()

    by_category = Counter(i.category for i in incidents)
    by_status = Counter(i.status for i in incidents)
    by_severity = Counter(i.severity for i in incidents)
    demo_count = sum(1 for i in incidents if i.is_demo)
    live_count = len(incidents) - demo_count

    daily_map = defaultdict(lambda: {"date": "", "total": 0, "fire": 0, "deforestation": 0, "landslide": 0, "wildlife": 0})
    for inc in incidents:
        day = inc.detected_at.strftime("%b %d") if inc.detected_at else "N/A"
        entry = daily_map[day]
        entry["date"] = day
        entry["total"] += 1
        if inc.category == "forest_fire":
            entry["fire"] += 1
        elif inc.category == "deforestation":
            entry["deforestation"] += 1
        elif inc.category == "landslide":
            entry["landslide"] += 1
        else:
            entry["wildlife"] += 1

    sector_stats = []
    for s in sectors:
        count = sum(1 for i in incidents if i.sector_id == s.id)
        pending = sum(1 for i in incidents if i.sector_id == s.id and i.status == "pending")
        sector_stats.append(
            {
                "id": s.id,
                "code": s.code,
                "name": s.name,
                "canopy_cover_pct": s.canopy_cover_pct,
                "ndvi_mean": s.ndvi_mean,
                "risk_level": s.risk_level,
                "imagery_status": s.imagery_status,
                "cloud_cover_pct": s.cloud_cover_pct,
                "incident_count": count,
                "pending_count": pending,
            }
        )

    verified_or_resolved = sum(1 for i in incidents if i.status in ("verified", "responding", "resolved"))
    rejected = sum(1 for i in incidents if i.status == "rejected")
    reviewed = verified_or_resolved + rejected
    verification_rate = round((verified_or_resolved / reviewed) * 100, 1) if reviewed else 0.0

    return {
        "totals": {
            "all_incidents": len(incidents),
            "pending_alerts": by_status.get("pending", 0),
            "verified_or_responding": by_status.get("verified", 0) + by_status.get("responding", 0),
            "resolved": by_status.get("resolved", 0),
            "forest_fire": by_category.get("forest_fire", 0),
            "deforestation": by_category.get("deforestation", 0),
            "landslide": by_category.get("landslide", 0),
            "wildlife_total": (
                by_category.get("wildlife_sighting", 0)
                + by_category.get("injured_animal", 0)
                + by_category.get("poaching_alert", 0)
            ),
            "wildlife_sighting": by_category.get("wildlife_sighting", 0),
            "injured_animal": by_category.get("injured_animal", 0),
            "poaching_alert": by_category.get("poaching_alert", 0),
            "demo_records": demo_count,
            "user_or_live_records": live_count,
            "active_sectors": len(sectors),
            "camera_traps_online": sum(1 for t in traps if t.status == "online"),
            "camera_traps_total": len(traps),
            "verification_rate_pct": verification_rate,
        },
        "by_category": dict(by_category),
        "by_status": dict(by_status),
        "by_severity": dict(by_severity),
        "trend": list(reversed(list(daily_map.values()))),
        "sector_stats": sector_stats,
        "system": {
            "database_backend": ACTIVE_DB_BACKEND,
            "models": get_model_registry_status(),
        },
        "evaluation_roadmap": [
            {"task": "Forest Fire Detection", "planned_model": "CNN / YOLOv8 + NASA FIRMS", "current_engine": "OpenCV HSV Spectral Pre-Screen", "target_metrics": "Precision, Recall, F1, Inference ms"},
            {"task": "Deforestation Detection", "planned_model": "U-Net & Siamese CNN", "current_engine": "OpenCV Bi-Temporal ExG Diff", "target_metrics": "IoU, F1-score, Canopy Loss %"},
            {"task": "Landslide Detection", "planned_model": "U-Net / Random Forest", "current_engine": "OpenCV Soil + Edge Scar Detector", "target_metrics": "IoU, Precision, Recall"},
            {"task": "Wildlife Detection", "planned_model": "YOLOv8 Camera-Trap", "current_engine": "OpenCV Subject ROI + Sharpness", "target_metrics": "mAP@50, Precision, Recall"},
            {"task": "Injured Animal Triage", "planned_model": "YOLOv8 + MobileNetV3", "current_engine": "Officer + Vet Triage Workflow", "target_metrics": "Classification Accuracy, F1"},
        ],
    }


@router.get("/analytics")
def get_detailed_analytics(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    incidents = db.query(Incident).order_by(Incident.detected_at.asc()).all()
    daily = Counter(i.detected_at.strftime("%Y-%m-%d") for i in incidents if i.detected_at)
    monthly = Counter(i.detected_at.strftime("%Y-%m") for i in incidents if i.detected_at)
    by_category = Counter(i.incident_type for i in incidents)
    by_severity = Counter(i.severity.upper() for i in incidents)
    by_status = Counter(i.status.upper() for i in incidents)

    total = len(incidents)
    resolved = by_status.get("RESOLVED", 0)
    resolution_rate = round((resolved / total) * 100, 1) if total else 0.0

    return {
        "daily_statistics": [{"date": k, "count": v} for k, v in sorted(daily.items())],
        "monthly_statistics": [{"month": k, "count": v} for k, v in sorted(monthly.items())],
        "category_statistics": dict(by_category),
        "severity_statistics": dict(by_severity),
        "resolution_statistics": {
            "total": total,
            "resolved": resolved,
            "pending": by_status.get("PENDING", 0),
            "verified": by_status.get("VERIFIED", 0),
            "responding": by_status.get("RESPONDING", 0),
            "rejected": by_status.get("REJECTED", 0),
            "resolution_rate_pct": resolution_rate,
        },
    }


@router.get("/export/csv")
def export_incidents_csv(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    incidents = db.query(Incident).order_by(Incident.detected_at.desc()).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "ID",
            "Code",
            "Title",
            "Category",
            "Severity",
            "Status",
            "Confidence",
            "Source",
            "Is Demo",
            "Location",
            "Latitude",
            "Longitude",
            "Detected At",
        ]
    )
    for inc in incidents:
        writer.writerow(
            [
                inc.id,
                inc.incident_code,
                inc.title,
                inc.incident_type,
                inc.severity.upper() if inc.severity else "",
                inc.status.upper() if inc.status else "",
                round(inc.confidence, 3) if inc.confidence is not None else "Unavailable",
                inc.data_source,
                inc.is_demo,
                inc.location_name,
                inc.latitude,
                inc.longitude,
                inc.detected_at.isoformat() if inc.detected_at else "",
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=forestvigil_incidents_report.csv"},
    )
