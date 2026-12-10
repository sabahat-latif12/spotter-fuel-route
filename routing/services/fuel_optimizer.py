"""Decide where to refuel and how much to buy, for the lowest total cost.

This is the "gas station problem". The truck can't hold more than one tank, so the
greedy rule below is optimal (the tests check it against a brute-force search):

  Standing at a station, look at every station within one full tank ahead.
    * If one of them is as cheap or cheaper, buy just enough to reach the first such
      station. There is no reason to carry expensive fuel past cheaper fuel.
    * Otherwise we are at the cheapest place for the next full tank, so fill up and
      drive to the cheapest station in range.

The finish line counts as a station with free fuel, so the truck never buys more
than it needs to arrive.
"""

from dataclasses import dataclass
from itertools import takewhile

from .errors import NoFuelInRange

EPSILON = 1e-9


@dataclass(frozen=True)
class Purchase:
    station: object  # the Candidate we stopped at
    gallons: float

    @property
    def cost(self):
        return self.gallons * self.station.price


@dataclass(frozen=True)
class _Node:
    mile: float
    price: float
    station: object = None


def plan_fuel_stops(stations, distance_miles, *, range_miles, mpg, start_gallons=0.0):
    """Cheapest list of Purchases that gets the truck to the finish.

    stations: objects with .mile and .price. If start_gallons is 0 there must be one at mile 0.
    """
    tank_gallons = range_miles / mpg
    usable = sorted((s for s in stations if 0 <= s.mile <= distance_miles), key=lambda s: (s.mile, s.price))
    # The start has no fuel of its own, so its price is infinite: anything is cheaper.
    nodes = [_Node(0.0, float("inf"))]
    nodes += [_Node(s.mile, s.price, s) for s in usable]
    nodes.append(_Node(distance_miles, 0.0))

    purchases = []
    fuel = min(start_gallons, tank_gallons)
    here = 0
    finish = len(nodes) - 1

    while here != finish:
        node = nodes[here]
        in_range = list(
            takewhile(lambda i: nodes[i].mile - node.mile <= range_miles + EPSILON, range(here + 1, len(nodes)))
        )
        if not in_range:
            raise _gap_error(node.mile, nodes[here + 1].mile, range_miles)

        target = next((i for i in in_range if nodes[i].price <= node.price), None)
        needed = tank_gallons
        if target is not None:
            needed = (nodes[target].mile - node.mile) / mpg
        else:
            # Cheapest ahead. On a tie take the furthest, to make fewer stops.
            target = min(in_range, key=lambda i: (nodes[i].price, -nodes[i].mile))

        buy = max(0.0, needed - fuel)
        if buy > EPSILON:
            if node.station is None:
                raise _gap_error(node.mile, nodes[target].mile, fuel * mpg)
            purchases.append(Purchase(node.station, buy))
            fuel += buy

        fuel -= (nodes[target].mile - node.mile) / mpg
        here = target

    return purchases


def drop_small_savings(stations, distance_miles, *, min_saving, **truck):
    """Same plan with fewer stops: a stop has to save at least min_saving dollars.

    The pure cheapest plan will stop for a gallon or two to save a few cents. No driver
    would do that, so we try leaving each stop out, smallest purchase first, and keep it
    out if the trip costs less than min_saving extra. Only the stations in the cheapest plan
    are used from here on, so a dropped stop isn't just swapped for the one next door.
    """
    best = plan_fuel_stops(stations, distance_miles, **truck)
    stations = [p.station for p in best]
    dropped = True
    while dropped:
        dropped = False
        for purchase in sorted(best, key=lambda p: p.gallons):
            fewer = [s for s in stations if s != purchase.station]
            try:
                candidate = plan_fuel_stops(fewer, distance_miles, **truck)
            except NoFuelInRange:
                continue  # we can't finish without this stop
            if total_cost(candidate) - total_cost(best) < min_saving:
                stations, best, dropped = fewer, candidate, True
                break
    return best


def total_cost(purchases):
    return sum(p.cost for p in purchases)


def _gap_error(from_mile, to_mile, reach_miles):
    return NoFuelInRange(
        f"No reachable fuel station between mile {from_mile:.0f} and mile {to_mile:.0f}: "
        f"the truck can only drive {reach_miles:.0f} miles from there."
    )
