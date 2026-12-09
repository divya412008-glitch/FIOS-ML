import io
import json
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

PLANETARY_COMPUTER_STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
PC_DATA_BBOX_URL = "https://planetarycomputer.microsoft.com/api/data/v1/item/bbox"

DEFOREST_DIR = UPLOADS_DIR / "deforestation_sentinel"
DEFOREST_DIR.mkdir(parents=True, exist_ok=True)


def _aoi_bbox(lat: float, lng: float, half_deg: float = 0.045) -> List[float]:
    return [
        round(max(-180.0, lng - half_deg), 4),
        round(max(-90.0, lat - half_deg), 4),
        round(min(180.0, lng + half_deg), 4),
        round(min(90.0, lat + half_deg), 4),
    ]


def _parse_dt(dt_str: str) -> datetime:
    return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))


def _fetch_sector_stac_scenes(
    bbox: List[float],
    start_date: date,
    end_date: date,
    max_cloud_cover: float,
    limit: int = 15,
) -> List[Dict[str, Any]]:
    payload = {
        "collections": ["sentinel-2-l2a"],
        "bbox": bbox,
        "datetime": f"{start_date.isoformat()}T00:00:00Z/{end_date.isoformat()}T23:59:59Z",
        "limit": limit,
        "query": {"eo:cloud_cover": {"lte": max_cloud_cover}},
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
    }
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(PLANETARY_COMPUTER_STAC, json=payload)
        resp.raise_for_status()
        return resp.json().get("features", [])


def _fetch_scenes_by_ids(scene_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    payload = {"collections": ["sentinel-2-l2a"], "ids": scene_ids, "limit": len(scene_ids)}
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(PLANETARY_COMPUTER_STAC, json=payload)
        resp.raise_for_status()
        feats = resp.json().get("features", [])
        return {f["id"]: f for f in feats}


def list_deforestation_candidates(
    db: Session,
    sector_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    max_cloud_cover: float = 30.0,
) -> Dict[str, Any]:
    sector = db.query(ForestSector).filter(ForestSector.id == sector_id).first()
    if not sector:
        raise LookupError(f"Forest sector {sector_id} not found")

    end_d = end_date or datetime.now(timezone.utc).date()
    start_d = start_date or (end_d - timedelta(days=90))
    if start_d > end_d:
        raise ValueError("start_date must be <= end_date")

    bbox = _aoi_bbox(sector.latitude, sector.longitude)
    try:
        feats = _fetch_sector_stac_scenes(bbox, start_d, end_d, max_cloud_cover, limit=15)
    except Exception as exc:
        raise RuntimeError(f"Sentinel-2 STAC query failed: {exc}") from exc

    scenes = []
    for f in feats:
        props = f.get("properties", {}) or {}
        scenes.append(
            {
                "scene_id": f["id"],
                "acquisition_date": props.get("datetime"),
                "acq_day": (props.get("datetime") or "")[:10],
                "cloud_cover_pct": round(float(props.get("eo:cloud_cover", 0.0)), 2),
                "platform": props.get("platform", "sentinel-2"),
                "mgrs_tile": props.get("s2:mgrs_tile"),
            }
        )

    return {
        "sector": {
            "id": sector.id,
            "code": sector.code,
            "name": sector.name,
            "division": sector.division,
            "bbox": bbox,
        },
        "date_range": {"start": start_d.isoformat(), "end": end_d.isoformat()},
        "max_cloud_cover": max_cloud_cover,
        "count": len(scenes),
        "scenes": scenes,
    }


def _download_aoi_tci_and_ndvi(
    client: httpx.Client,
    scene_id: str,
    bbox_str: str,
    size: int = 512,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    tci_url = (
        f"{PC_DATA_BBOX_URL}/{bbox_str}/{size}x{size}.png"
        f"?collection=sentinel-2-l2a&item={scene_id}&assets=visual&asset_bidx=visual%7C1,2,3"
    )
    ndvi_url = (
        f"{PC_DATA_BBOX_URL}/{bbox_str}/{size}x{size}.npy"
        f"?collection=sentinel-2-l2a&item={scene_id}&assets=B08&assets=B04&expression=(B08_b1-B04_b1)/(B08_b1%2BB04_b1)"
    )

    tci_resp = client.get(tci_url)
    tci_resp.raise_for_status()
    tci_arr = np.frombuffer(tci_resp.content, dtype=np.uint8)
    tci_bgr = cv2.imdecode(tci_arr, cv2.IMREAD_COLOR)
    if tci_bgr is None:
        raise ValueError(f"Failed to decode True-Color PNG for {scene_id}")

    ndvi_resp = client.get(ndvi_url)
    ndvi_resp.raise_for_status()
    raw_npy = np.load(io.BytesIO(ndvi_resp.content))
    if raw_npy.ndim != 3 or raw_npy.shape[0] < 2:
        raise ValueError(f"Unexpected NDVI array shape {raw_npy.shape} for {scene_id}")

    ndvi = raw_npy[0].astype(np.float32)
    valid_mask = raw_npy[1] > 0
    return tci_bgr, ndvi, valid_mask


def run_sentinel2_deforestation_comparison(
    db: Session,
    current_user: User,
    sector_id: int,
    baseline_scene_id: Optional[str] = None,
    current_scene_id: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    max_cloud_cover: float = 30.0,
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
            raise LookupError("One or both selected Sentinel-2 scene IDs could not be retrieved from STAC.")
        base_feat = found[baseline_scene_id]
        curr_feat = found[current_scene_id]
    else:
        feats = _fetch_sector_stac_scenes(bbox, start_d, end_d, max_cloud_cover, limit=15)
        if len(feats) < 2:
            raise ValueError(
                f"Fewer than 2 clear Sentinel-2 L2A acquisitions found for {sector.name} "
                f"between {start_d} and {end_d} with cloud cover <= {max_cloud_cover}%. "
                "Try widening the date range or increasing max cloud cover."
            )
        curr_feat = feats[0]
        curr_day = (curr_feat["properties"]["datetime"] or "")[:10]
        base_feat = None
        for cand in feats[1:]:
            cand_day = (cand["properties"]["datetime"] or "")[:10]
            if cand_day != curr_day:
                base_feat = cand
                break
        if base_feat is None:
            raise ValueError(
                f"Only one distinct acquisition date found for {sector.name} in the selected filter window. "
                "Widen the date range to retrieve two different dates."
            )

    # Ensure chronological order (baseline <= current)
    dt_base = _parse_dt(base_feat["properties"]["datetime"])
    dt_curr = _parse_dt(curr_feat["properties"]["datetime"])
    if dt_base > dt_curr:
        base_feat, curr_feat = curr_feat, base_feat
        dt_base, dt_curr = dt_curr, dt_base

    if dt_base.date() == dt_curr.date():
        raise ValueError("Selected baseline and current scenes were captured on the same date; select two different dates.")

    base_id = base_feat["id"]
    curr_id = curr_feat["id"]
    base_cloud = round(float(base_feat["properties"].get("eo:cloud_cover", 0.0)), 2)
    curr_cloud = round(float(curr_feat["properties"].get("eo:cloud_cover", 0.0)), 2)

    with httpx.Client(timeout=35.0, follow_redirects=True) as client:
        base_tci, ndvi_before, mask_before = _download_aoi_tci_and_ndvi(client, base_id, bbox_str)
        curr_tci, ndvi_after, mask_after = _download_aoi_tci_and_ndvi(client, curr_id, bbox_str)

    valid = mask_before & mask_after & np.isfinite(ndvi_before) & np.isfinite(ndvi_after)
    valid_pct = float(np.mean(valid) * 100.0)
    if valid_pct < 50.0:
        raise ValueError(
            f"Only {valid_pct:.1f}% overlapping valid Sentinel-2 pixels cover {sector.name} across these two passes "
            "(one scene is likely on a partial swath edge). Please choose another acquisition date."
        )

    # Compute bi-temporal NDVI difference (B08/B04)
    ndvi_drop = ndvi_before - ndvi_after
    raw_loss = valid & (ndvi_before >= 0.30) & (ndvi_drop >= 0.18)
    loss_u8 = (raw_loss.astype(np.uint8)) * 255
    kernel = np.ones((3, 3), np.uint8)
    loss_u8 = cv2.morphologyEx(loss_u8, cv2.MORPH_OPEN, kernel)

    valid_count = int(np.count_nonzero(valid))
    loss_count = int(np.count_nonzero(loss_u8))
    veg_loss_pct = round((loss_count / max(1, valid_count)) * 100.0, 2)
    mean_before = round(float(np.mean(ndvi_before[valid])), 3)
    mean_after = round(float(np.mean(ndvi_after[valid])), 3)

    # Overlay visualization on current True-Color image
    overlay = curr_tci.copy()
    tint = overlay.copy()
    tint[loss_u8 > 0] = (55, 70, 215)
    overlay = cv2.addWeighted(overlay, 0.62, tint, 0.38, 0)

    contours, _ = cv2.findContours(loss_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    patches = 0
    for cnt in contours:
        if cv2.contourArea(cnt) < 25:
            continue
        patches += 1
        x, y, w, h = cv2.boundingRect(cnt)
        cv2.rectangle(overlay, (x, y), (x + w, y + h), (45, 75, 235), 2)

    # Clean NDVI change heatmap (Green = stable/gain, Cream = neutral, Terracotta/Brown = loss)
    heatmap = np.full((512, 512, 3), (236, 245, 247), dtype=np.uint8)
    stable_gain = valid & (ndvi_drop <= -0.05)
    moderate_drop = valid & (ndvi_drop >= 0.08) & (ndvi_drop < 0.18)
    severe_drop = loss_u8 > 0
    heatmap[stable_gain] = (95, 145, 85)
    heatmap[moderate_drop] = (145, 185, 225)
    heatmap[severe_drop] = (55, 75, 205)

    uid = uuid.uuid4().hex[:10]
    base_fname = f"{uid}_baseline.png"
    curr_fname = f"{uid}_current.png"
    ov_fname = f"{uid}_overlay.png"
    hm_fname = f"{uid}_heatmap.png"

    cv2.imwrite(str(DEFOREST_DIR / base_fname), base_tci)
    cv2.imwrite(str(DEFOREST_DIR / curr_fname), curr_tci)
    cv2.imwrite(str(DEFOREST_DIR / ov_fname), overlay)
    cv2.imwrite(str(DEFOREST_DIR / hm_fname), heatmap)

    base_url = f"/uploads/deforestation_sentinel/{base_fname}"
    curr_url = f"/uploads/deforestation_sentinel/{curr_fname}"
    ov_url = f"/uploads/deforestation_sentinel/{ov_fname}"
    hm_url = f"/uploads/deforestation_sentinel/{hm_fname}"

    dl_detector = MODEL_REGISTRY["DEFORESTATION"]
    dl_configured = dl_detector.is_configured()
    provider_label = "ESA Copernicus Sentinel-2 L2A (Planetary Computer)"

    summary = (
        f"Potential vegetation loss across {veg_loss_pct}% of valid sector area ({patches} patch(es); "
        f"mean NDVI changed from {mean_before} to {mean_after}). "
        "Note: NDVI drop indicates potential deforestation, seasonal dry-down, or cloud shadow and requires officer verification."
    )

    incident_id: Optional[int] = None
    if create_incident_for_review:
        sev = "high" if veg_loss_pct >= 5.0 else "medium" if veg_loss_pct >= 1.5 else "low"
        inc = Incident(
            incident_code=f"DEF-{datetime.now(timezone.utc).strftime('%y%m%d')}-{uuid.uuid4().hex[:4].upper()}",
            title=f"Potential Deforestation (Sentinel-2 NDVI) in {sector.name}",
            category="deforestation",
            severity=sev,
            status="pending",
            data_source="sentinel2_ndvi_analysis",
            analysis_method="sentinel2_ndvi_bitemporal_b08_b04",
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
            description=(
                f"Automated Sentinel-2 L2A Band 8 (NIR) & Band 4 (Red) comparison between "
                f"{dt_base.date()} ({base_id}) and {dt_curr.date()} ({curr_id})."
            ),
            ai_summary=summary,
            metadata_json=json.dumps(
                {
                    "baseline_scene_id": base_id,
                    "current_scene_id": curr_id,
                    "mean_ndvi_before": mean_before,
                    "mean_ndvi_after": mean_after,
                    "vegetation_loss_pct": veg_loss_pct,
                    "loss_patches": patches,
                    "trained_dl_model_configured": dl_configured,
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
                updated_by=current_user.id,
                actor_name=f"{current_user.full_name} ({current_user.badge_id})",
                previous_status=None,
                new_status="pending",
                remarks=f"Potential deforestation flagged via Sentinel-2 NDVI comparison ({veg_loss_pct}% change).",
            )
        )
        db.add(
            Alert(
                incident_id=inc.id,
                message=f"Potential Deforestation (NDVI {veg_loss_pct}% drop) in {sector.name} — Officer Verification Required",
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
        source_provider=provider_label,
        bbox_json=json.dumps(bbox),
        baseline_image_url=base_url,
        current_image_url=curr_url,
        overlay_image_url=ov_url,
        heatmap_image_url=hm_url,
        mean_ndvi_before=mean_before,
        mean_ndvi_after=mean_after,
        vegetation_loss_pct=veg_loss_pct,
        loss_patches=patches,
        analysis_task="deforestation",
        method="Sentinel-2 L2A Bi-Temporal NDVI (B08/B04)",
        model_configured=dl_configured,
        change_score=veg_loss_pct,
        status="completed_ndvi_pending_review",
        review_status="pending_review",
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
            "bbox": bbox,
        },
        "algorithm": "Bi-Temporal Sentinel-2 L2A NDVI Change Detection: NDVI = (B08 - B04) / (B08 + B04), flagged where baseline NDVI >= 0.30 and drop >= 0.18",
        "is_trained_dl_model": dl_configured,
        "model_notice": (
            f"Trained U-Net / Siamese CNN weights ({dl_detector.weights_filename}) are NOT configured yet. "
            "This milestone uses real Sentinel-2 Band 8 (NIR) and Band 4 (Red) NDVI comparison. "
            "Flagged areas represent potential vegetation loss — not confirmed illegal tree cutting — and require forest officer review."
        ),
        "valid_overlap_pct": round(valid_pct, 1),
    }


def review_deforestation_comparison(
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

    # Create or update linked Incident when officer verifies or escalates
    if review_status in ("potential_deforestation_verified", "escalated_field_check"):
        target_inc_status = "verified" if review_status == "potential_deforestation_verified" else "responding"
        if comp.incident_id:
            inc = db.query(Incident).filter(Incident.id == comp.incident_id).first()
            if inc:
                prev = inc.status
                inc.status = target_inc_status
                inc.verification_notes = review_notes or f"Reviewed via Sentinel-2 comparison: {review_status}"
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
        else:
            sector = db.query(ForestSector).filter(ForestSector.id == comp.sector_id).first()
            sev = "high" if (comp.vegetation_loss_pct or 0) >= 5.0 else "medium"
            inc = Incident(
                incident_code=f"DEF-{datetime.now(timezone.utc).strftime('%y%m%d')}-{uuid.uuid4().hex[:4].upper()}",
                title=f"Potential Deforestation (Officer Reviewed NDVI) in {sector.name if sector else 'Sector'}",
                category="deforestation",
                severity=sev,
                status=target_inc_status,
                data_source="sentinel2_ndvi_analysis",
                analysis_method="sentinel2_ndvi_bitemporal_b08_b04",
                is_demo=False,
                confidence=None,
                latitude=sector.latitude if sector else 11.2,
                longitude=sector.longitude if sector else 76.2,
                location_name=sector.name if sector else "Monitored Sector",
                sector_id=comp.sector_id,
                detected_at=comp.current_date,
                image_url=comp.current_image_url,
                annotated_image_url=comp.overlay_image_url,
                secondary_image_url=comp.baseline_image_url,
                description=comp.summary,
                ai_summary=comp.summary,
                verified_by_id=current_user.id,
                verified_at=datetime.now(timezone.utc),
                verification_notes=review_notes or f"Officer marked comparison as {review_status}.",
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
                    message=f"Officer Reviewed Potential Deforestation ({comp.vegetation_loss_pct}% NDVI drop) in {sector.name if sector else 'Sector'}",
                    priority=sev.upper(),
                    is_read=False,
                )
            )
    elif review_status == "false_positive" and comp.incident_id:
        inc = db.query(Incident).filter(Incident.id == comp.incident_id).first()
        if inc:
            prev = inc.status
            inc.status = "rejected"
            inc.verification_notes = review_notes or "Marked false positive (cloud/seasonal variation)."
            db.add(
                IncidentHistory(
                    incident_id=inc.id,
                    updated_by=current_user.id,
                    actor_name=comp.reviewed_by_name,
                    previous_status=prev,
                    new_status="rejected",
                    remarks=inc.verification_notes,
                )
            )

    db.commit()
    db.refresh(comp)
    return comp
