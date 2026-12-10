from unittest import TestCase

from routing.management.commands.load_stations import cheapest_by_id
from routing.services.places import normalize_city
from routing.services.stations import StationIndex


class CorridorTests(TestCase):
    # A straight road along the equator, where one degree is about 69.1 miles.
    LINE = [[0, 0], [10, 0]]
    MILES = 690.9

    def find(self, lats, lons, corridor=10):
        index = StationIndex(range(len(lats)), lats, lons, [3.0] * len(lats))
        return index.along_route(self.LINE, self.MILES, corridor)

    def test_keeps_stations_near_the_road_only(self):
        found = self.find(lats=[0.1, 1.0], lons=[5, 5])
        self.assertEqual([s.station_id for s in found], [0])
        self.assertAlmostEqual(found[0].miles_off_route, 6.9, delta=0.5)

    def test_stations_are_in_driving_order_with_the_right_mile(self):
        found = self.find(lats=[0, 0], lons=[8, 2])
        self.assertEqual([s.station_id for s in found], [1, 0])
        self.assertAlmostEqual(found[0].mile, 138.2, delta=1)

    def test_ignores_stations_past_the_end(self):
        self.assertEqual(self.find(lats=[0], lons=[11]), [])

    def test_no_stations_at_all(self):
        self.assertEqual(self.find(lats=[], lons=[]), [])


class StartStationTests(TestCase):
    # Two stations near the start, 7 and 14 miles away, and the further one is cheaper.
    INDEX = StationIndex([1, 2], [0.1, 0.2], [0, 0], [4.0, 3.0])

    def test_cheapest_in_the_area(self):
        self.assertEqual(self.INDEX.for_start(0, 0, 25, 150).station_id, 2)

    def test_nearest_when_the_area_has_none(self):
        self.assertEqual(self.INDEX.for_start(1, 0, 25, 150).station_id, 2)

    def test_none_when_too_far(self):
        self.assertIsNone(self.INDEX.for_start(10, 0, 25, 150))


class DataCleaningTests(TestCase):
    def test_duplicate_station_keeps_the_lowest_price(self):
        rows = [
            {"OPIS Truckstop ID": "20", "Retail Price": "3.9"},
            {"OPIS Truckstop ID": "20", "Retail Price": "3.5"},
            {"OPIS Truckstop ID": "21", "Retail Price": "4.1"},
        ]
        best = cheapest_by_id(rows)
        self.assertEqual({k: v["Retail Price"] for k, v in best.items()}, {"20": "3.5", "21": "4.1"})

    def test_city_spellings_match(self):
        self.assertEqual(normalize_city("St. Louis"), normalize_city("Saint Louis"))
        self.assertEqual(normalize_city("De Forest"), normalize_city("DeForest"))
        self.assertEqual(normalize_city("Winston-Salem"), normalize_city("winston salem"))
