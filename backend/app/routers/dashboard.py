from collections import Counter, defaultdict
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.core.security import get_current_user
from app.database.session import get_db
from app.models.entities import Incident, User
from app.schemas.schemas import IncidentOut
from app.services.dashboard_service import build_unified_dashboard_overview

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/overview")
def get_unified_dashboard_overview(
    sector_id: Optional[int] = Query(default=None),
    status: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    include_demo: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """
    Unified real-data Forest Officer dashboard overview aggregating Fire, Deforestation,
    Landslide, Wildlife Monitoring, and Animal Injury Triage.
    """
    try:
        return build_unified_dashboard_overview(
            db,
            sector_id=sector_id,
            status=status,
            severity=severity,
            date_from=date_from,
            date_to=date_to,
            include_demo=include_demo,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/stats")
def get_dashboard_stats(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    incidents = (
        db.query(Incident)
        .options(joinedload(Incident.action_logs))
        .order_by(Incident.detected_at.desc())
        .all()
    )
    by_category = Counter(i.category for i in incidents)
    by_status = Counter(i.status for i in incidents)

    daily_map = defaultdict(lambda: {"date": "", "count": 0})
    for inc in incidents:
        day = inc.detected_at.strftime("%Y-%m-%d") if inc.detected_at else "unknown"
        daily_map[day]["date"] = day
        daily_map[day]["count"] += 1

    return {
        "total_incidents": len(incidents),
        "total_forest_fires": by_category.get("forest_fire", 0),
        "total_deforestation": by_category.get("deforestation", 0),
        "total_landslides": by_category.get("landslide", 0),
        "total_wildlife_alerts": (
            by_category.get("wildlife_sighting", 0)
            + by_category.get("injured_animal", 0)
            + by_category.get("poaching_alert", 0)
        ),
        "pending_incidents": by_status.get("pending", 0),
        "verified_incidents": by_status.get("verified", 0),
        "resolved_incidents": by_status.get("resolved", 0),
        "category_stats": dict(by_category),
        "status_stats": dict(by_status),
        "incident_trends": sorted(daily_map.values(), key=lambda x: x["date"]),
        "recent_incidents": [IncidentOut.model_validate(i) for i in incidents[:6]],
    }
