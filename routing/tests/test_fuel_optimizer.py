import random
from dataclasses import dataclass
from unittest import TestCase

from routing.services.errors import NoFuelInRange
from routing.services.fuel_optimizer import drop_small_savings, plan_fuel_stops


@dataclass(frozen=True)
class Stop:
    mile: float
    price: float


def plan(stations, distance, **kwargs):
    return plan_fuel_stops(stations, distance, **{"range_miles": 500, "mpg": 10, **kwargs})


def summary(purchases):
    return [(p.station.mile, round(p.gallons, 2)) for p in purchases]


class FuelOptimizerTests(TestCase):
    def test_short_trip_buys_only_what_it_needs(self):
        self.assertEqual(summary(plan([Stop(0, 3.0)], 300)), [(0, 30)])

    def test_no_stop_when_the_starting_tank_is_enough(self):
        self.assertEqual(plan([Stop(100, 3.0)], 500, start_gallons=50), [])

    def test_buys_just_enough_to_reach_cheaper_fuel(self):
        self.assertEqual(summary(plan([Stop(0, 4.0), Stop(200, 3.0)], 600)), [(0, 20), (200, 40)])

    def test_fills_the_tank_before_more_expensive_fuel(self):
        self.assertEqual(summary(plan([Stop(0, 3.0), Stop(400, 4.0)], 700)), [(0, 50), (400, 20)])

    def test_skips_an_expensive_station(self):
        stations = [Stop(0, 3.5), Stop(200, 9.0), Stop(400, 3.0)]
        self.assertEqual(summary(plan(stations, 600)), [(0, 40), (400, 20)])

    def test_exactly_one_tank_is_reachable(self):
        self.assertEqual(summary(plan([Stop(0, 3.0), Stop(500, 4.0)], 1000)), [(0, 50), (500, 50)])

    def test_gap_longer_than_the_range_is_an_error(self):
        with self.assertRaisesRegex(NoFuelInRange, "mile 100 and mile 700"):
            plan([Stop(0, 4.0), Stop(100, 3.0), Stop(700, 3.0)], 900)

    def test_empty_tank_and_no_station_at_the_start_is_an_error(self):
        with self.assertRaises(NoFuelInRange):
            plan([Stop(50, 3.0)], 300)

    def test_starting_fuel_must_reach_the_first_station(self):
        with self.assertRaises(NoFuelInRange):
            plan([Stop(200, 3.0)], 600, start_gallons=10)

    def test_never_costs_more_than_the_best_possible_plan(self):
        rng = random.Random(7)
        solved = 0
        for _ in range(300):
            distance = rng.randint(5, 30)
            stations = [Stop(0, rng.randint(1, 9))]
            stations += [Stop(rng.randint(1, distance), rng.randint(1, 9)) for _ in range(rng.randint(0, 8))]
            start = rng.randint(0, 8)
            best = brute_force(stations, distance, tank=8, start=start)
            if best is None:
                with self.assertRaises(NoFuelInRange):
                    plan(stations, distance, range_miles=8, mpg=1, start_gallons=start)
            else:
                purchases = plan(stations, distance, range_miles=8, mpg=1, start_gallons=start)
                self.assertAlmostEqual(sum(p.cost for p in purchases), best)
                solved += 1
        self.assertGreater(solved, 100)  # make sure we really compared some


class SmallSavingsTests(TestCase):
    TRUCK = {"range_miles": 500, "mpg": 10}

    def test_skips_a_stop_that_saves_pennies(self):
        stations = [Stop(0, 3.00), Stop(100, 2.99)]
        self.assertEqual(len(plan(stations, 400)), 2)
        self.assertEqual(summary(drop_small_savings(stations, 400, min_saving=5, **self.TRUCK)), [(0, 40)])

    def test_keeps_a_stop_that_saves_real_money(self):
        stations = [Stop(0, 4.00), Stop(100, 3.00)]
        self.assertEqual(summary(drop_small_savings(stations, 400, min_saving=5, **self.TRUCK)), [(0, 10), (100, 30)])

    def test_keeps_a_stop_the_trip_needs(self):
        stations = [Stop(0, 3.00), Stop(400, 3.00)]
        self.assertEqual(len(drop_small_savings(stations, 800, min_saving=1000, **self.TRUCK)), 2)


def brute_force(stations, distance, tank, start):
    """Try every whole-gallon amount at every station. Slow, but obviously right."""
    price_at = {}
    for s in stations:
        price_at[s.mile] = min(s.price, price_at.get(s.mile, s.price))
    cheapest = {start: 0}  # fuel in tank -> least money spent so far
    for mile in range(distance + 1):
        if mile > 0:
            cheapest = {fuel - 1: cost for fuel, cost in cheapest.items() if fuel >= 1}
        if mile in price_at:
            topped_up = {}
            for fuel, cost in cheapest.items():
                for after in range(fuel, tank + 1):
                    total = cost + (after - fuel) * price_at[mile]
                    topped_up[after] = min(total, topped_up.get(after, total))
            cheapest = topped_up
    return min(cheapest.values(), default=None)
