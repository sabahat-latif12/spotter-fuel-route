"""Find the fuel stations near a route and work out how far along it they are."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from .geo import EARTH_RADIUS_MILES, cumulative_miles, miles_from_dot, unit_vectors

SAMPLE_SPACING_MILES = 1.0


@dataclass(frozen=True)
class Candidate:
    """A station that could be used on this trip."""

    mile: float  # distance from the start of the route
    price: float
    station_id: int
    miles_off_route: float


class StationIndex:
    """Every station held in memory as 3D vectors, so a search is one matrix multiplication."""

    def __init__(self, ids, lats, lons, prices):
        self.ids = np.asarray(ids)
        self.prices = np.asarray(prices, dtype=float)
        self.vectors = unit_vectors(np.asarray(lats, dtype=float), np.asarray(lons, dtype=float))

    def along_route(self, coordinates, distance_miles, corridor_miles):
        """Stations within corridor_miles of the route, in driving order."""
        lon, lat = np.asarray(coordinates, dtype=float).T
        line = unit_vectors(lat, lon)
        miles = cumulative_miles(line)
        if len(self.ids) == 0 or miles[-1] == 0:
            return []

        # Resample to roughly one point per mile: plenty for a corridor several miles
        # wide, and far fewer points than the full route line.
        targets = np.linspace(0, miles[-1], max(2, int(miles[-1] / SAMPLE_SPACING_MILES) + 1))
        sampled = np.column_stack([np.interp(targets, miles, line[:, axis]) for axis in range(3)])
        sampled /= np.linalg.norm(sampled, axis=1, keepdims=True)

        # Cheap first pass: drop stations outside the box around the route.
        pad = 2 * corridor_miles / EARTH_RADIUS_MILES
        inside = ((self.vectors >= sampled.min(axis=0) - pad) & (self.vectors <= sampled.max(axis=0) + pad)).all(axis=1)
        nearby = np.flatnonzero(inside)

        dots = self.vectors[nearby] @ sampled.T
        closest = dots.argmax(axis=1)
        off_route = miles_from_dot(dots[np.arange(len(nearby)), closest])

        # Our straight-line sum is slightly shorter than the road distance, so scale to match.
        scale = distance_miles / miles[-1]
        found = [
            Candidate(float(targets[c] * scale), float(self.prices[i]), int(self.ids[i]), float(d))
            for i, c, d in zip(nearby, closest, off_route)
            if d <= corridor_miles
        ]
        return sorted(found, key=lambda s: (s.mile, s.price))

    def for_start(self, lat, lon, area_miles, max_miles):
        """Where the truck fills up before leaving: the cheapest station in the area.

        Some big cities have no station in the price file. Then we use the price at the
        nearest station instead, as long as it is within max_miles.
        """
        if len(self.ids) == 0:
            return None
        distance = miles_from_dot(self.vectors @ unit_vectors([lat], [lon])[0])
        local = np.flatnonzero(distance <= area_miles)
        i = local[self.prices[local].argmin()] if len(local) else distance.argmin()
        if distance[i] > max_miles:
            return None
        return Candidate(0.0, float(self.prices[i]), int(self.ids[i]), float(distance[i]))


@lru_cache(maxsize=1)
def get_index():
    from routing.models import FuelStation

    rows = list(FuelStation.objects.values_list("pk", "lat", "lon", "price"))
    ids, lats, lons, prices = zip(*rows) if rows else ((), (), (), ())
    return StationIndex(ids, lats, lons, prices)
