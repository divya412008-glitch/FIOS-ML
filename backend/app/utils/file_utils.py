import uuid
from pathlib import Path
from typing import Tuple

import cv2
import numpy as np
from fastapi import HTTPException, UploadFile

from app.core.config import UPLOADS_DIR

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/tiff",
}
MAX_IMAGE_SIZE_BYTES = 15 * 1024 * 1024  # 15 MB

VALID_IMAGE_TYPES = {
    "satellite",
    "forest_monitoring",
    "camera_trap",
    "wildlife",
    "detection",
}


async def validate_and_save_image(
    file: UploadFile,
    image_type: str = "satellite",
) -> Tuple[str, str, str, int, int, int]:
    """
    Validate file extension, size, and OpenCV decodability, then save to uploads/<image_type>/.
    Returns: (safe_filename, public_url_path, mime_type, size_bytes, width, height)
    """
    if image_type not in VALID_IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid image_type '{image_type}'. Must be one of: {sorted(VALID_IMAGE_TYPES)}",
        )

    orig_name = file.filename or "upload.jpg"
    ext = Path(orig_name).suffix.lower() or ".jpg"
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file extension '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    if file.content_type and file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported MIME type '{file.content_type}'.",
        )

    raw_bytes = await file.read()
    size_bytes = len(raw_bytes)
    if size_bytes == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if size_bytes > MAX_IMAGE_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of {MAX_IMAGE_SIZE_BYTES // (1024 * 1024)} MB.",
        )

    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    decoded = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if decoded is None:
        raise HTTPException(
            status_code=400,
            detail="File could not be decoded as a valid image.",
        )

    height, width = decoded.shape[:2]
    target_dir = UPLOADS_DIR / image_type
    target_dir.mkdir(parents=True, exist_ok=True)

    safe_filename = f"{image_type}_{uuid.uuid4().hex[:12]}{ext}"
    dest_path = target_dir / safe_filename
    dest_path.write_bytes(raw_bytes)

    public_path = f"/uploads/{image_type}/{safe_filename}"
    mime = file.content_type or "image/jpeg"
    return safe_filename, public_path, mime, size_bytes, width, height
