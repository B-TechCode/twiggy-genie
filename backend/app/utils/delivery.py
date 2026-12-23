from math import atan2, cos, radians, sin, sqrt, ceil
from decimal import Decimal


CITY_CENTERS = {
    "Bengaluru": (Decimal("12.9716"), Decimal("77.5946")),
    "Mumbai": (Decimal("19.0760"), Decimal("72.8777")),
    "Delhi": (Decimal("28.6139"), Decimal("77.2090")),
    "Hyderabad": (Decimal("17.3850"), Decimal("78.4867")),
    "Chennai": (Decimal("13.0827"), Decimal("80.2707")),
    "Pune": (Decimal("18.5204"), Decimal("73.8567")),
}


def haversine_km(
    lat1: Decimal | float,
    lng1: Decimal | float,
    lat2: Decimal | float,
    lng2: Decimal | float,
) -> float:
    a_lat, a_lng, b_lat, b_lng = map(
        radians,
        (
            float(lat1),
            float(lng1),
            float(lat2),
            float(lng2),
        ),
    )
    d_lat = b_lat - a_lat
    d_lng = b_lng - a_lng
    h = sin(d_lat / 2) ** 2 + cos(a_lat) * cos(b_lat) * sin(d_lng / 2) ** 2
    return 6371.0 * 2 * atan2(sqrt(h), sqrt(1 - h))


def calculate_eta_minutes(
    prep_minutes: int | None,
    restaurant_lat: Decimal | float | None,
    restaurant_lng: Decimal | float | None,
    user_lat: Decimal | float | None,
    user_lng: Decimal | float | None,
    delivery_speed_kmh: float = 30.0,
) -> dict:
    if (
        restaurant_lat is None
        or restaurant_lng is None
        or user_lat is None
        or user_lng is None
    ):
        distance_km = 0.0
    else:
        distance_km = haversine_km(
            restaurant_lat,
            restaurant_lng,
            user_lat,
            user_lng,
        )
    travel_minutes = ceil(distance_km / delivery_speed_kmh * 60) if distance_km else 0
    preparation = max(0, prep_minutes or 0)
    return {
        "distance_km": round(distance_km, 2),
        "travel_minutes": travel_minutes,
        "preparation_minutes": preparation,
        "eta_minutes": preparation + travel_minutes,
    }
