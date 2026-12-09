import json
from collections import Counter, defaultdict
from datetime import date, datetime, time, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.ml.registry import MODEL_REGISTRY, get_ml_registry_status
from app.models.entities import (
    Alert,
    CameraTrapStation,
    CameraTrapSubmission,
    FireHotspot,
    ForestSector,
    Incident,
    SatelliteComparison,
    SatelliteObservation,
)
from app.schemas.schemas import normalize_severity, normalize_status
from app.services.firms_service import _get_last_successful_firms_sync
from app.services.scheduler_service import sync_engine

ALL_STATUS_KEYS = ("pending", "verified", "responding", "resolved", "rejected")
ALL_SEVERITY_KEYS = ("low", "medium", "high", "critical")


def _to_naive_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _parse_bound(raw: Optional[str], is_end: bool = False) -> Optional[datetime]:
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    try:
        if len(text) == 10 and text[4] == "-" and text[7] == "-":
            d = date.fromisoformat(text)
            t = time.max if is_end else time.min
            return datetime.combine(d, t)
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return _to_naive_utc(parsed)
    except ValueError as exc:
        raise ValueError(f"Invalid date/datetime filter '{raw}': expected ISO date or datetime") from exc


def parse_dashboard_filters(
    *,
    sector_id: Optional[int] = None,
    status: Optional[str] = None,
    severity: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    include_demo: bool = False,
) -> Dict[str, Any]:
    norm_status: Optional[str] = None
    if status and status.strip().lower() != "all":
        norm_status = normalize_status(status)

    norm_severity: Optional[str] = None
    if severity and severity.strip().lower() != "all":
        norm_severity = normalize_severity(severity)

    dt_from = _parse_bound(date_from, is_end=False)
    dt_to = _parse_bound(date_to, is_end=True)
    if dt_from is not None and dt_to is not None and dt_from > dt_to:
        raise ValueError("date_from must be earlier than or equal to date_to")

    return {
        "sector_id": sector_id,
        "status": norm_status,
        "severity": norm_severity,
        "date_from": dt_from,
        "date_to": dt_to,
        "include_demo": bool(include_demo),
    }


def _in_date_range(dt: Optional[datetime], dt_from: Optional[datetime], dt_to: Optional[datetime]) -> bool:
    if dt_from is None and dt_to is None:
        return True
    val = _to_naive_utc(dt)
    if val is None:
        return False
    if dt_from is not None and val < dt_from:
        return False
    if dt_to is not None and val > dt_to:
        return False
    return True


def _serialize_incident_item(inc: Incident) -> Dict[str, Any]:
    conf = round(float(inc.confidence), 3) if inc.confidence is not None else None
    return {
        "id": inc.id,
        "incident_code": inc.incident_code,
        "title": inc.title,
        "category": inc.category,
        "severity": inc.severity,
        "status": inc.status,
        "data_source": inc.data_source,
        "analysis_method": inc.analysis_method,
        "is_demo": bool(inc.is_demo),
        "confidence": conf,
        "confidence_available": conf is not None,
        "confidence_display": f"{round(conf * 100)}%" if conf is not None else "Unavailable",
        "latitude": inc.latitude,
        "longitude": inc.longitude,
        "location_name": inc.location_name,
        "sector_id": inc.sector_id,
        "detected_at": inc.detected_at.isoformat() if inc.detected_at else None,
        "image_url": inc.image_url,
        "annotated_image_url": inc.annotated_image_url,
        "assigned_unit": inc.assigned_unit or "",
        "verification_notes": inc.verification_notes or "",
    }


def _serialize_comparison_brief(comp: Optional[SatelliteComparison]) -> Optional[Dict[str, Any]]:
    if comp is None:
        return None
    extra: Dict[str, Any] = {}
    if comp.extra_metadata_json:
        try:
            parsed = json.loads(comp.extra_metadata_json)
            if isinstance(parsed, dict):
                extra = parsed
        except ValueError:
            extra = {}
    return {
        "id": comp.id,
        "sector_id": comp.sector_id,
        "analysis_task": comp.analysis_task,
        "baseline_date": comp.baseline_date.isoformat() if comp.baseline_date else None,
        "current_date": comp.current_date.isoformat() if comp.current_date else None,
        "vegetation_loss_pct": comp.vegetation_loss_pct,
        "loss_patches": comp.loss_patches,
        "review_status": comp.review_status or "pending_review",
        "model_configured": bool(comp.model_configured),
        "incident_id": comp.incident_id,
        "dem_available": bool(extra.get("dem", {}).get("available")) if isinstance(extra.get("dem"), dict) else None,
        "rainfall_available": bool(extra.get("rainfall", {}).get("available")) if isinstance(extra.get("rainfall"), dict) else None,
        "created_at": comp.created_at.isoformat() if comp.created_at else None,
    }


def build_unified_dashboard_overview(
    db: Session,
    *,
    sector_id: Optional[int] = None,
    status: Optional[str] = None,
    severity: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    include_demo: bool = False,
) -> Dict[str, Any]:
    """
    Aggregate genuine operational data across all 5 ForestVigil monitoring modules
    without fabricating detections, hotspots, or confidence scores.
    """
    flt = parse_dashboard_filters(
        sector_id=sector_id,
        status=status,
        severity=severity,
        date_from=date_from,
        date_to=date_to,
        include_demo=include_demo,
    )
    dt_from: Optional[datetime] = flt["date_from"]
    dt_to: Optional[datetime] = flt["date_to"]
    f_sector = flt["sector_id"]
    f_status = flt["status"]
    f_severity = flt["severity"]
    inc_demo = flt["include_demo"]

    all_incidents: List[Incident] = (
        db.query(Incident)
        .options(joinedload(Incident.action_logs))
        .order_by(Incident.detected_at.desc())
        .all()
    )
    sectors: List[ForestSector] = db.query(ForestSector).order_by(ForestSector.code.asc()).all()
    stations: List[CameraTrapStation] = db.query(CameraTrapStation).order_by(CameraTrapStation.station_code.asc()).all()
    station_sector_map = {st.id: st.sector_id for st in stations}

    demo_all = [i for i in all_incidents if i.is_demo]
    demo_by_cat = Counter(i.category for i in demo_all)
    demo_by_status = Counter(i.status for i in demo_all)

    def _matches_incident(i: Incident, *, allow_demo: bool) -> bool:
        if not allow_demo and i.is_demo:
            return False
        if f_sector is not None and i.sector_id != f_sector:
            return False
        if f_status is not None and i.status != f_status:
            return False
        if f_severity is not None and i.severity != f_severity:
            return False
        if not _in_date_range(i.detected_at, dt_from, dt_to):
            return False
        return True

    # Operational real incidents matching filters (never contaminated by demo unless include_demo=True for display)
    real_incidents = [i for i in all_incidents if _matches_incident(i, allow_demo=False)]
    display_incidents = [i for i in all_incidents if _matches_incident(i, allow_demo=inc_demo)]

    # Overall counts (real by default; includes demo only when include_demo=True)
    counts_source = display_incidents if inc_demo else real_incidents
    by_status = {k: 0 for k in ALL_STATUS_KEYS}
    for k, v in Counter(i.status for i in counts_source).items():
        by_status[k] = v

    by_severity = {k: 0 for k in ALL_SEVERITY_KEYS}
    for k, v in Counter(i.severity for i in counts_source).items():
        by_severity[k] = v

    by_category = dict(Counter(i.category for i in counts_source))
    reviewed_ok = by_status["verified"] + by_status["responding"] + by_status["resolved"]
    reviewed_total = reviewed_ok + by_status["rejected"]
    verification_rate = round((reviewed_ok / reviewed_total) * 100.0, 1) if reviewed_total else 0.0

    # --- Module 1: Forest Fire (NASA FIRMS + real fire incidents) ---
    all_hotspots: List[FireHotspot] = db.query(FireHotspot).order_by(FireHotspot.acquired_at.desc()).all()
    filtered_hotspots = [
        h
        for h in all_hotspots
        if (f_sector is None or h.sector_id == f_sector)
        and _in_date_range(h.acquired_at, dt_from, dt_to)
    ]
    live_hotspots = [h for h in filtered_hotspots if h.is_live_latest]
    hist_hotspots = [h for h in filtered_hotspots if not h.is_live_latest]

    real_fire_incidents = [i for i in real_incidents if i.category == "forest_fire"]
    last_firms_sync = _get_last_successful_firms_sync(db)
    sync_status = sync_engine.get_status(db)
    firms_job = sync_status["jobs"].get("firms_sync", {})

    # --- Module 2 & 3: Satellite Comparisons & Observations ---
    all_comparisons: List[SatelliteComparison] = (
        db.query(SatelliteComparison).order_by(SatelliteComparison.created_at.desc()).all()
    )
    filtered_comparisons = [
        c
        for c in all_comparisons
        if (f_sector is None or c.sector_id == f_sector)
        and _in_date_range(c.created_at, dt_from, dt_to)
    ]
    defor_comps = [c for c in filtered_comparisons if c.analysis_task == "deforestation"]
    land_comps = [c for c in filtered_comparisons if c.analysis_task == "landslide"]

    def _comp_review_counts(items: List[SatelliteComparison]) -> Dict[str, int]:
        # Normalize NULL legacy review statuses to pending_review without mutating DB
        return dict(Counter((c.review_status or "pending_review") for c in items))

    all_sat_obs: List[SatelliteObservation] = db.query(SatelliteObservation).all()
    filtered_sat_obs = [
        o
        for o in all_sat_obs
        if (f_sector is None or o.sector_id == f_sector)
        and _in_date_range(o.acquisition_date, dt_from, dt_to)
    ]

    real_defor_incidents = [i for i in real_incidents if i.category == "deforestation"]
    real_land_incidents = [i for i in real_incidents if i.category == "landslide"]

    # --- Module 4 & 5: Wildlife & Animal Injury Triage ---
    all_subs: List[CameraTrapSubmission] = (
        db.query(CameraTrapSubmission).order_by(CameraTrapSubmission.captured_at.desc()).all()
    )
    filtered_subs = [
        s
        for s in all_subs
        if (f_sector is None or station_sector_map.get(s.station_id) == f_sector)
        and (f_status is None or (s.review_status or "pending") == f_status)
        and _in_date_range(s.captured_at, dt_from, dt_to)
    ]

    # Separate real incidents into wildlife vs injured_animal, and track unpromoted submissions
    # so a linked submission + incident is NEVER counted twice.
    real_wildlife_incidents = [
        i for i in real_incidents if i.category in ("wildlife_sighting", "poaching_alert")
    ]
    real_injury_incidents = [i for i in real_incidents if i.category == "injured_animal"]

    wildlife_subs = [s for s in filtered_subs if s.submission_kind != "injured_animal"]
    injury_subs = [s for s in filtered_subs if s.submission_kind == "injured_animal"]

    wildlife_unpromoted = [] if f_severity is not None else [s for s in wildlife_subs if s.incident_id is None]
    injury_unpromoted = [] if f_severity is not None else [s for s in injury_subs if s.incident_id is None]

    injury_status_counts = {k: 0 for k in ALL_STATUS_KEYS}
    for inc in real_injury_incidents:
        injury_status_counts[inc.status] = injury_status_counts.get(inc.status, 0) + 1
    for sub in injury_unpromoted:
        rs = sub.review_status or "pending"
        injury_status_counts[rs] = injury_status_counts.get(rs, 0) + 1

    responding_units = sorted(
        {inc.assigned_unit.strip() for inc in real_injury_incidents if inc.assigned_unit and inc.assigned_unit.strip()}
    )

    # --- Alerts (filter out demo alerts unless include_demo=True) ---
    all_alerts: List[Alert] = (
        db.query(Alert)
        .options(joinedload(Alert.incident))
        .order_by(Alert.created_at.desc())
        .all()
    )

    def _alert_matches(a: Alert, *, allow_demo: bool) -> bool:
        inc = a.incident
        if inc is None:
            return False
        if not allow_demo and inc.is_demo:
            return False
        if f_sector is not None and inc.sector_id != f_sector:
            return False
        if f_status is not None and inc.status != f_status:
            return False
        if f_severity is not None and inc.severity != f_severity:
            return False
        if not _in_date_range(a.created_at, dt_from, dt_to):
            return False
        return True

    real_alerts = [a for a in all_alerts if _alert_matches(a, allow_demo=False)]
    display_alerts = [a for a in all_alerts if _alert_matches(a, allow_demo=inc_demo)]
    pending_alerts_list = [a for a in display_alerts if not a.is_read]

    unread_critical_vet_alerts = sum(
        1
        for a in real_alerts
        if not a.is_read
        and a.priority == "CRITICAL"
        and a.incident is not None
        and a.incident.category == "injured_animal"
    )

    # --- Sector-wise summaries (strictly real incidents unless include_demo=True) ---
    sector_summaries: List[Dict[str, Any]] = []
    for sec in sectors:
        if f_sector is not None and sec.id != f_sector:
            continue
        sec_incs = [i for i in counts_source if i.sector_id == sec.id]
        sec_hotspots = [h for h in live_hotspots if h.sector_id == sec.id]
        sec_comps = [c for c in filtered_comparisons if c.sector_id == sec.id]
        sec_obs = [o for o in filtered_sat_obs if o.sector_id == sec.id]
        sec_traps = [t for t in stations if t.sector_id == sec.id]
        sector_summaries.append(
            {
                "id": sec.id,
                "code": sec.code,
                "name": sec.name,
                "division": sec.division,
                "latitude": sec.latitude,
                "longitude": sec.longitude,
                "canopy_cover_pct": sec.canopy_cover_pct,
                "ndvi_mean": sec.ndvi_mean,
                "cloud_cover_pct": sec.cloud_cover_pct,
                "imagery_status": sec.imagery_status,
                "risk_level": sec.risk_level,
                "incident_count": len(sec_incs),
                "pending_count": sum(1 for i in sec_incs if i.status == "pending"),
                "live_fire_hotspots": len(sec_hotspots),
                "satellite_comparisons": len(sec_comps),
                "satellite_observations": len(sec_obs),
                "camera_traps_online": sum(1 for t in sec_traps if t.status == "online"),
                "camera_traps_total": len(sec_traps),
            }
        )

    # --- Time-series for charts (chronological by YYYY-MM-DD) ---
    daily_map: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {
            "date": "",
            "total": 0,
            "forest_fire": 0,
            "deforestation": 0,
            "landslide": 0,
            "wildlife": 0,
            "injured_animal": 0,
            "firms_hotspots": 0,
        }
    )
    for inc in counts_source:
        if not inc.detected_at:
            continue
        day = _to_naive_utc(inc.detected_at).strftime("%Y-%m-%d")
        bucket = daily_map[day]
        bucket["date"] = day
        bucket["total"] += 1
        if inc.category == "forest_fire":
            bucket["forest_fire"] += 1
        elif inc.category == "deforestation":
            bucket["deforestation"] += 1
        elif inc.category == "landslide":
            bucket["landslide"] += 1
        elif inc.category == "injured_animal":
            bucket["injured_animal"] += 1
        else:
            bucket["wildlife"] += 1

    for hs in filtered_hotspots:
        if not hs.acquired_at:
            continue
        day = _to_naive_utc(hs.acquired_at).strftime("%Y-%m-%d")
        bucket = daily_map[day]
        bucket["date"] = day
        bucket["firms_hotspots"] += 1

    time_series = [daily_map[k] for k in sorted(daily_map.keys())]

    wildlife_yolo_ready = MODEL_REGISTRY["WILDLIFE_SIGHTING"].is_configured()
    injury_model_ready = MODEL_REGISTRY["INJURED_ANIMAL"].is_configured()

    return {
        "filters": {
            "sector_id": f_sector,
            "status": f_status,
            "severity": f_severity,
            "date_from": date_from,
            "date_to": date_to,
            "include_demo": inc_demo,
        },
        "counts": {
            "total_incidents": len(counts_source),
            "by_status": by_status,
            "by_severity": by_severity,
            "by_category": by_category,
            "verification_rate_pct": verification_rate,
        },
        "demo_summary": {
            "total_demo_incidents": len(demo_all),
            "by_category": dict(demo_by_cat),
            "by_status": dict(demo_by_status),
            "included_in_counts": inc_demo,
        },
        "modules": {
            "forest_fire": {
                "live_hotspots_count": len(live_hotspots),
                "historical_hotspots_count": len(hist_hotspots),
                "total_hotspots_count": len(filtered_hotspots),
                "incidents_count": len(real_fire_incidents),
                "incidents_by_status": dict(Counter(i.status for i in real_fire_incidents)),
                "last_successful_sync": (
                    last_firms_sync.isoformat()
                    if hasattr(last_firms_sync, "isoformat")
                    else last_firms_sync
                ),
                "last_sync_status": firms_job.get("last_status"),
                "map_key_configured": bool(settings.NASA_FIRMS_MAP_KEY.strip()),
                "model_configured": MODEL_REGISTRY["FOREST_FIRE"].is_configured(),
            },
            "deforestation": {
                "comparisons_total": len(defor_comps),
                "by_review_status": _comp_review_counts(defor_comps),
                "promoted_incidents_count": len(real_defor_incidents),
                "incidents_by_status": dict(Counter(i.status for i in real_defor_incidents)),
                "indexed_scenes_count": len(filtered_sat_obs),
                "latest_comparison": _serialize_comparison_brief(defor_comps[0] if defor_comps else None),
                "model_configured": MODEL_REGISTRY["DEFORESTATION"].is_configured(),
            },
            "landslide": {
                "comparisons_total": len(land_comps),
                "by_review_status": _comp_review_counts(land_comps),
                "promoted_incidents_count": len(real_land_incidents),
                "incidents_by_status": dict(Counter(i.status for i in real_land_incidents)),
                "latest_comparison": _serialize_comparison_brief(land_comps[0] if land_comps else None),
                "model_configured": MODEL_REGISTRY["LANDSLIDE"].is_configured(),
            },
            "wildlife": {
                "camera_trap_uploads": sum(1 for s in wildlife_subs if s.source_type == "camera_trap_upload"),
                "camera_trap_inbox": sum(1 for s in wildlife_subs if s.source_type == "camera_trap_inbox"),
                "manual_field_reports": sum(1 for s in wildlife_subs if s.source_type == "manual_field_report"),
                "submissions_total": len(wildlife_subs),
                "linked_submissions_count": len(wildlife_subs) - len(wildlife_unpromoted),
                "unpromoted_submissions_count": len(wildlife_unpromoted),
                "sightings_incidents_count": sum(1 for i in real_wildlife_incidents if i.category == "wildlife_sighting"),
                "hunting_incidents_count": sum(1 for i in real_wildlife_incidents if i.category == "poaching_alert"),
                "unique_tracked_cases": len(real_wildlife_incidents) + len(wildlife_unpromoted),
                "stations_online": sum(1 for t in stations if t.status == "online"),
                "stations_total": len(stations),
                "yolo_configured": wildlife_yolo_ready,
                "model_status": "TRAINED_MODEL_READY" if wildlife_yolo_ready else "MODEL_NOT_CONFIGURED",
            },
            "animal_injury": {
                "incidents_total": len(real_injury_incidents),
                "submissions_total": len(injury_subs),
                "linked_submissions_count": len(injury_subs) - len(injury_unpromoted),
                "unpromoted_submissions_count": len(injury_unpromoted),
                "unique_cases_total": len(real_injury_incidents) + len(injury_unpromoted),
                "by_status": injury_status_counts,
                "responding_units": responding_units,
                "unread_critical_veterinary_alerts": unread_critical_vet_alerts,
                "model_configured": injury_model_ready,
                "model_status": "TRAINED_MODEL_READY" if injury_model_ready else "MODEL_NOT_CONFIGURED",
            },
        },
        "recent_incidents": [_serialize_incident_item(inc) for inc in counts_source[:15]],
        "pending_alerts": [
            {
                "id": a.id,
                "incident_id": a.incident_id,
                "incident_code": a.incident.incident_code if a.incident else None,
                "category": a.incident.category if a.incident else None,
                "severity": a.incident.severity if a.incident else None,
                "incident_status": a.incident.status if a.incident else None,
                "is_demo": bool(a.incident.is_demo) if a.incident else False,
                "message": a.message,
                "priority": a.priority,
                "is_read": bool(a.is_read),
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in pending_alerts_list[:20]
        ],
        "sector_summaries": sector_summaries,
        "time_series": time_series,
        "sync_and_sources": {
            "scheduler_running": sync_status["scheduler_running"],
            "jobs": sync_status["jobs"],
            "models": get_ml_registry_status(),
            "integrations": {
                "nasa_firms_map_key_configured": bool(settings.NASA_FIRMS_MAP_KEY.strip()),
                "sentinel2_stac_source": "ESA Copernicus Sentinel-2 L2A (Planetary Computer)",
                "dem_source": "ESA Copernicus GLO-30 DEM (30m)",
                "rainfall_source": "Open-Meteo ERA5 Historical Weather Archive",
            },
        },
    }
