from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent
PROJECT_ROOT = BASE_DIR.parent
UPLOADS_DIR = BASE_DIR / "uploads"
PROTECTED_WILDLIFE_DIR = BASE_DIR / "protected_uploads" / "wildlife"
ML_MODELS_DIR = BASE_DIR / "ml_models"
CAMERA_TRAP_INBOX_DIR = UPLOADS_DIR / "camera_trap_inbox"


def resolve_project_path(raw_path: Optional[str]) -> Optional[Path]:
    """Resolve an absolute, workspace-root-relative, or backend-relative path safely."""
    cleaned = (raw_path or "").strip()
    if not cleaned:
        return None
    candidate = Path(cleaned)
    if candidate.is_absolute():
        return candidate
    root_candidate = (PROJECT_ROOT / candidate).resolve()
    if root_candidate.exists():
        return root_candidate
    backend_candidate = (BASE_DIR / candidate).resolve()
    if backend_candidate.exists():
        return backend_candidate
    return root_candidate

UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
PROTECTED_WILDLIFE_DIR.mkdir(parents=True, exist_ok=True)
(UPLOADS_DIR / "originals").mkdir(parents=True, exist_ok=True)
(UPLOADS_DIR / "annotated").mkdir(parents=True, exist_ok=True)
CAMERA_TRAP_INBOX_DIR.mkdir(parents=True, exist_ok=True)
ML_MODELS_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    APP_NAME: str = "ForestVigil AI"
    APP_VERSION: str = "2.0.0"
    SECRET_KEY: str = "forestvigil-dev-secret-key-change-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 12

    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'forestvigil.db').as_posix()}"
    DATABASE_FALLBACK_TO_SQLITE: bool = True

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    DEFAULT_CONFIDENCE_THRESHOLD: float = 0.55

    # Controlled Prototype Wildlife YOLOv8 Settings (isolated ML env + research checkpoint)
    WILDLIFE_YOLO_WEIGHTS_PATH: str = "research/runs/wildlife_expanded_600/weights/best.pt"
    WILDLIFE_ML_PYTHON_PATH: str = "research/.venv-ml/Scripts/python.exe"
    WILDLIFE_CONFIDENCE_THRESHOLD: float = 0.40
    WILDLIFE_DETECTION_TIMEOUT_SECONDS: int = 45

    # Newly Trained Module Checkpoints (isolated ML env)
    FIRE_YOLO_WEIGHTS_PATH: str = "research/runs/forest_fire/weights/best.pt"
    FIRE_CONFIDENCE_THRESHOLD: float = 0.35
    DEFORESTATION_UNET_WEIGHTS_PATH: str = "research/runs/deforestation/best.pt"
    LANDSLIDE_UNET_WEIGHTS_PATH: str = "research/runs/landslide/best.pt"
    LANDSLIDE_UNET_CONFIG_PATH: str = "research/runs/landslide/config.json"

    # Automated Background Collection Intervals (seconds)
    ENABLE_BACKGROUND_SCHEDULER: bool = True
    FIRMS_SYNC_INTERVAL_SECONDS: int = 300
    SENTINEL_SYNC_INTERVAL_SECONDS: int = 1800
    CAMERA_TRAP_SYNC_INTERVAL_SECONDS: int = 120
    FIRMS_SECTOR_RADIUS_KM: float = 25.0

    # External Satellite & Notification Integrations
    NASA_FIRMS_MAP_KEY: str = ""
    GEE_PROJECT_ID: str = ""
    GEE_SERVICE_ACCOUNT: str = ""
    GEE_PRIVATE_KEY_PATH: str = ""
    SENTINEL_HUB_CLIENT_ID: str = ""
    SENTINEL_HUB_CLIENT_SECRET: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
