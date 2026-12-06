from math import asin, atan2, cos, radians, sin, sqrt

from app.models import WaterSource

EARTH_RADIUS_METERS = 6_371_000
DUPLICATE_DISTANCE_METERS = 50


def _normalized_name(name: str) -> str:
    return " ".join(name.split()).casefold()


def _distance_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    lat1_rad, lat2_rad = radians(lat1), radians(lat2)
    delta_lat = radians(lat2 - lat1)
    delta_lng = radians(lng2 - lng1)
    haversine = (
        sin(delta_lat / 2) ** 2
        + cos(lat1_rad) * cos(lat2_rad) * sin(delta_lng / 2) ** 2
    )
    central_angle = 2 * atan2(sqrt(haversine), sqrt(max(0.0, 1 - haversine)))
    return EARTH_RADIUS_METERS * central_angle


def find_duplicate_source(
    nama: str,
    tipe: str,
    region_id: int,
    lat: float | None,
    lng: float | None,
) -> WaterSource | None:
    normalized_name = _normalized_name(nama)
    candidates = (
        WaterSource.query.filter_by(region_id=region_id)
        .order_by(WaterSource.id)
        .all()
    )
    for source in candidates:
        if _normalized_name(source.nama) == normalized_name:
            return source
        if (
            source.tipe == tipe
            and lat is not None
            and lng is not None
            and source.lat is not None
            and source.lng is not None
            and _distance_meters(lat, lng, source.lat, source.lng)
            <= DUPLICATE_DISTANCE_METERS + 1e-9
        ):
            return source
    return None
