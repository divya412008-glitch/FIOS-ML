import io
import json
import math
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import cv2
import httpx
import numpy as np
from sqlalchemy.orm import Session

from app.core.config import UPLOADS_DIR
from app.ml.registry import MODEL_REGISTRY
from app.models.entities import (
    Alert,
    ForestSector,
    Incident,
    IncidentHistory,
    SatelliteComparison,
    User,
)
from app.services.deforestation_service import (
    PC_DATA_BBOX_URL,
    PLANETARY_COMPUTER_STAC,
    _aoi_bbox,
    _download_aoi_tci_and_ndvi,
    _fetch_scenes_by_ids,
    _fetch_sector_stac_scenes,
    _parse_dt,
)

LANDSLIDE_DIR = UPLOADS_DIR / "landslide_sentinel"
LANDSLIDE_DIR.mkdir(parents=True, exist_ok=True)


def _fetch_swir_bsi(
    client: httpx.Client,
    scene_id: str,
    bbox_str: str,
    size: int = 512,
) -> Tuple[np.ndarray, np.ndarray]:
    url = (
        f"{PC_DATA_BBOX_URL}/{bbox_str}/{size}x{size}.npy"
        f"?collection=sentinel-2-l2a&item={scene_id}&assets=B11&assets=B08&expression=(B11_b1-B08_b1)/(B11_b1%2BB08_b1)"
    )
    resp = client.get(url)
    resp.raise_for_status()
    arr = np.load(io.BytesIO(resp.content))
    return arr[0].astype(np.float32), arr[1] > 0


def _fetch_dem_and_slope(
    bbox: List[float],
    size: int = 512,
) -> Dict[str, Any]:
    """Retrieve Copernicus GLO-30 DEM from Planetary Computer and compute slope in degrees."""
    bbox_str = f"{bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]}"
    try:
        last_exc: Optional[Exception] = None
        dem_id: Optional[str] = None
        elev: Optional[np.ndarray] = None
        for attempt in range(2):
            try:
                with httpx.Client(timeout=25.0, follow_redirects=True) as client:
                    stac_resp = client.post(
                        PLANETARY_COMPUTER_STAC,
                        json={"collections": ["cop-dem-glo-30"], "bbox": bbox, "limit": 2},
                    )
                    stac_resp.raise_for_status()
                    feats = stac_resp.json().get("features", [])
                    if not feats:
                        return {"available": False, "source": "Copernicus GLO-30 DEM", "message": "No DEM tile found for sector bounding box."}

                    dem_id = feats[0]["id"]
                    npy_resp = client.get(
                        f"{PC_DATA_BBOX_URL}/{bbox_str}/{size}x{size}.npy?collection=cop-dem-glo-30&item={dem_id}&assets=data"
                    )
                    npy_resp.raise_for_status()
                    raw = np.load(io.BytesIO(npy_resp.content))
                    elev = raw[0].astype(np.float32)
                break
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt == 1:
                    raise
        if elev is None or dem_id is None:
            raise RuntimeError(str(last_exc or "DEM response empty"))

        center_lat = (bbox[1] + bbox[3]) / 2.0
        dx_m = max(1.0, (bbox[2] - bbox[0]) * 111320.0 * math.cos(math.radians(center_lat)) / size)
        dy_m = max(1.0, (bbox[3] - bbox[1]) * 110540.0 / size)
        dz_dy, dz_dx = np.gradient(elev, dy_m, dx_m)
        slope_deg = np.degrees(np.arctan(np.hypot(dz_dx, dz_dy)))

        return {
            "available": True,
            "source": "ESA Copernicus GLO-30 DEM (30m, Planetary Computer)",
            "dem_tile_id": dem_id,
            "elev_min_m": round(float(np.nanmin(elev)), 1),
            "elev_max_m": round(float(np.nanmax(elev)), 1),
            "mean_slope_deg": round(float(np.nanmean(slope_deg)), 2),
            "max_slope_deg": round(float(np.nanmax(slope_deg)), 2),
            "slope_grid": slope_deg,
        }
    except Exception as exc:
        return {
            "available": False,
            "source": "Copernicus GLO-30 DEM",
            "message": f"DEM unavailable ({exc})",
        }


def _fetch_genuine_rainfall(
    latitude: float,
    longitude: float,
    start_date: date,
    end_date: date,
) -> Dict[str, Any]:
    """Fetch genuine historical daily precipitation from Open-Meteo ERA5 Archive."""
    # Archive API may lag by ~2 days for the very latest day; clamp end_date safely if needed
    today = datetime.now(timezone.utc).date()
    query_end = min(end_date, today - timedelta(days=2))
    query_start = min(start_date, query_end)

    url = (
        f"https://archive-api.open-meteo.com/v1/archive"
        f"?latitude={latitude}&longitude={longitude}"
        f"&start_date={query_start.isoformat()}&end_date={query_end.isoformat()}"
        f"&daily=precipitation_sum&timezone=UTC"
    )
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(url)
            resp.raise_for_status()
            data = resp.json()
            daily = data.get("daily", {}) or {}
            times = daily.get("time", []) or []
            precip = daily.get("precipitation_sum", []) or []
            pairs = [
                {"date": t, "mm": round(float(p), 2)}
                for t, p in zip(times, precip)
                if p is not None
            ]
            if not pairs:
                return {
                    "available": False,
                    "source": "Open-Meteo ERA5 Historical Weather Archive",
                    "period": f"{query_start.isoformat()} to {query_end.isoformat()}",
                    "message": "No precipitation records returned for the selected period.",
                }

            total_mm = round(sum(p["mm"] for p in pairs), 1)
            peak = max(pairs, key=lambda x: x["mm"])
            rainy_days = sum(1 for p in pairs if p["mm"] >= 2.5)
            return {
                "available": True,
                "source": "Open-Meteo ERA5 Historical Weather Archive",
                "period": f"{query_start.isoformat()} to {query_end.isoformat()}",
                "total_rainfall_mm": total_mm,
                "max_daily_rainfall_mm": peak["mm"],
                "peak_rain_date": peak["date"],
                "rainy_days": rainy_days,
                "days_observed": len(pairs),
            }
    except Exception as exc:
        return {
            "available": False,
            "source": "Open-Meteo ERA5 Historical Weather Archive",
            "period": f"{query_start.isoformat()} to {query_end.isoformat()}",
            "message": f"Rainfall source unavailable ({exc})",
        }


def run_sentinel2_landslide_screening(
    db: Session,
    current_user: User,
    sector_id: int,
    baseline_scene_id: Optional[str] = None,
    current_scene_id: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    max_cloud_cover: float = 35.0,
    min_slope_deg: float = 15.0,
    create_incident_for_review: bool = False,
) -> Dict[str, Any]:
    sector = db.query(ForestSector).filter(ForestSector.id == sector_id).first()
    if not sector:
        raise LookupError(f"Forest sector {sector_id} not found")

    bbox = _aoi_bbox(sector.latitude, sector.longitude)
    bbox_str = f"{bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]}"
    end_d = end_date or datetime.now(timezone.utc).date()
    start_d = start_date or (end_d - timedelta(days=90))

    if baseline_scene_id and current_scene_id:
        if baseline_scene_id == current_scene_id:
            raise ValueError("Baseline and Follow-Up scenes must be from two different dates.")
        found = _fetch_scenes_by_ids([baseline_scene_id, current_scene_id])
        if baseline_scene_id not in found or current_scene_id not in found:
            raise LookupError("One or both selected Sentinel-2 scenes could not be retrieved from STAC.")
        base_feat = found[baseline_scene_id]
        curr_feat = found[current_scene_id]
    else:
        feats = _fetch_sector_stac_scenes(bbox, start_d, end_d, max_cloud_cover, limit=15)
        if len(feats) < 2:
            raise ValueError(
                f"Fewer than 2 clear Sentinel-2 L2A passes found for {sector.name} "
                f"with cloud cover <= {max_cloud_cover}%. Try widening dates or increasing max cloud cover."
            )
        curr_feat = feats[0]
        curr_day = (curr_feat["properties"]["datetime"] or "")[:10]
        base_feat = next(
            (c for c in feats[1:] if (c["properties"]["datetime"] or "")[:10] != curr_day),
            None,
        )
        if base_feat is None:
            raise ValueError("Only one distinct Sentinel-2 acquisition date available in the selected range.")

    dt_base = _parse_dt(base_feat["properties"]["datetime"])
    dt_curr = _parse_dt(curr_feat["properties"]["datetime"])
    if dt_base > dt_curr:
        base_feat, curr_feat = curr_feat, base_feat
        dt_base, dt_curr = dt_curr, dt_base

    if dt_base.date() == dt_curr.date():
        raise ValueError("Baseline and Follow-Up scenes were captured on the same date; pick two different dates.")

    base_id = base_feat["id"]
    curr_id = curr_feat["id"]
    base_cloud = round(float(base_feat["properties"].get("eo:cloud_cover", 0.0)), 2)
    curr_cloud = round(float(curr_feat["properties"].get("eo:cloud_cover", 0.0)), 2)

    with httpx.Client(timeout=40.0, follow_redirects=True) as client:
        base_tci, ndvi_before, mask_before = _download_aoi_tci_and_ndvi(client, base_id, bbox_str)
        curr_tci, ndvi_after, mask_after = _download_aoi_tci_and_ndvi(client, curr_id, bbox_str)
        bsi_before, bsi_mask1 = _fetch_swir_bsi(client, base_id, bbox_str)
        bsi_after, bsi_mask2 = _fetch_swir_bsi(client, curr_id, bbox_str)

    valid = (
        mask_before
        & mask_after
        & bsi_mask1
        & bsi_mask2
        & np.isfinite(ndvi_before)
        & np.isfinite(ndvi_after)
        & np.isfinite(bsi_before)
        & np.isfinite(bsi_after)
    )
    valid_pct = float(np.mean(valid) * 100.0)
    if valid_pct < 50.0:
        raise ValueError(
            f"Only {valid_pct:.1f}% overlapping valid pixels across these two Sentinel-2 scenes. Please select another pair."
        )

    dem_info = _fetch_dem_and_slope(bbox, size=512)
    rainfall_info = _fetch_genuine_rainfall(sector.latitude, sector.longitude, dt_base.date(), dt_curr.date())

    ndvi_drop = ndvi_before - ndvi_after
    bsi_increase = bsi_after - bsi_before

    if dem_info.get("available"):
        slope_grid = dem_info["slope_grid"]
        steep_mask = slope_grid >= float(min_slope_deg)
        steep_area_pct = round(float(np.mean(steep_mask[valid]) * 100.0), 2)
    else:
        slope_grid = None
        steep_mask = np.ones_like(valid, dtype=bool)
        steep_area_pct = None

    raw_scar = valid & (ndvi_before >= 0.25) & (ndvi_drop >= 0.15) & (bsi_increase >= 0.06) & steep_mask
    scar_u8 = (raw_scar.astype(np.uint8)) * 255
    scar_u8 = cv2.morphologyEx(scar_u8, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    valid_count = int(np.count_nonzero(valid))
    scar_count = int(np.count_nonzero(scar_u8))
    scar_pct = round((scar_count / max(1, valid_count)) * 100.0, 2)
    mean_before = round(float(np.mean(ndvi_before[valid])), 3)
    mean_after = round(float(np.mean(ndvi_after[valid])), 3)
    mean_bsi_delta = round(float(np.mean(bsi_increase[valid])), 3)

    # Visualization 1: Overlay suspicious steep bare-soil patches onto Current TCI
    overlay = curr_tci.copy()
    tint = overlay.copy()
    tint[scar_u8 > 0] = (50, 115, 225)
    overlay = cv2.addWeighted(overlay, 0.62, tint, 0.38, 0)
    contours, _ = cv2.findContours(scar_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    patches = 0
    for cnt in contours:
        if cv2.contourArea(cnt) < 25:
            continue
        patches += 1
        x, y, w, h = cv2.boundingRect(cnt)
        cv2.rectangle(overlay, (x, y), (x + w, y + h), (40, 145, 245), 2)

    # Visualization 2: DEM Slope & Suspected Scar Map (Sage=gentle, Brown=steep, Terracotta=scar)
    slope_vis = np.full((512, 512, 3), (213, 233, 220), dtype=np.uint8)  # pastel green
    if slope_grid is not None:
        moderate = slope_grid >= 10.0
        steep = slope_grid >= float(min_slope_deg)
        very_steep = slope_grid >= 28.0
        slope_vis[moderate] = (154, 190, 167)  # sage green
        slope_vis[steep] = (120, 145, 165)     # earth tone
        slope_vis[very_steep] = (69, 91, 121)  # earth brown
    slope_vis[scar_u8 > 0] = (55, 85, 225)

    uid = uuid.uuid4().hex[:10]
    base_fname = f"{uid}_ls_base.png"
    curr_fname = f"{uid}_ls_curr.png"
    ov_fname = f"{uid}_ls_overlay.png"
    sl_fname = f"{uid}_ls_slope.png"

    cv2.imwrite(str(LANDSLIDE_DIR / base_fname), base_tci)
    cv2.imwrite(str(LANDSLIDE_DIR / curr_fname), curr_tci)
    cv2.imwrite(str(LANDSLIDE_DIR / ov_fname), overlay)
    cv2.imwrite(str(LANDSLIDE_DIR / sl_fname), slope_vis)

    base_url = f"/uploads/landslide_sentinel/{base_fname}"
    curr_url = f"/uploads/landslide_sentinel/{curr_fname}"
    ov_url = f"/uploads/landslide_sentinel/{ov_fname}"
    sl_url = f"/uploads/landslide_sentinel/{sl_fname}"

    dl_detector = MODEL_REGISTRY["LANDSLIDE"]
    dl_configured = dl_detector.is_configured()

    extra_meta = {
        "coordinates": {"latitude": sector.latitude, "longitude": sector.longitude},
        "min_slope_threshold_deg": min_slope_deg,
        "mean_swir_bsi_delta": mean_bsi_delta,
        "steep_area_pct": steep_area_pct,
        "valid_overlap_pct": round(valid_pct, 1),
        "dem": {k: v for k, v in dem_info.items() if k != "slope_grid"},
        "rainfall": rainfall_info,
    }

    summary = (
        f"Suspicious bare-soil & slope surface change across {scar_pct}% of valid sector area "
        f"({patches} candidate patch(es); NDVI {mean_before}→{mean_after}, SWIR bare-soil delta {mean_bsi_delta:+.3f}). "
        + (
            f"Copernicus DEM slope mean {dem_info['mean_slope_deg']}° (max {dem_info['max_slope_deg']}°). "
            if dem_info.get("available")
            else "DEM slope unavailable. "
        )
        + (
            f"Open-Meteo rainfall: {rainfall_info['total_rainfall_mm']} mm over {rainfall_info['period']}. "
            if rainfall_info.get("available")
            else "Rainfall data unavailable. "
        )
        + "Image differences alone do NOT confirm a landslide — officer verification required."
    )

    incident_id: Optional[int] = None
    if create_incident_for_review:
        sev = "high" if scar_pct >= 3.0 else "medium" if scar_pct >= 0.5 else "low"
        inc = Incident(
            incident_code=f"LND-{datetime.now(timezone.utc).strftime('%y%m%d')}-{uuid.uuid4().hex[:4].upper()}",
            title=f"Potential Landslide Screening (Sentinel-2 + DEM) in {sector.name}",
            category="landslide",
            severity=sev,
            status="pending",
            data_source="sentinel2_dem_screening",
            analysis_method="sentinel2_ndvi_swir_cop_dem_slope",
            is_demo=False,
            confidence=None,
            latitude=sector.latitude,
            longitude=sector.longitude,
            location_name=sector.name,
            sector_id=sector.id,
            detected_at=dt_curr,
            image_url=curr_url,
            annotated_image_url=ov_url,
            secondary_image_url=base_url,
            description=summary,
            ai_summary=summary,
            metadata_json=json.dumps(extra_meta),
        )
        db.add(inc)
        db.commit()
        db.refresh(inc)
        incident_id = inc.id

        db.add(
            IncidentHistory(
                incident_id=inc.id,
                updated_by=current_user.id,
                actor_name=f"{current_user.full_name} ({current_user.badge_id})",
                previous_status=None,
                new_status="pending",
                remarks=f"Potential landslide screening queued ({scar_pct}% steep bare-soil change).",
            )
        )
        db.add(
            Alert(
                incident_id=inc.id,
                message=f"Potential Landslide Screening ({scar_pct}% slope change) in {sector.name} — Officer Verification Required",
                priority=sev.upper(),
                is_read=False,
            )
        )
        db.commit()

    comp = SatelliteComparison(
        sector_id=sector.id,
        baseline_scene_id=base_id,
        current_scene_id=curr_id,
        baseline_date=dt_base,
        current_date=dt_curr,
        baseline_cloud_pct=base_cloud,
        current_cloud_pct=curr_cloud,
        source_provider="ESA Sentinel-2 L2A + Copernicus GLO-30 DEM + Open-Meteo ERA5",
        bbox_json=json.dumps(bbox),
        baseline_image_url=base_url,
        current_image_url=curr_url,
        overlay_image_url=ov_url,
        heatmap_image_url=sl_url,
        mean_ndvi_before=mean_before,
        mean_ndvi_after=mean_after,
        vegetation_loss_pct=scar_pct,
        loss_patches=patches,
        analysis_task="landslide",
        method="Sentinel-2 NDVI + SWIR Bare-Soil + Copernicus DEM Slope Screening",
        model_configured=dl_configured,
        change_score=scar_pct,
        status="completed_screening_pending_review",
        review_status="pending_review",
        extra_metadata_json=json.dumps(extra_meta),
        summary=summary,
        incident_id=incident_id,
    )
    db.add(comp)
    db.commit()
    db.refresh(comp)

    return {
        "comparison": comp,
        "sector": {
            "id": sector.id,
            "code": sector.code,
            "name": sector.name,
            "division": sector.division,
            "latitude": sector.latitude,
            "longitude": sector.longitude,
            "bbox": bbox,
        },
        "dem": extra_meta["dem"],
        "rainfall": rainfall_info,
        "algorithm": (
            f"Bi-temporal Sentinel-2 NDVI drop >= 0.15 AND SWIR bare-soil (B11-B08)/(B11+B08) rise >= 0.06 "
            f"intersected with Copernicus GLO-30 DEM slope >= {min_slope_deg}°."
        ),
        "is_trained_dl_model": False,
        "model_notice": (
            "This Sentinel-2 + DEM screening uses deterministic NDVI/SWIR + slope + rainfall thresholds "
            "(14-channel LandslideUNet runs via /api/satellite/landslide/predict-patch on 14-band patches). "
            "Image differences combined with slope and rainfall screening do NOT confirm a landslide on their own; "
            "ground verification by forest/engineering staff is required."
        ),
    }


def review_landslide_comparison(
    db: Session,
    current_user: User,
    comparison_id: int,
    review_status: str,
    review_notes: str,
) -> SatelliteComparison:
    comp = db.query(SatelliteComparison).filter(SatelliteComparison.id == comparison_id).first()
    if not comp:
        raise LookupError(f"Comparison {comparison_id} not found")

    comp.review_status = review_status
    comp.reviewed_by_id = current_user.id
    comp.reviewed_by_name = f"{current_user.full_name} ({current_user.badge_id})"
    comp.review_notes = review_notes
    comp.reviewed_at = datetime.now(timezone.utc)

    status_map = {
        "potential_landslide_verified": "verified",
        "responding": "responding",
        "escalated_field_check": "responding",
        "false_positive": "rejected",
        "pending_review": "pending",
    }
    target_inc_status = status_map.get(review_status, "pending")

    if comp.incident_id:
        inc = db.query(Incident).filter(Incident.id == comp.incident_id).first()
        if inc:
            prev = inc.status
            inc.status = target_inc_status
            inc.verification_notes = review_notes or f"Landslide comparison marked {review_status}."
            inc.verified_by_id = current_user.id
            inc.verified_at = datetime.now(timezone.utc)
            db.add(
                IncidentHistory(
                    incident_id=inc.id,
                    updated_by=current_user.id,
                    actor_name=comp.reviewed_by_name,
                    previous_status=prev,
                    new_status=target_inc_status,
                    remarks=inc.verification_notes,
                )
            )
    elif review_status != "pending_review":
        sector = db.query(ForestSector).filter(ForestSector.id == comp.sector_id).first()
        sev = "high" if (comp.vegetation_loss_pct or 0) >= 3.0 else "medium"
        inc = Incident(
            incident_code=f"LND-{datetime.now(timezone.utc).strftime('%y%m%d')}-{uuid.uuid4().hex[:4].upper()}",
            title=f"Landslide Screening Observation in {sector.name if sector else 'Sector'}",
            category="landslide",
            severity=sev,
            status=target_inc_status,
            data_source="sentinel2_dem_screening",
            analysis_method="sentinel2_ndvi_swir_cop_dem_slope",
            is_demo=False,
            confidence=None,
            latitude=sector.latitude if sector else 11.12,
            longitude=sector.longitude if sector else 76.44,
            location_name=sector.name if sector else "Monitored Sector",
            sector_id=comp.sector_id,
            detected_at=comp.current_date,
            image_url=comp.current_image_url,
            annotated_image_url=comp.overlay_image_url,
            secondary_image_url=comp.baseline_image_url,
            description=comp.summary,
            ai_summary=comp.summary,
            metadata_json=comp.extra_metadata_json or "{}",
            verified_by_id=current_user.id,
            verified_at=datetime.now(timezone.utc),
            verification_notes=review_notes or f"Officer marked landslide screening as {review_status}.",
        )
        db.add(inc)
        db.commit()
        db.refresh(inc)
        comp.incident_id = inc.id
        db.add(
            IncidentHistory(
                incident_id=inc.id,
                updated_by=current_user.id,
                actor_name=comp.reviewed_by_name,
                previous_status=None,
                new_status=target_inc_status,
                remarks=inc.verification_notes,
            )
        )
        db.add(
            Alert(
                incident_id=inc.id,
                message=f"Landslide Observation ({target_inc_status.upper()}) in {sector.name if sector else 'Sector'}",
                priority=sev.upper(),
                is_read=False,
            )
        )

    db.commit()
    db.refresh(comp)
    return comp
