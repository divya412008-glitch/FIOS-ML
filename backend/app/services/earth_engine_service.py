from datetime import datetime, timezone
from typing import Any, Dict

from app.core.config import settings


def get_earth_engine_status() -> Dict[str, Any]:
    """
    Google Earth Engine integration status and credential check.
    Never fabricates GEE imagery when service account credentials are not configured.
    """
    project_id = getattr(settings, "GEE_PROJECT_ID", "").strip()
    service_account = getattr(settings, "GEE_SERVICE_ACCOUNT", "").strip()
    configured = bool(project_id and service_account)

    return {
        "service": "Google Earth Engine",
        "configured": configured,
        "project_id": project_id or None,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "required_credentials": [] if configured else ["GEE_PROJECT_ID", "GEE_SERVICE_ACCOUNT", "GEE_PRIVATE_KEY_PATH"],
        "message": (
            "Google Earth Engine credentials configured."
            if configured
            else (
                "Google Earth Engine credentials are not configured in backend/.env. "
                "Add GEE_PROJECT_ID and GEE_SERVICE_ACCOUNT to enable automated Sentinel-2/Landsat collection pulls."
            )
        ),
    }
