from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import UPLOADS_DIR
from app.core.security import get_current_user
from app.database.session import get_db
from app.models.entities import UploadedImage, User
from app.schemas.schemas import UploadedImageOut
from app.utils.file_utils import validate_and_save_image

router = APIRouter(prefix="/api/uploads", tags=["Image Uploads"])


@router.post("/{image_type}", response_model=UploadedImageOut, status_code=status.HTTP_201_CREATED)
async def upload_image(
    image_type: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Validate, process with OpenCV dimensions check, store uniquely on disk, and record metadata in PostgreSQL.
    Note: Uploading an image does not claim automatic AI incident detection.
    """
    safe_name, public_path, mime, size_bytes, width, height = await validate_and_save_image(
        file, image_type=image_type
    )
    record = UploadedImage(
        filename=safe_name,
        original_filename=file.filename or safe_name,
        file_path=public_path,
        image_type=image_type,
        file_size_bytes=size_bytes,
        mime_type=mime,
        width=width,
        height=height,
        processed_summary=f"Validated {width}x{height} {mime} image ({size_bytes} bytes). Ready for analysis.",
        uploaded_by=current_user.id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("", response_model=List[UploadedImageOut])
def list_uploaded_images(
    image_type: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(UploadedImage)
    if image_type:
        q = q.filter(UploadedImage.image_type == image_type)
    return q.order_by(UploadedImage.uploaded_at.desc()).all()


@router.get("/{image_id}", response_model=UploadedImageOut)
def get_uploaded_image_metadata(
    image_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    img = db.query(UploadedImage).filter(UploadedImage.id == image_id).first()
    if not img:
        raise HTTPException(status_code=404, detail="Uploaded image record not found")
    return img


@router.get("/file/{image_id}")
def download_uploaded_image_secure(
    image_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    img = db.query(UploadedImage).filter(UploadedImage.id == image_id).first()
    if not img:
        raise HTTPException(status_code=404, detail="Uploaded image not found")

    rel = img.file_path.lstrip("/")
    if rel.startswith("uploads/"):
        rel = rel[len("uploads/"):]
    disk_path = (UPLOADS_DIR / rel).resolve()
    if not str(disk_path).startswith(str(UPLOADS_DIR.resolve())) or not disk_path.exists():
        raise HTTPException(status_code=404, detail="Image file missing from storage")

    return FileResponse(path=str(disk_path), media_type=img.mime_type, filename=img.original_filename)
