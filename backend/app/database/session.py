import logging
from typing import Any, Dict

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import BASE_DIR, settings
from app.database.base import Base

logger = logging.getLogger(__name__)

SQLITE_FALLBACK_URL = f"sqlite:///{(BASE_DIR / 'forestvigil.db').as_posix()}"


def _create_db_engine(url: str):
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args, pool_pre_ping=True)


def init_engine():
    primary_url = settings.DATABASE_URL
    engine = _create_db_engine(primary_url)

    if not primary_url.startswith("sqlite"):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            info: Dict[str, Any] = {
                "active_backend": "postgresql",
                "postgresql_connected": True,
                "message": "Connected to PostgreSQL primary database.",
                "missing_requirement": None,
            }
            return engine, "postgresql", info
        except Exception as exc:
            logger.warning("PostgreSQL unreachable (%s).", exc)
            if settings.DATABASE_FALLBACK_TO_SQLITE:
                fallback_engine = _create_db_engine(SQLITE_FALLBACK_URL)
                info = {
                    "active_backend": "sqlite_dev_fallback",
                    "postgresql_connected": False,
                    "message": (
                        "PostgreSQL is not running or unreachable; using local SQLite development fallback. "
                        "Configure DATABASE_URL in backend/.env and run `alembic upgrade head` for PostgreSQL."
                    ),
                    "missing_requirement": f"PostgreSQL connection failed: {exc}",
                }
                return fallback_engine, "sqlite_dev_fallback", info
            raise

    info = {
        "active_backend": "sqlite",
        "postgresql_connected": False,
        "message": (
            "PostgreSQL DATABASE_URL is not configured in backend/.env; using local SQLite (forestvigil.db). "
            "Set DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/forestvigil to use PostgreSQL."
        ),
        "missing_requirement": "PostgreSQL server & DATABASE_URL configuration",
    }
    return engine, "sqlite", info


engine, ACTIVE_DB_BACKEND, DB_STATUS_INFO = init_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
