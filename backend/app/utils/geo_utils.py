import math
from fastapi import HTTPException


def validate_coordinates(latitude: float, longitude: float) -> None:
    if not (-90.0 <= latitude <= 90.0):
        raise HTTPException(
            status_code=422,
            detail=f"Invalid latitude {latitude}. Must be between -90 and 90.",
        )
    if not (-180.0 <= longitude <= 180.0):
        raise HTTPException(
            status_code=422,
            detail=f"Invalid longitude {longitude}. Must be between -180 and 180.",
        )


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))
