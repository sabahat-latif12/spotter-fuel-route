"""Ties the steps together: locations -> route -> nearby stations -> cheapest fuel plan."""

from django.conf import settings

from routing.models import FuelStation

from . import directions, places, stations
from .fuel_optimizer import drop_small_savings

MAX_LINE_POINTS = 1500


def plan_trip(start_text, finish_text, start_gallons=0.0):
    start, finish = places.resolve(start_text), places.resolve(finish_text)
    route = directions.get_route(start, finish)

    index = stations.get_index()
    candidates = index.along_route(route.coordinates, route.distance_miles, settings.CORRIDOR_MILES)

    # A truck that starts empty has to fill up somewhere near the start. One that already has
    # fuel may still do so, but only if there really is a station in the area.
    max_miles = settings.ORIGIN_AREA_MILES if start_gallons else settings.ORIGIN_FALLBACK_MILES
    origin = index.for_start(start.lat, start.lon, settings.ORIGIN_AREA_MILES, max_miles)
    if origin:
        candidates = [origin] + [c for c in candidates if c.station_id != origin.station_id]

    purchases = drop_small_savings(
        candidates,
        route.distance_miles,
        min_saving=settings.MIN_SAVING_PER_STOP,
        range_miles=settings.TRUCK_RANGE_MILES,
        mpg=settings.TRUCK_MPG,
        start_gallons=start_gallons,
    )

    notes = []
    if any(p.station.mile == 0 and p.station.miles_off_route > settings.ORIGIN_AREA_MILES for p in purchases):
        notes.append(
            f"The price file has no station within {settings.ORIGIN_AREA_MILES} miles of the start, so the "
            f"first fill-up uses the price at the nearest one, {origin.miles_off_route:.0f} miles away."
        )

    details = FuelStation.objects.in_bulk([p.station.station_id for p in purchases])
    stops = [_describe(p, details[p.station.station_id]) for p in purchases]
    return {
        "start": vars(start),
        "finish": vars(finish),
        "distance_miles": round(route.distance_miles, 1),
        "duration_hours": round(route.duration_hours, 1),
        "fuel_stops": stops,
        "total_gallons": round(sum(s["gallons"] for s in stops), 2),
        "total_fuel_cost": round(sum(s["cost"] for s in stops), 2),
        "start_gallons": start_gallons,
        "notes": notes,
        "routing_api_calls": 0 if route.from_cache else 1,
        "route": {"type": "LineString", "coordinates": _thin(route.coordinates)},
    }


def _describe(purchase, station):
    return {
        "name": station.name,
        "address": station.address,
        "city": station.city,
        "state": station.state,
        "lat": station.lat,
        "lon": station.lon,
        "mile": round(purchase.station.mile, 1),
        "miles_off_route": round(purchase.station.miles_off_route, 1),
        "price_per_gallon": round(station.price, 3),
        "gallons": round(purchase.gallons, 2),
        "cost": round(purchase.cost, 2),
    }


def _thin(coordinates):
    """Fewer points so the response stays small. Always keeps the first and last."""
    step = max(1, -(-len(coordinates) // MAX_LINE_POINTS))
    thinned = coordinates[::step]
    if thinned[-1] != coordinates[-1]:
        thinned.append(coordinates[-1])
    return thinned
