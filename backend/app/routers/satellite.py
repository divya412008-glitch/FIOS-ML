from datetime import date
from pathlib import Path
import uuid
from typing import List, Optional

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_roles
from app.database.session import get_db
from app.models.entities import SatelliteComparison, SatelliteObservation, User
from app.schemas.schemas import (
    ComparisonReviewRequest,
    DeforestationCompareRequest,
    LandslideCompareRequest,
    SatelliteComparisonOut,
    SatelliteObservationOut,
)
from app.services.deforestation_service import (
    list_deforestation_candidates,
    review_deforestation_comparison,
    run_sentinel2_deforestation_comparison,
)
from app.services.earth_engine_service import get_earth_engine_status
from app.services.firms_service import (
    get_firms_hotspots,
    get_historical_firms_hotspots,
    sync_firms_hotspots,
)
from app.services.landslide_service import (
    review_landslide_comparison,
    run_sentinel2_landslide_screening,
)
from app.services.sentinel_service import (
    get_sentinel2_metadata,
    is_allowed_preview_url,
    search_sentinel2_imagery,
)

router = APIRouter(prefix="/api/satellite", tags=["Satellite Data Integration"])


class SentinelSearchRequest(BaseModel):
    sector_id: Optional[int] = None
    start_date: date
    end_date: date
    max_cloud_cover: float = Field(default=50.0, ge=0.0, le=100.0)
    limit: int = Field(default=8, ge=1, le=15)


@router.get("/sentinel2")
def sentinel2_metadata(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return get_sentinel2_metadata(db)


@router.get("/observations", response_model=List[SatelliteObservationOut])
def list_satellite_observations(
    sector_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(SatelliteObservation)
    if sector_id is not None:
        q = q.filter(SatelliteObservation.sector_id == sector_id)
    return q.order_by(SatelliteObservation.acquisition_date.desc()).limit(30).all()


@router.get("/comparisons", response_model=List[SatelliteComparisonOut])
def list_satellite_comparisons(
    sector_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(SatelliteComparison)
    if sector_id is not None:
        q = q.filter(SatelliteComparison.sector_id == sector_id)
    return q.order_by(SatelliteComparison.created_at.desc()).limit(25).all()


@router.post("/sentinel2/search")
def search_sentinel2_scenes(
    payload: SentinelSearchRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    try:
        return search_sentinel2_imagery(
            db=db,
            sector_id=payload.sector_id,
            start_date=payload.start_date,
            end_date=payload.end_date,
            max_cloud_cover=payload.max_cloud_cover,
            limit=payload.limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/sentinel2/preview")
def proxy_sentinel2_preview(url: str = Query(..., min_length=10)):
    if not is_allowed_preview_url(url):
        raise HTTPException(status_code=400, detail="Preview URL is not an allowed Sentinel-2 asset origin.")

    try:
        with httpx.Client(timeout=25.0, follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()
            media_type = resp.headers.get("content-type", "image/png")
            return Response(
                content=resp.content,
                media_type=media_type,
                headers={"Cache-Control": "public, max-age=3600"},
            )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to fetch Sentinel-2 preview image: {exc}") from exc


@router.get("/earth-engine")
def earth_engine_status(_: User = Depends(get_current_user)):
    return get_earth_engine_status()


@router.get("/firms")
def nasa_firms_hotspots(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return get_firms_hotspots(db, trigger_sync=False)


@router.post("/firms/sync")
def trigger_nasa_firms_sync(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return sync_firms_hotspots(db)


@router.get("/firms/history")
def nasa_firms_history(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return get_historical_firms_hotspots(db)


@router.get("/deforestation/candidates")
def deforestation_scene_candidates(
    sector_id: int = Query(...),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    max_cloud_cover: float = Query(default=30.0, ge=0.0, le=100.0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    try:
        return list_deforestation_candidates(
            db=db,
            sector_id=sector_id,
            start_date=start_date,
            end_date=end_date,
            max_cloud_cover=max_cloud_cover,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/deforestation/compare")
def compare_deforestation_scenes(
    payload: DeforestationCompareRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        start_d = date.fromisoformat(payload.start_date) if payload.start_date else None
        end_d = date.fromisoformat(payload.end_date) if payload.end_date else None
        res = run_sentinel2_deforestation_comparison(
            db=db,
            current_user=current_user,
            sector_id=payload.sector_id,
            baseline_scene_id=payload.baseline_scene_id,
            current_scene_id=payload.current_scene_id,
            start_date=start_d,
            end_date=end_d,
            max_cloud_cover=payload.max_cloud_cover,
            create_incident_for_review=payload.create_incident_for_review,
        )
        return {
            "comparison": SatelliteComparisonOut.model_validate(res["comparison"]),
            "sector": res["sector"],
            "algorithm": res["algorithm"],
            "is_trained_dl_model": res["is_trained_dl_model"],
            "model_notice": res["model_notice"],
            "valid_overlap_pct": res["valid_overlap_pct"],
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Sentinel-2 comparison failed: {exc}") from exc


@router.patch("/deforestation/comparisons/{comparison_id}/review", response_model=SatelliteComparisonOut)
def review_deforestation_result(
    comparison_id: int,
    payload: ComparisonReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "senior_ranger", "officer"])),
):
    try:
        return review_deforestation_comparison(
            db=db,
            current_user=current_user,
            comparison_id=comparison_id,
            review_status=payload.review_status,
            review_notes=payload.review_notes,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/landslide/candidates")
def landslide_scene_candidates(
    sector_id: int = Query(...),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    max_cloud_cover: float = Query(default=35.0, ge=0.0, le=100.0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    try:
        return list_deforestation_candidates(
            db=db,
            sector_id=sector_id,
            start_date=start_date,
            end_date=end_date,
            max_cloud_cover=max_cloud_cover,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/landslide/compare")
def compare_landslide_scenes(
    payload: LandslideCompareRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        start_d = date.fromisoformat(payload.start_date) if payload.start_date else None
        end_d = date.fromisoformat(payload.end_date) if payload.end_date else None
        res = run_sentinel2_landslide_screening(
            db=db,
            current_user=current_user,
            sector_id=payload.sector_id,
            baseline_scene_id=payload.baseline_scene_id,
            current_scene_id=payload.current_scene_id,
            start_date=start_d,
            end_date=end_d,
            max_cloud_cover=payload.max_cloud_cover,
            min_slope_deg=payload.min_slope_deg,
            create_incident_for_review=payload.create_incident_for_review,
        )
        return {
            "comparison": SatelliteComparisonOut.model_validate(res["comparison"]),
            "sector": res["sector"],
            "dem": res["dem"],
            "rainfall": res["rainfall"],
            "algorithm": res["algorithm"],
            "is_trained_dl_model": res["is_trained_dl_model"],
            "model_notice": res["model_notice"],
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Landslide screening failed: {exc}") from exc


@router.patch("/landslide/comparisons/{comparison_id}/review", response_model=SatelliteComparisonOut)
def review_landslide_result(
    comparison_id: int,
    payload: ComparisonReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "senior_ranger", "officer"])),
):
    try:
        return review_landslide_comparison(
            db=db,
            current_user=current_user,
            comparison_id=comparison_id,
            review_status=payload.review_status,
            review_notes=payload.review_notes,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/landslide/predict-patch")
async def predict_landslide_14ch_patch(
    file: UploadFile = File(...),
    threshold: float = Query(default=0.50, ge=0.05, le=0.95),
    _: User = Depends(get_current_user),
):
    """Run 14-channel LandslideUNet ONLY on genuine 14-band Sentinel-2 + DEM/Slope (.h5/.npy) patches."""
    from app.core.config import UPLOADS_DIR
    from app.ml.registry import MODEL_REGISTRY

    raw_name = Path(file.filename or "patch.h5").name
    ext = Path(raw_name).suffix.lower()
    if ext not in {".h5", ".npy"}:
        raise HTTPException(
            status_code=422,
            detail=(
                "14-channel LandslideUNet requires genuine Sentinel-2 (12 bands) + DEM + Slope (.h5 or .npy); "
                "3-channel RGB images are rejected instead of fabricating missing channels."
            ),
        )

    uid = uuid.uuid4().hex[:10]
    tmp_dir = UPLOADS_DIR / "originals"
    ann_dir = UPLOADS_DIR / "annotated"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    ann_dir.mkdir(parents=True, exist_ok=True)
    patch_path = tmp_dir / f"ls_patch_{uid}{ext}"
    mask_path = ann_dir / f"ls_mask_{uid}.png"
    patch_path.write_bytes(await file.read())

    model = MODEL_REGISTRY["LANDSLIDE"]
    pred = model.predict(patch_path, extra={"mask_output_path": str(mask_path), "threshold": threshold})
    proc = pred.processing_info or {}
    return {
        "model_configured": pred.model_configured,
        "status": pred.status,
        "prediction": pred.prediction,
        "confidence_score": pred.confidence_score,
        "message": pred.message,
        "patch_shape": proc.get("patch_shape"),
        "mask_shape": proc.get("mask_shape"),
        "landslide_pct": proc.get("landslide_pct"),
        "mean_prob": proc.get("mean_prob"),
        "max_prob": proc.get("max_prob"),
        "inference_ms": proc.get("inference_ms"),
        "mask_image_url": f"/uploads/annotated/ls_mask_{uid}.png" if mask_path.exists() else None,
        "incident_created": False,
    }
