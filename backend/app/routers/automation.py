from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_roles
from app.database.session import get_db
from app.models.entities import User
from app.services.scheduler_service import sync_engine

router = APIRouter(prefix="/api/automation", tags=["Background Data Collection"])


class SyncConfigUpdate(BaseModel):
    firms_sync: Optional[int] = Field(default=None, ge=60, le=86400)
    sentinel2_sync: Optional[int] = Field(default=None, ge=120, le=86400)
    camera_trap_sync: Optional[int] = Field(default=None, ge=30, le=86400)


@router.get("/status")
def get_automation_status(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return sync_engine.get_status(db)


@router.post("/sync-now/{job_name}")
async def trigger_sync_now(
    job_name: str,
    _: User = Depends(get_current_user),
):
    if job_name == "all":
        results = {}
        for j in ("firms_sync", "sentinel2_sync", "camera_trap_sync"):
            results[j] = await sync_engine.run_job(j)
        return {"status": "ok", "results": results}

    alias = {
        "firms": "firms_sync",
        "firms_sync": "firms_sync",
        "sentinel2": "sentinel2_sync",
        "sentinel2_sync": "sentinel2_sync",
        "camera_trap": "camera_trap_sync",
        "camera_trap_sync": "camera_trap_sync",
    }
    target = alias.get(job_name.lower())
    if not target:
        raise HTTPException(
            status_code=400,
            detail="Invalid job_name. Use firms, sentinel2, camera_trap, or all.",
        )
    return await sync_engine.run_job(target)


@router.put("/config")
def update_sync_intervals(
    payload: SyncConfigUpdate,
    _: User = Depends(require_roles(["admin", "senior_ranger"])),
):
    for key, val in payload.model_dump(exclude_none=True).items():
        sync_engine.intervals[key] = val
    return {"message": "Polling intervals updated", "intervals": sync_engine.intervals}
