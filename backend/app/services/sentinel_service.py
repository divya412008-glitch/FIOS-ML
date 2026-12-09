import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote, urlparse

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.ml.registry import MODEL_REGISTRY
from app.models.entities import (
    ForestSector,
    SatelliteComparison,
    SatelliteObservation,
    SyncLog,
)

PLANETARY_COMPUTER_STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
ELEMENT84_STAC = "https://earth-search.aws.element84.com/v1/search"

ALLOWED_PREVIEW_PREFIXES = (
    "https://planetarycomputer.microsoft.com/api/data/v1/item/preview.png",
    "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/",
)


def is_allowed_preview_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return False
    return any(url.startswith(prefix) for prefix in ALLOWED_PREVIEW_PREFIXES)


def get_sentinel2_metadata(db: Session) -> Dict[str, Any]:
    """Return Sentinel-2 / Landsat pass metadata and integration status."""
    sectors = db.query(ForestSector).order_by(ForestSector.code.asc()).all()
    sentinel_hub_configured = bool(getattr(settings, "SENTINEL_HUB_CLIENT_ID", "").strip())
    gee_configured = bool(
        getattr(settings, "GEE_PROJECT_ID", "").strip()
        and getattr(settings, "GEE_SERVICE_ACCOUNT", "").strip()
    )

    return {
        "provider": "ESA Copernicus Sentinel-2 L2A (via Open STAC Catalog)",
        "is_continuous_video": False,
        "revisit_note": (
            "Optical satellite imagery depends on orbital revisit intervals (Sentinel-2 ~5 days, Landsat-9 ~16 days) "
            "and cloud cover. It is never continuous real-time video."
        ),
        "open_stac_enabled": True,
        "copernicus_api_configured": sentinel_hub_configured,
        "gee_configured": gee_configured,
        "required_credentials": {
            "open_stac": "None required (uses Microsoft Planetary Computer / Element84 public STAC APIs)",
            "google_earth_engine": []
            if gee_configured
            else ["GEE_PROJECT_ID", "GEE_SERVICE_ACCOUNT", "GEE_PRIVATE_KEY_PATH"],
            "sentinel_hub": []
            if sentinel_hub_configured
            else ["SENTINEL_HUB_CLIENT_ID", "SENTINEL_HUB_CLIENT_SECRET"],
            "nasa_firms": []
            if settings.NASA_FIRMS_MAP_KEY.strip()
            else ["NASA_FIRMS_MAP_KEY (optional for area API; public 24h South Asia NRT feed active)"],
        },
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "sectors": [
            {
                "id": s.id,
                "code": s.code,
                "name": s.name,
                "latitude": s.latitude,
                "longitude": s.longitude,
                "radius_km": s.radius_km,
                "last_satellite_source": s.last_satellite_source,
                "last_satellite_pass": s.last_satellite_pass.isoformat() if s.last_satellite_pass else None,
                "next_expected_pass": s.next_expected_pass.isoformat() if s.next_expected_pass else None,
                "cloud_cover_pct": s.cloud_cover_pct,
                "imagery_status": s.imagery_status,
                "ndvi_mean": s.ndvi_mean,
            }
            for s in sectors
        ],
    }


def _sector_bbox(lat: float, lng: float, half_deg: float = 0.08) -> List[float]:
    return [
        round(max(-180.0, lng - half_deg), 4),
        round(max(-90.0, lat - half_deg), 4),
        round(min(180.0, lng + half_deg), 4),
        round(min(90.0, lat + half_deg), 4),
    ]


def _normalize_stac_feature(feat: Dict[str, Any], source_label: str) -> Dict[str, Any]:
    props = feat.get("properties", {}) or {}
    assets = feat.get("assets", {}) or {}

    preview_href = None
    if "rendered_preview" in assets and assets["rendered_preview"].get("href"):
        preview_href = assets["rendered_preview"]["href"]
    elif "thumbnail" in assets and assets["thumbnail"].get("href"):
        preview_href = assets["thumbnail"]["href"]

    proxied_preview = (
        f"/api/satellite/sentinel2/preview?url={quote(preview_href, safe='')}"
        if preview_href and is_allowed_preview_url(preview_href)
        else None
    )

    cloud_pct = props.get("eo:cloud_cover")
    cloud_val = round(float(cloud_pct), 2) if cloud_pct is not None else None

    mgrs = (
        props.get("s2:mgrs_tile")
        or (
            f"{props.get('mgrs:utm_zone', '')}{props.get('mgrs:latitude_band', '')}{props.get('mgrs:grid_square', '')}"
            if props.get("mgrs:grid_square")
            else None
        )
    )

    return {
        "scene_id": feat.get("id"),
        "acquisition_date": props.get("datetime"),
        "source": source_label,
        "collection": feat.get("collection", "sentinel-2-l2a"),
        "platform": props.get("platform", "sentinel-2"),
        "constellation": props.get("constellation", "sentinel-2"),
        "resolution": "10m (True Color TCI)",
        "cloud_cover_pct": cloud_val,
        "cloud_warning": bool(cloud_val is not None and cloud_val > 35.0),
        "mgrs_tile": mgrs,
        "epsg": props.get("proj:epsg"),
        "sun_elevation": round(float(props["view:sun_elevation"]), 2)
        if props.get("view:sun_elevation") is not None
        else None,
        "bbox": feat.get("bbox"),
        "preview_url": proxied_preview,
        "external_preview_url": preview_href,
        "is_demo": False,
        "data_origin": "Actual ESA Copernicus Sentinel-2 Acquisition",
    }


def search_sentinel2_imagery(
    db: Session,
    sector_id: Optional[int],
    start_date: date,
    end_date: date,
    max_cloud_cover: float = 50.0,
    limit: int = 8,
) -> Dict[str, Any]:
    if start_date > end_date:
        raise ValueError("start_date must be earlier than or equal to end_date")

    sector: Optional[ForestSector] = None
    if sector_id is not None:
        sector = db.query(ForestSector).filter(ForestSector.id == sector_id).first()
        if not sector:
            raise LookupError(f"Forest sector id {sector_id} not found")
    else:
        sector = db.query(ForestSector).order_by(ForestSector.id.asc()).first()

    if not sector:
        raise LookupError("No forest monitoring sectors are configured in database")

    bbox = _sector_bbox(sector.latitude, sector.longitude)
    datetime_range = f"{start_date.isoformat()}T00:00:00Z/{end_date.isoformat()}T23:59:59Z"

    payload = {
        "collections": ["sentinel-2-l2a"],
        "bbox": bbox,
        "datetime": datetime_range,
        "limit": min(max(1, limit), 15),
        "query": {"eo:cloud_cover": {"lte": max_cloud_cover}},
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
    }

    providers = [
        ("Microsoft Planetary Computer (Sentinel-2 L2A)", PLANETARY_COMPUTER_STAC),
        ("Element84 Earth Search (Sentinel-2 L2A)", ELEMENT84_STAC),
    ]

    last_error = None
    for label, endpoint in providers:
        try:
            with httpx.Client(timeout=18.0) as client:
                resp = client.post(endpoint, json=payload)
                resp.raise_for_status()
                data = resp.json()
                features = data.get("features", [])
                scenes = [_normalize_stac_feature(f, label) for f in features]

                if not scenes:
                    return {
                        "status": "no_imagery_found",
                        "provider": label,
                        "is_demo": False,
                        "sector": {
                            "id": sector.id,
                            "code": sector.code,
                            "name": sector.name,
                            "latitude": sector.latitude,
                            "longitude": sector.longitude,
                            "bbox": bbox,
                        },
                        "date_range": {"start": start_date.isoformat(), "end": end_date.isoformat()},
                        "max_cloud_cover": max_cloud_cover,
                        "count": 0,
                        "scenes": [],
                        "message": (
                            f"No Sentinel-2 L2A scenes found for {sector.name} between {start_date} and {end_date} "
                            f"with cloud cover <= {max_cloud_cover}%. Try widening the date window or increasing max cloud cover."
                        ),
                    }

                return {
                    "status": "ok",
                    "provider": label,
                    "is_demo": False,
                    "sector": {
                        "id": sector.id,
                        "code": sector.code,
                        "name": sector.name,
                        "latitude": sector.latitude,
                        "longitude": sector.longitude,
                        "bbox": bbox,
                    },
                    "date_range": {"start": start_date.isoformat(), "end": end_date.isoformat()},
                    "max_cloud_cover": max_cloud_cover,
                    "count": len(scenes),
                    "scenes": scenes,
                    "message": (
                        f"Retrieved {len(scenes)} real Sentinel-2 L2A acquisition(s) for {sector.name}. "
                        "Imagery reflects periodic orbital passes, not continuous video."
                    ),
                }
        except Exception as exc:
            last_error = str(exc)

    return {
        "status": "external_service_unavailable",
        "provider": "Sentinel-2 STAC Services",
        "is_demo": False,
        "sector": {
            "id": sector.id,
            "code": sector.code,
            "name": sector.name,
            "latitude": sector.latitude,
            "longitude": sector.longitude,
            "bbox": bbox,
        },
        "date_range": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "max_cloud_cover": max_cloud_cover,
        "count": 0,
        "scenes": [],
        "message": (
            f"Unable to reach external Sentinel-2 STAC services ({last_error}). "
            "No fabricated satellite imagery was generated."
        ),
    }


def _parse_iso_dt(dt_str: Optional[str]) -> datetime:
    if not dt_str:
        return datetime.now(timezone.utc)
    try:
        return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)


def sync_sentinel2_observations(db: Session) -> Dict[str, Any]:
    """
    Phase 4 & 5 & 6:
    Automatically check newly available Sentinel-2 imagery across all configured sectors,
    persist SatelliteObservation metadata without duplicates, update sector pass timestamps,
    and run satellite comparison checks for deforestation & landslide pipelines.
    """
    started_at = datetime.now(timezone.utc)
    sectors = db.query(ForestSector).all()
    today = started_at.date()
    start_day = today - timedelta(days=30)

    total_fetched = 0
    new_observations = 0
    duplicates = 0
    comparisons_queued = 0
    errors: List[str] = []

    for sec in sectors:
        res = search_sentinel2_imagery(
            db=db,
            sector_id=sec.id,
            start_date=start_day,
            end_date=today,
            max_cloud_cover=65.0,
            limit=5,
        )
        if res.get("status") == "external_service_unavailable":
            errors.append(f"{sec.code}: {res.get('message')}")
            continue

        scenes = res.get("scenes", [])
        total_fetched += len(scenes)

        for sc in scenes:
            scene_id = sc.get("scene_id")
            if not scene_id:
                continue
            existing = db.query(SatelliteObservation).filter(SatelliteObservation.scene_id == scene_id).first()
            if existing:
                duplicates += 1
                continue

            cloud = sc.get("cloud_cover_pct")
            obs = SatelliteObservation(
                sector_id=sec.id,
                scene_id=scene_id,
                acquisition_date=_parse_iso_dt(sc.get("acquisition_date")),
                source=sc.get("source", "Sentinel-2 L2A"),
                platform=sc.get("platform", "sentinel-2"),
                resolution=sc.get("resolution", "10m"),
                cloud_cover_pct=cloud,
                mgrs_tile=sc.get("mgrs_tile"),
                bbox_json=json.dumps(sc.get("bbox") or []),
                preview_url=sc.get("preview_url"),
                status="cloud_obscured" if (cloud is not None and cloud > 40.0) else "indexed",
            )
            db.add(obs)
            new_observations += 1

        if scenes:
            latest = scenes[0]
            sec.last_satellite_source = latest.get("platform", "Sentinel-2 L2A").upper()
            sec.last_satellite_pass = _parse_iso_dt(latest.get("acquisition_date"))
            sec.next_expected_pass = sec.last_satellite_pass + timedelta(days=5)
            if latest.get("cloud_cover_pct") is not None:
                sec.cloud_cover_pct = latest["cloud_cover_pct"]
                sec.imagery_status = "Cloud Obscured" if latest["cloud_cover_pct"] > 40.0 else "Available"
        db.commit()

        # Phase 5 & 6: Compare latest two clear acquisitions for deforestation & landslide
        clear_obs = (
            db.query(SatelliteObservation)
            .filter(
                SatelliteObservation.sector_id == sec.id,
                SatelliteObservation.status == "indexed",
            )
            .order_by(SatelliteObservation.acquisition_date.desc())
            .limit(2)
            .all()
        )
        if len(clear_obs) >= 2:
            current_obs, baseline_obs = clear_obs[0], clear_obs[1]
            for task_name, reg_key in [("deforestation", "DEFORESTATION"), ("landslide", "LANDSLIDE")]:
                already = (
                    db.query(SatelliteComparison)
                    .filter(
                        SatelliteComparison.sector_id == sec.id,
                        SatelliteComparison.baseline_scene_id == baseline_obs.scene_id,
                        SatelliteComparison.current_scene_id == current_obs.scene_id,
                        SatelliteComparison.analysis_task == task_name,
                    )
                    .first()
                )
                if already:
                    continue

                detector = MODEL_REGISTRY[reg_key]
                configured = detector.is_configured()
                comp = SatelliteComparison(
                    sector_id=sec.id,
                    baseline_scene_id=baseline_obs.scene_id,
                    current_scene_id=current_obs.scene_id,
                    baseline_date=baseline_obs.acquisition_date,
                    current_date=current_obs.acquisition_date,
                    analysis_task=task_name,
                    method=detector.model_name,
                    model_configured=configured,
                    change_score=None,
                    status="weights_ready_pending_inference" if configured else "awaiting_trained_model",
                    summary=(
                        f"Paired {baseline_obs.scene_id} vs {current_obs.scene_id}. "
                        + (
                            "Trained model weights detected."
                            if configured
                            else f"{detector.model_name} weights ({detector.weights_filename}) are not configured yet; no fabricated change detection or confidence generated."
                        )
                    ),
                )
                db.add(comp)
                comparisons_queued += 1
            db.commit()

    completed_at = datetime.now(timezone.utc)
    status = "failed" if errors and new_observations == 0 and total_fetched == 0 else "success"
    msg = (
        f"Checked {len(sectors)} sector(s): {total_fetched} Sentinel-2 scenes inspected, "
        f"{new_observations} new observations saved, {duplicates} skipped, {comparisons_queued} comparison pairs logged."
    )
    if errors:
        msg += f" Warnings: {'; '.join(errors[:2])}"

    log = SyncLog(
        job_name="sentinel2_sync",
        status=status,
        records_fetched=total_fetched,
        new_incidents_created=0,
        duplicates_skipped=duplicates,
        message=msg,
        started_at=started_at,
        completed_at=completed_at,
    )
    db.add(log)
    db.commit()

    return {
        "status": status,
        "records_fetched": total_fetched,
        "new_observations": new_observations,
        "duplicates_skipped": duplicates,
        "comparisons_logged": comparisons_queued,
        "message": msg,
        "completed_at": completed_at.isoformat(),
    }
