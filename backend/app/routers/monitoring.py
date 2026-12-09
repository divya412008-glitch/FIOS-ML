from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_roles
from app.database.session import get_db
from app.ml.registry import get_ml_registry_status
from app.models.entities import CameraTrapStation, ForestSector, User
from app.schemas.schemas import (
    CameraTrapOut,
    ForestSectorCreate,
    ForestSectorOut,
    ForestSectorUpdate,
)
from app.services.firms_service import get_firms_hotspots

router = APIRouter(prefix="/api/monitoring", tags=["Forest & Sensor Monitoring"])


@router.get("/sectors", response_model=List[ForestSectorOut])
def list_sectors(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return db.query(ForestSector).order_by(ForestSector.code.asc()).all()


@router.post("/sectors", response_model=ForestSectorOut, status_code=status.HTTP_201_CREATED)
def create_sector(
    payload: ForestSectorCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "senior_ranger"])),
):
    if db.query(ForestSector).filter(ForestSector.code == payload.code.strip().upper()).first():
        raise HTTPException(status_code=400, detail="Sector code already exists")
    sector = ForestSector(
        code=payload.code.strip().upper(),
        name=payload.name.strip(),
        division=payload.division.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        area_sq_km=payload.area_sq_km,
        radius_km=payload.radius_km,
    )
    db.add(sector)
    db.commit()
    db.refresh(sector)
    return sector


@router.put("/sectors/{sector_id}", response_model=ForestSectorOut)
def update_sector(
    sector_id: int,
    payload: ForestSectorUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "senior_ranger"])),
):
    sector = db.query(ForestSector).filter(ForestSector.id == sector_id).first()
    if not sector:
        raise HTTPException(status_code=404, detail="Sector not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(sector, k, v)
    db.commit()
    db.refresh(sector)
    return sector


@router.get("/camera-traps", response_model=List[CameraTrapOut])
def list_camera_traps(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return db.query(CameraTrapStation).order_by(CameraTrapStation.station_code.asc()).all()


@router.get("/firms")
def list_firms_hotspots(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return get_firms_hotspots(db, trigger_sync=False)


@router.get("/models")
def model_registry(_: User = Depends(get_current_user)):
    return {
        "phase": "Automated Surveillance + OpenCV / Modular PyTorch Pipeline",
        "note": (
            "Deep learning weights (YOLO, U-Net, Siamese CNN, MobileNetV3) attach in backend/ml_models/. "
            "No fabricated predictions or random confidence scores are generated when weights are missing."
        ),
        "models": get_ml_registry_status(),
    }
