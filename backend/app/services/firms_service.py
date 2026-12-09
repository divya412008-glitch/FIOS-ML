import csv
import io
import json
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import (
    Alert,
    FireHotspot,
    ForestSector,
    Incident,
    IncidentHistory,
    SyncLog,
)
from app.utils.geo_utils import haversine_km

logger = logging.getLogger(__name__)

FIRMS_VIIRS_DATASETS = [
    ("VIIRS_NOAA20_NRT", "NOAA-20 VIIRS"),
    ("VIIRS_SNPP_NRT", "Suomi-NPP VIIRS"),
]
FIRMS_ENDPOINT_TEMPLATE = (
    "https://firms.modaps.eosdis.nasa.gov/api/area/csv/{NASA_FIRMS_MAP_KEY}/{dataset}/{bbox}/{days}"
)


def _redact_secret(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "<REDACTED_MAP_KEY>")
    return text


def _safe_float(val: Optional[str]) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _numeric_confidence_only_if_supplied(raw_conf: Optional[str]) -> Optional[float]:
    """Return numeric 0..1 confidence ONLY when the API explicitly supplies a numeric score."""
    if raw_conf is None:
        return None
    s = str(raw_conf).strip()
    try:
        num = float(s)
        return round(min(1.0, max(0.0, num / 100.0 if num > 1.0 else num)), 3)
    except ValueError:
        return None


def _severity_from_api_fields(frp: Optional[float], raw_conf: Optional[str]) -> str:
    c = (raw_conf or "").strip().lower()
    if frp is not None:
        if frp >= 25.0 or (frp >= 15.0 and c in ("h", "high")):
            return "critical"
        if frp >= 10.0 or c in ("h", "high"):
            return "high"
    if c in ("h", "high"):
        return "high"
    return "medium"


def _parse_acq_datetime(acq_date: str, acq_time: str) -> datetime:
    t = (acq_time or "0000").zfill(4)
    return datetime.strptime(f"{acq_date} {t[:2]}:{t[2:4]}", "%Y-%m-%d %H:%M").replace(
        tzinfo=timezone.utc
    )


def _compute_sector_bbox(sectors: List[ForestSector]) -> str:
    if not sectors:
        return "75.5,9.5,77.5,12.2"
    pad = 0.25
    west = max(-180.0, min(s.longitude for s in sectors) - pad)
    south = max(-90.0, min(s.latitude for s in sectors) - pad)
    east = min(180.0, max(s.longitude for s in sectors) + pad)
    north = min(90.0, max(s.latitude for s in sectors) + pad)
    return f"{west:.4f},{south:.4f},{east:.4f},{north:.4f}"


def _fetch_firms_dataset_csv(
    map_key: str,
    dataset: str,
    bbox: str,
    days: int = 2,
    retries: int = 2,
) -> List[Dict[str, str]]:
    url = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{map_key}/{dataset}/{bbox}/{days}"
    last_err: Optional[str] = None
    for attempt in range(retries + 1):
        try:
            with httpx.Client(timeout=15.0, follow_redirects=True) as client:
                resp = client.get(url)
                resp.raise_for_status()
                text = resp.text.strip()
                if not text:
                    return []
                first_line = text.splitlines()[0].lower()
                if "latitude" not in first_line or "longitude" not in first_line:
                    raise RuntimeError(f"Unexpected NASA FIRMS API response: {text[:180]}")
                return list(csv.DictReader(io.StringIO(text)))
        except Exception as exc:
            last_err = _redact_secret(str(exc), map_key)
            if attempt < retries:
                time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(last_err or "Unknown NASA FIRMS API error")


def _get_last_successful_firms_sync(db: Session) -> Optional[str]:
    row = (
        db.query(SyncLog)
        .filter(SyncLog.job_name == "firms_sync", SyncLog.status == "success")
        .order_by(SyncLog.completed_at.desc())
        .first()
    )
    return row.completed_at.isoformat() if row and row.completed_at else None


def _serialize_hotspot(h: FireHotspot, sector_name: Optional[str] = None) -> Dict[str, Any]:
    return {
        "id": h.id,
        "source_key": h.source_key,
        "sector_id": h.sector_id,
        "sector_name": sector_name or (h.sector.name if h.sector else "Configured Region"),
        "latitude": h.latitude,
        "longitude": h.longitude,
        "brightness_k": h.bright_ti4,
        "bright_ti4": h.bright_ti4,
        "bright_ti5": h.bright_ti5,
        "frp_mw": h.frp,
        "frp": h.frp,
        "scan": h.scan,
        "track": h.track,
        "acq_date": h.acq_date,
        "acq_time": h.acq_time,
        "acquisition_timestamp": h.acquired_at.isoformat() if h.acquired_at else None,
        "satellite": h.satellite,
        "instrument": h.instrument,
        "confidence": h.confidence,
        "daynight": h.daynight,
        "version": h.version,
        "api_source": h.api_source,
        "is_live_latest": h.is_live_latest,
        "is_demo": False,
        "incident_id": h.incident_id,
        "synced_at": h.synced_at.isoformat() if h.synced_at else None,
        "source": f"NASA FIRMS {h.api_source}",
    }


def get_historical_firms_hotspots(db: Session, limit: int = 100) -> Dict[str, Any]:
    rows = (
        db.query(FireHotspot)
        .order_by(FireHotspot.acquired_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "count": len(rows),
        "last_successful_sync": _get_last_successful_firms_sync(db),
        "hotspots": [_serialize_hotspot(r) for r in rows],
    }


def sync_firms_hotspots(db: Session) -> Dict[str, Any]:
    """
    Synchronize active VIIRS fire hotspots from the official NASA FIRMS Area API
    using NASA_FIRMS_MAP_KEY from backend/.env.
    """
    started_at = datetime.now(timezone.utc)
    map_key = settings.NASA_FIRMS_MAP_KEY.strip()
    sectors = db.query(ForestSector).all()
    bbox = _compute_sector_bbox(sectors)
    last_ok_sync = _get_last_successful_firms_sync(db)

    if not map_key:
        msg = (
            "NASA_FIRMS_MAP_KEY is not configured in backend/.env. "
            "Obtain a free MAP_KEY at https://firms.modaps.eosdis.nasa.gov/api/map_key/ "
            "and set NASA_FIRMS_MAP_KEY in backend/.env to enable live VIIRS fire monitoring."
        )
        log = SyncLog(
            job_name="firms_sync",
            status="skipped",
            records_fetched=0,
            new_incidents_created=0,
            duplicates_skipped=0,
            message=msg,
            started_at=started_at,
            completed_at=datetime.now(timezone.utc),
        )
        db.add(log)
        db.commit()

        historical = (
            db.query(FireHotspot)
            .order_by(FireHotspot.acquired_at.desc())
            .limit(50)
            .all()
        )
        return {
            "status": "api_key_missing",
            "mode": "api_key_missing",
            "map_key_configured": False,
            "is_demo": False,
            "endpoint_template": FIRMS_ENDPOINT_TEMPLATE,
            "configured_bbox": bbox,
            "last_successful_sync": last_ok_sync,
            "notice": msg,
            "count": 0,
            "live_count": 0,
            "historical_count": len(historical),
            "new_observations_saved": 0,
            "new_incidents_created": 0,
            "duplicates_skipped": 0,
            "hotspots": [],
            "live_hotspots": [],
            "historical_hotspots": [_serialize_hotspot(h) for h in historical],
        }

    fetched_rows: List[Tuple[str, str, Dict[str, str]]] = []
    dataset_errors: List[str] = []

    for dataset, default_sat in FIRMS_VIIRS_DATASETS:
        try:
            rows = _fetch_firms_dataset_csv(map_key=map_key, dataset=dataset, bbox=bbox, days=2)
            for row in rows:
                fetched_rows.append((dataset, default_sat, row))
        except Exception as exc:
            dataset_errors.append(f"{dataset}: {_redact_secret(str(exc), map_key)}")

    if not fetched_rows and dataset_errors:
        err_msg = f"NASA FIRMS API request failed ({'; '.join(dataset_errors)})."
        logger.warning(err_msg)
        completed = datetime.now(timezone.utc)
        log = SyncLog(
            job_name="firms_sync",
            status="failed",
            records_fetched=0,
            new_incidents_created=0,
            duplicates_skipped=0,
            message=err_msg,
            started_at=started_at,
            completed_at=completed,
        )
        db.add(log)
        db.commit()
        historical = (
            db.query(FireHotspot)
            .order_by(FireHotspot.acquired_at.desc())
            .limit(50)
            .all()
        )
        return {
            "status": "api_error",
            "mode": "api_error",
            "map_key_configured": True,
            "is_demo": False,
            "endpoint_template": FIRMS_ENDPOINT_TEMPLATE,
            "configured_bbox": bbox,
            "last_successful_sync": last_ok_sync,
            "notice": err_msg,
            "count": 0,
            "live_count": 0,
            "historical_count": len(historical),
            "new_observations_saved": 0,
            "new_incidents_created": 0,
            "duplicates_skipped": 0,
            "hotspots": [],
            "live_hotspots": [],
            "historical_hotspots": [_serialize_hotspot(h) for h in historical],
        }

    # Mark previous live rows as historical before recording the fresh live API snapshot
    db.query(FireHotspot).filter(FireHotspot.is_live_latest.is_(True)).update({"is_live_latest": False})
    db.flush()

    new_obs = 0
    new_incidents = 0
    duplicates = 0
    live_items: List[FireHotspot] = []

    for dataset, default_sat, row in fetched_rows:
        lat = _safe_float(row.get("latitude"))
        lng = _safe_float(row.get("longitude"))
        acq_date = (row.get("acq_date") or "").strip()
        acq_time = (row.get("acq_time") or "").strip()
        if lat is None or lng is None or not acq_date or not acq_time:
            continue

        try:
            acquired_at = _parse_acq_datetime(acq_date, acq_time)
        except ValueError:
            continue

        sat = (row.get("satellite") or default_sat).strip() or None
        instrument = (row.get("instrument") or "VIIRS").strip() or None
        raw_conf = (row.get("confidence") or "").strip() or None
        bright_ti4 = _safe_float(row.get("bright_ti4"))
        bright_ti5 = _safe_float(row.get("bright_ti5"))
        frp = _safe_float(row.get("frp"))
        scan = _safe_float(row.get("scan"))
        track = _safe_float(row.get("track"))
        daynight = (row.get("daynight") or "").strip() or None
        version = (row.get("version") or "").strip() or None

        matched_sector: Optional[ForestSector] = None
        min_dist = 9999.0
        for sec in sectors:
            radius = sec.radius_km or settings.FIRMS_SECTOR_RADIUS_KM
            dist = haversine_km(lat, lng, sec.latitude, sec.longitude)
            if dist <= radius and dist < min_dist:
                min_dist = dist
                matched_sector = sec

        # Only persist observations inside configured forest sector coverage
        if matched_sector is None:
            continue

        source_key = f"FIRMS:{dataset}:{lat:.5f}:{lng:.5f}:{acq_date}:{acq_time}"
        existing_hs = db.query(FireHotspot).filter(FireHotspot.source_key == source_key).first()

        if existing_hs:
            existing_hs.is_live_latest = True
            existing_hs.synced_at = datetime.now(timezone.utc)
            duplicates += 1
            live_items.append(existing_hs)
            continue

        incident_id: Optional[int] = None
        existing_inc = db.query(Incident).filter(Incident.external_source_id == source_key).first()
        if existing_inc:
            incident_id = existing_inc.id
        else:
            severity = _severity_from_api_fields(frp, raw_conf)
            numeric_conf = _numeric_confidence_only_if_supplied(raw_conf)
            inc = Incident(
                incident_code=f"FIRMS-{datetime.now(timezone.utc).strftime('%y%m%d')}-{uuid.uuid4().hex[:4].upper()}",
                external_source_id=source_key,
                title=f"NASA FIRMS Active Fire in {matched_sector.name}",
                category="forest_fire",
                severity=severity,
                status="pending",
                data_source="nasa_firms",
                analysis_method=dataset.lower(),
                is_demo=False,
                confidence=numeric_conf,
                latitude=lat,
                longitude=lng,
                location_name=f"{matched_sector.name} ({min_dist:.1f} km from sector center)",
                sector_id=matched_sector.id,
                detected_at=acquired_at,
                description=(
                    f"Official NASA FIRMS {dataset} observation. "
                    f"Satellite: {sat or 'N/A'}, Confidence: {raw_conf or 'Not supplied'}, "
                    f"Bright TI4: {bright_ti4 if bright_ti4 is not None else 'N/A'} K, "
                    f"FRP: {frp if frp is not None else 'N/A'} MW."
                ),
                ai_summary=f"NASA FIRMS {dataset} hotspot at {lat:.4f}, {lng:.4f} acquired {acq_date} {acq_time} UTC.",
                metadata_json=json.dumps(
                    {
                        "source_key": source_key,
                        "dataset": dataset,
                        "satellite": sat,
                        "instrument": instrument,
                        "raw_confidence": raw_conf,
                        "bright_ti4": bright_ti4,
                        "bright_ti5": bright_ti5,
                        "frp_mw": frp,
                        "daynight": daynight,
                    }
                ),
            )
            db.add(inc)
            db.commit()
            db.refresh(inc)
            incident_id = inc.id

            db.add(
                IncidentHistory(
                    incident_id=inc.id,
                    updated_by=None,
                    actor_name="NASA FIRMS Official API Sync",
                    previous_status=None,
                    new_status="pending",
                    remarks=f"Ingested from {dataset} ({source_key}).",
                )
            )
            db.add(
                Alert(
                    incident_id=inc.id,
                    message=f"NASA FIRMS Fire Hotspot in {matched_sector.name} ({acq_date} {acq_time} UTC)",
                    priority=severity.upper(),
                    is_read=False,
                )
            )
            db.commit()
            new_incidents += 1

        hs = FireHotspot(
            source_key=source_key,
            sector_id=matched_sector.id,
            latitude=lat,
            longitude=lng,
            bright_ti4=bright_ti4,
            bright_ti5=bright_ti5,
            frp=frp,
            scan=scan,
            track=track,
            acq_date=acq_date,
            acq_time=acq_time,
            acquired_at=acquired_at,
            satellite=sat,
            instrument=instrument,
            confidence=raw_conf,
            daynight=daynight,
            version=version,
            api_source=dataset,
            is_live_latest=True,
            incident_id=incident_id,
        )
        db.add(hs)
        db.commit()
        db.refresh(hs)
        new_obs += 1
        live_items.append(hs)

    completed_at = datetime.now(timezone.utc)
    msg = (
        f"Official NASA FIRMS sync complete ({bbox}): {len(fetched_rows)} API row(s) inspected, "
        f"{len(live_items)} inside configured forest sectors ({new_obs} new saved, {duplicates} duplicates skipped, {new_incidents} alerts created)."
    )
    if dataset_errors:
        msg += f" Partial warnings: {'; '.join(dataset_errors)}"

    log = SyncLog(
        job_name="firms_sync",
        status="success",
        records_fetched=len(live_items),
        new_incidents_created=new_incidents,
        duplicates_skipped=duplicates,
        message=msg,
        started_at=started_at,
        completed_at=completed_at,
    )
    db.add(log)
    db.commit()

    historical_rows = (
        db.query(FireHotspot)
        .filter(FireHotspot.is_live_latest.is_(False))
        .order_by(FireHotspot.acquired_at.desc())
        .limit(50)
        .all()
    )

    return {
        "status": "ok",
        "mode": "official_nasa_firms_api",
        "map_key_configured": True,
        "is_demo": False,
        "endpoint_template": FIRMS_ENDPOINT_TEMPLATE,
        "configured_bbox": bbox,
        "last_successful_sync": completed_at.isoformat(),
        "notice": msg,
        "count": len(live_items),
        "live_count": len(live_items),
        "historical_count": len(historical_rows),
        "new_observations_saved": new_obs,
        "new_incidents_created": new_incidents,
        "duplicates_skipped": duplicates,
        "hotspots": [_serialize_hotspot(h) for h in live_items],
        "live_hotspots": [_serialize_hotspot(h) for h in live_items],
        "historical_hotspots": [_serialize_hotspot(h) for h in historical_rows],
    }


def get_firms_hotspots(db: Optional[Session] = None, trigger_sync: bool = True) -> Dict[str, Any]:
    """Retrieve live FIRMS status/observations (without side-effecting sync if trigger_sync=False)."""
    if db is None:
        from app.database.session import SessionLocal

        local_db = SessionLocal()
        try:
            return get_firms_hotspots(local_db, trigger_sync=trigger_sync)
        finally:
            local_db.close()

    if trigger_sync:
        return sync_firms_hotspots(db)

    map_key_set = bool(settings.NASA_FIRMS_MAP_KEY.strip())
    sectors = db.query(ForestSector).all()
    bbox = _compute_sector_bbox(sectors)
    last_ok = _get_last_successful_firms_sync(db)
    last_any = (
        db.query(SyncLog)
        .filter(SyncLog.job_name == "firms_sync")
        .order_by(SyncLog.completed_at.desc())
        .first()
    )
    live_rows = (
        db.query(FireHotspot)
        .filter(FireHotspot.is_live_latest.is_(True))
        .order_by(FireHotspot.acquired_at.desc())
        .all()
    )
    hist_rows = (
        db.query(FireHotspot)
        .filter(FireHotspot.is_live_latest.is_(False))
        .order_by(FireHotspot.acquired_at.desc())
        .limit(50)
        .all()
    )

    if not map_key_set:
        status = "api_key_missing"
        notice = (
            "NASA_FIRMS_MAP_KEY is not configured in backend/.env. "
            "No live FIRMS observations can be retrieved without an official MAP_KEY."
        )
    elif last_any and last_any.status == "failed":
        status = "api_error"
        notice = last_any.message
    else:
        status = "ok"
        notice = last_any.message if last_any else "Ready for official NASA FIRMS synchronization."

    return {
        "status": status,
        "mode": "official_nasa_firms_api" if map_key_set else "api_key_missing",
        "map_key_configured": map_key_set,
        "is_demo": False,
        "endpoint_template": FIRMS_ENDPOINT_TEMPLATE,
        "configured_bbox": bbox,
        "last_successful_sync": last_ok,
        "notice": notice,
        "count": len(live_rows),
        "live_count": len(live_rows),
        "historical_count": len(hist_rows),
        "hotspots": [_serialize_hotspot(h) for h in live_rows],
        "live_hotspots": [_serialize_hotspot(h) for h in live_rows],
        "historical_hotspots": [_serialize_hotspot(h) for h in hist_rows],
    }
