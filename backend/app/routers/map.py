from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database.session import get_db
from app.models.entities import Incident, User
from app.utils.geo_utils import haversine_km, validate_coordinates

router = APIRouter(prefix="/api/map", tags=["Map & Geolocation"])


@router.get("/incidents")
def get_map_incidents(
    min_lat: Optional[float] = Query(default=None),
    max_lat: Optional[float] = Query(default=None),
    min_lng: Optional[float] = Query(default=None),
    max_lng: Optional[float] = Query(default=None),
    center_lat: Optional[float] = Query(default=None),
    center_lng: Optional[float] = Query(default=None),
    radius_km: Optional[float] = Query(default=None, gt=0),
    category: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if None not in (min_lat, max_lat, min_lng, max_lng):
        validate_coordinates(min_lat, min_lng)
        validate_coordinates(max_lat, max_lng)
        if min_lat > max_lat or min_lng > max_lng:
            raise HTTPException(status_code=422, detail="Invalid bounding box: min must be <= max")

    if center_lat is not None and center_lng is not None:
        validate_coordinates(center_lat, center_lng)

    q = db.query(Incident)
    if None not in (min_lat, max_lat, min_lng, max_lng):
        q = q.filter(
            Incident.latitude >= min_lat,
            Incident.latitude <= max_lat,
            Incident.longitude >= min_lng,
            Incident.longitude <= max_lng,
        )
    if category and category.lower() != "all":
        q = q.filter(Incident.category == category.lower())

    rows = q.order_by(Incident.detected_at.desc()).all()
    if center_lat is not None and center_lng is not None and radius_km is not None:
        rows = [r for r in rows if haversine_km(center_lat, center_lng, r.latitude, r.longitude) <= radius_km]

    markers = [
        {
            "id": r.id,
            "incident_code": r.incident_code,
            "title": r.title,
            "category": r.category,
            "incident_type": r.incident_type,
            "severity": r.severity,
            "status": r.status,
            "confidence_score": r.confidence,
            "latitude": r.latitude,
            "longitude": r.longitude,
            "location_name": r.location_name,
            "image_path": r.image_url,
            "is_demo": r.is_demo,
            "detected_at": r.detected_at.isoformat() if r.detected_at else None,
        }
        for r in rows
    ]

    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [m["longitude"], m["latitude"]]},
                "properties": m,
            }
            for m in markers
        ],
    }

    return {"count": len(markers), "markers": markers, "geojson": geojson}
