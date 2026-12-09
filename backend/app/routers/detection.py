from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import UPLOADS_DIR
from app.core.security import get_current_user
from app.database.session import get_db
from app.ml.registry import analyze_with_configured_model, get_ml_registry_status
from app.models.entities import UploadedImage, User
from app.schemas.schemas import DetectionAnalyzeResponse, UploadedImageOut
from app.utils.file_utils import validate_and_save_image

router = APIRouter(prefix="/api/detection", tags=["AI/ML Detection Pipeline"])


@router.get("/models")
def list_ml_models(_: User = Depends(get_current_user)):
    return {
        "models": get_ml_registry_status(),
        "policy": (
            "If a trained model is unavailable, POST /api/detection/analyze returns model_not_configured "
            "and does not generate random confidence scores or fake detections."
        ),
    }


@router.post("/analyze", response_model=DetectionAnalyzeResponse)
async def analyze_detection(
    file: UploadFile = File(...),
    category: str = Form(..., description="FOREST_FIRE, DEFORESTATION, LANDSLIDE, ANIMAL_HUNTING, INJURED_ANIMAL, or WILDLIFE_SIGHTING"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Common AI/ML prediction endpoint.
    Stores & preprocesses uploaded image, dispatches to the configured ML detector,
    and returns honest 'model_not_configured' status if trained weights are absent.
    """
    safe_name, public_path, mime, size_bytes, width, height = await validate_and_save_image(
        file, image_type="detection"
    )
    img_record = UploadedImage(
        filename=safe_name,
        original_filename=file.filename or safe_name,
        file_path=public_path,
        image_type="detection",
        file_size_bytes=size_bytes,
        mime_type=mime,
        width=width,
        height=height,
        processed_summary=f"Submitted for {category} ML pipeline inspection",
        uploaded_by=current_user.id,
    )
    db.add(img_record)
    db.commit()
    db.refresh(img_record)

    disk_path = UPLOADS_DIR / "detection" / safe_name
    try:
        result = analyze_with_configured_model(category, disk_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return DetectionAnalyzeResponse(
        status=result.status,
        category=result.category,
        model_name=result.model_name,
        model_configured=result.model_configured,
        prediction=result.prediction,
        confidence_score=result.confidence_score,
        message=result.message,
        incident_created=False,
        incident=None,
        uploaded_image=UploadedImageOut.model_validate(img_record),
        processing_info=result.processing_info,
    )
