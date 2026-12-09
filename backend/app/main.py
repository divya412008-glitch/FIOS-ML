from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import UPLOADS_DIR, settings
from app.core.seed import seed_initial_data
from app.database.session import ACTIVE_DB_BACKEND, DB_STATUS_INFO, Base, SessionLocal, engine
from app.ml.registry import get_ml_registry_status
from app.routers import (
    alerts,
    analysis,
    auth,
    automation,
    dashboard,
    detection,
    incidents,
    map as map_router,
    monitoring,
    reports,
    satellite,
    uploads,
    wildlife,
)
from app.services.scheduler_service import sync_engine, ws_manager


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()

    sync_engine.start()
    try:
        yield
    finally:
        await sync_engine.stop()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Real-World Automated Forest Surveillance & Emergency Detection System. "
        "Combines periodic NASA FIRMS fire hotspots, Sentinel-2 STAC imagery sync, "
        "camera-trap ingestion, officer verification, and modular PyTorch/YOLO hooks."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(incidents.router)
app.include_router(uploads.router)
app.include_router(detection.router)
app.include_router(satellite.router)
app.include_router(automation.router)
app.include_router(wildlife.router)
app.include_router(alerts.router)
app.include_router(map_router.router)
app.include_router(monitoring.router)
app.include_router(analysis.router)
app.include_router(reports.router)


@app.websocket("/ws/live")
async def live_updates_ws(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)


@app.get("/api/health", tags=["System Health"])
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database_backend": ACTIVE_DB_BACKEND,
        "database_status": DB_STATUS_INFO,
        "scheduler_running": sync_engine.running,
        "models": get_ml_registry_status(),
    }
