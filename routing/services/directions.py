"""The only place in the project that talks to an external API."""

from dataclasses import dataclass

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import RoutingServiceError
from .geo import METERS_PER_MILE

CACHE_SECONDS = 60 * 60 * 24


@dataclass(frozen=True)
class Route:
    distance_miles: float
    duration_hours: float
    coordinates: list  # [[lon, lat], ...] in driving order
    from_cache: bool = False


def get_route(start, finish):
    """Driving route between two Locations. One API call, or none if we have it cached."""
    key = f"route:{start.lat:.4f}:{start.lon:.4f}:{finish.lat:.4f}:{finish.lon:.4f}"
    cached = cache.get(key)
    if cached:
        return Route(**cached, from_cache=True)

    data = _fetch(start, finish)
    cache.set(key, data, CACHE_SECONDS)
    return Route(**data)


def _fetch(start, finish):
    url = f"{settings.OSRM_URL}/route/v1/driving/{start.lon},{start.lat};{finish.lon},{finish.lat}"
    try:
        response = requests.get(
            url,
            params={"overview": "full", "geometries": "geojson"},
            headers={"User-Agent": "fuel-route-api/1.0"},
            timeout=settings.ROUTING_TIMEOUT_SECONDS,
        )
        body = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise RoutingServiceError("The routing service is not responding. Please try again.") from exc

    if body.get("code") != "Ok":
        raise RoutingServiceError(f"No driving route found: {body.get('message', body.get('code', 'unknown error'))}")

    route = body["routes"][0]
    return {
        "distance_miles": route["distance"] / METERS_PER_MILE,
        "duration_hours": route["duration"] / 3600,
        "coordinates": route["geometry"]["coordinates"],
    }
