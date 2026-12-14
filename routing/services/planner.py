"""Ties the steps together: locations -> route -> nearby stations -> cheapest fuel plan."""

from django.conf import settings

from routing.models import FuelStation

from . import directions, places, stations
from .fuel_optimizer import drop_small_savings, plan_fuel_stops, total_cost

MAX_LINE_POINTS = 1500


def plan_trip(start_text, finish_text, start_gallons=0.0):
    tank_gallons = settings.TRUCK_RANGE_MILES / settings.TRUCK_MPG
    start, finish = places.resolve(start_text), places.resolve(finish_text)
    route = directions.get_route(start, finish)

    index = stations.get_index()
    candidates = index.along_route(route.coordinates, route.distance_miles, settings.CORRIDOR_MILES)

    # The truck fills up before leaving if a station is close to the start.
    origin = index.for_start(start.lat, start.lon, settings.ORIGIN_AREA_MILES, settings.ORIGIN_AREA_MILES)
    if origin:
        candidates = [origin] + [c for c in candidates if c.station_id != origin.station_id]

    notes = []
    starting_fuel = None
    if origin is None:
        # Some cities have no station in the price file. Then the truck must already hold enough
        # fuel to reach the first station on the route. We charge for that fuel too, at that
        # station's price, so the total still covers the whole trip.
        reach = candidates[0] if candidates else index.for_start(start.lat, start.lon, 0, float("inf"))
        miles = candidates[0].mile if candidates else route.distance_miles
        gallons = min(miles / settings.TRUCK_MPG, tank_gallons) - start_gallons
        if reach and gallons > 0:
            start_gallons += gallons
            starting_fuel = {
                "gallons": round(gallons, 2),
                "price_per_gallon": round(reach.price, 3),
                "cost": round(gallons * reach.price, 2),
                "priced_at": _name(reach.station_id),
            }
            notes.append(
                f"No station in the price file is within {settings.ORIGIN_AREA_MILES} miles of the start, so the "
                f"truck leaves with enough fuel to reach the first one, {miles:.0f} miles away. That fuel is "
                f"counted at that station's price."
            )

    truck = dict(range_miles=settings.TRUCK_RANGE_MILES, mpg=settings.TRUCK_MPG, start_gallons=start_gallons)
    purchases = drop_small_savings(
        candidates, route.distance_miles, min_saving=settings.MIN_SAVING_PER_STOP, **truck
    )
    extra = starting_fuel["cost"] if starting_fuel else 0
    lowest = total_cost(plan_fuel_stops(candidates, route.distance_miles, **truck)) + extra
    total = total_cost(purchases) + extra
    if total - lowest >= 0.01:
        notes.append(
            f"Stops that save less than ${settings.MIN_SAVING_PER_STOP} each are skipped, which adds "
            f"${total - lowest:.2f} to the trip. The cheapest possible plan is in lowest_possible_cost."
        )

    details = FuelStation.objects.in_bulk([p.station.station_id for p in purchases])
    stops = [_describe(p, details[p.station.station_id]) for p in purchases]
    return {
        "start": vars(start),
        "finish": vars(finish),
        "distance_miles": round(route.distance_miles, 1),
        "duration_hours": round(route.duration_hours, 1),
        "fuel_stops": stops,
        "total_gallons": round(sum(s["gallons"] for s in stops) + (starting_fuel or {}).get("gallons", 0), 2),
        "total_fuel_cost": round(total, 2),
        "lowest_possible_cost": round(lowest, 2),
        "starting_fuel": starting_fuel,
        "detour_miles": round(sum(s["detour_miles"] for s in stops), 1),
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
        # There and back, not included in distance_miles. Approximate: stations are placed by city.
        "detour_miles": round(2 * purchase.station.miles_off_route, 1),
        "price_per_gallon": round(station.price, 3),
        "gallons": round(purchase.gallons, 2),
        "cost": round(purchase.cost, 2),
    }


def _name(station_id):
    station = FuelStation.objects.get(pk=station_id)
    return f"{station.name}, {station.city}, {station.state}"


def _thin(coordinates):
    """Fewer points so the response stays small. Always keeps the first and last."""
    step = max(1, -(-len(coordinates) // MAX_LINE_POINTS))
    thinned = coordinates[::step]
    if thinned[-1] != coordinates[-1]:
        thinned.append(coordinates[-1])
    return thinned
