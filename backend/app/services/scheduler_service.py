import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Set

from fastapi import WebSocket
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import SessionLocal
from app.models.entities import SyncLog
from app.services.firms_service import sync_firms_hotspots
from app.services.sentinel_service import sync_sentinel2_observations
from app.services.wildlife_sync_service import sync_camera_trap_inbox

logger = logging.getLogger(__name__)


class LiveConnectionManager:
    """Manages active WebSocket subscribers for real-time dashboard & map updates."""

    def __init__(self) -> None:
        self.active: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.active.discard(ws)

    async def broadcast(self, event: Dict[str, Any]) -> None:
        dead: List[WebSocket] = []
        for ws in list(self.active):
            try:
                await ws.send_json(event)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.active.discard(ws)


ws_manager = LiveConnectionManager()


class BackgroundSyncEngine:
    """Non-blocking periodic background worker for FIRMS, Sentinel-2, and Camera-Trap ingestion."""

    def __init__(self) -> None:
        self.running: bool = False
        self._tasks: List[asyncio.Task] = []
        self.intervals: Dict[str, int] = {
            "firms_sync": max(60, settings.FIRMS_SYNC_INTERVAL_SECONDS),
            "sentinel2_sync": max(120, settings.SENTINEL_SYNC_INTERVAL_SECONDS),
            "camera_trap_sync": max(30, settings.CAMERA_TRAP_SYNC_INTERVAL_SECONDS),
        }
        self._locks: Dict[str, asyncio.Lock] = {
            "firms_sync": asyncio.Lock(),
            "sentinel2_sync": asyncio.Lock(),
            "camera_trap_sync": asyncio.Lock(),
        }

    def _execute_job_sync(self, job_name: str) -> Dict[str, Any]:
        db: Session = SessionLocal()
        try:
            if job_name == "firms_sync":
                return sync_firms_hotspots(db)
            if job_name == "sentinel2_sync":
                return sync_sentinel2_observations(db)
            if job_name == "camera_trap_sync":
                return sync_camera_trap_inbox(db)
            raise ValueError(f"Unknown job: {job_name}")
        finally:
            db.close()

    async def run_job(self, job_name: str) -> Dict[str, Any]:
        lock = self._locks[job_name]
        if lock.locked():
            return {"status": "skipped", "message": f"{job_name} is already running"}
        async with lock:
            result = await asyncio.to_thread(self._execute_job_sync, job_name)
            await ws_manager.broadcast(
                {
                    "type": "sync_completed",
                    "job_name": job_name,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "result": {
                        "status": result.get("status"),
                        "new_incidents_created": result.get("new_incidents_created", 0),
                        "message": result.get("message", ""),
                    },
                }
            )
            return result

    async def _loop_job(self, job_name: str, initial_delay: float) -> None:
        await asyncio.sleep(initial_delay)
        while self.running:
            try:
                await self.run_job(job_name)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.exception("Background job %s failed: %s", job_name, exc)
            await asyncio.sleep(self.intervals.get(job_name, 300))

    def start(self) -> None:
        if self.running or not settings.ENABLE_BACKGROUND_SCHEDULER:
            return
        self.running = True
        self._tasks = [
            asyncio.create_task(self._loop_job("firms_sync", initial_delay=3.0)),
            asyncio.create_task(self._loop_job("sentinel2_sync", initial_delay=8.0)),
            asyncio.create_task(self._loop_job("camera_trap_sync", initial_delay=5.0)),
        ]

    async def stop(self) -> None:
        self.running = False
        for t in self._tasks:
            t.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []

    def get_status(self, db: Session) -> Dict[str, Any]:
        jobs = ["firms_sync", "sentinel2_sync", "camera_trap_sync"]
        job_summaries: Dict[str, Any] = {}
        for job in jobs:
            last_ok = (
                db.query(SyncLog)
                .filter(SyncLog.job_name == job, SyncLog.status == "success")
                .order_by(SyncLog.completed_at.desc())
                .first()
            )
            last_any = (
                db.query(SyncLog)
                .filter(SyncLog.job_name == job)
                .order_by(SyncLog.completed_at.desc())
                .first()
            )
            last_fail = (
                db.query(SyncLog)
                .filter(SyncLog.job_name == job, SyncLog.status == "failed")
                .order_by(SyncLog.completed_at.desc())
                .first()
            )
            job_summaries[job] = {
                "interval_seconds": self.intervals[job],
                "currently_running": self._locks[job].locked(),
                "last_status": last_any.status if last_any else "never_run",
                "last_successful_sync": last_ok.completed_at.isoformat() if last_ok else None,
                "last_failed_sync": last_fail.completed_at.isoformat() if last_fail else None,
                "last_message": last_any.message if last_any else "Awaiting initial background sync.",
            }

        recent_logs = (
            db.query(SyncLog)
            .order_by(SyncLog.completed_at.desc())
            .limit(20)
            .all()
        )
        return {
            "scheduler_running": self.running,
            "websocket_clients": len(ws_manager.active),
            "jobs": job_summaries,
            "recent_logs": [
                {
                    "id": r.id,
                    "job_name": r.job_name,
                    "status": r.status,
                    "records_fetched": r.records_fetched,
                    "new_incidents_created": r.new_incidents_created,
                    "duplicates_skipped": r.duplicates_skipped,
                    "message": r.message,
                    "started_at": r.started_at.isoformat() if r.started_at else None,
                    "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                }
                for r in recent_logs
            ],
        }


sync_engine = BackgroundSyncEngine()
