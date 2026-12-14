from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.test import TestCase

from routing.models import FuelStation, Place
from routing.services import places, stations

# A made-up straight road of about 691 miles between two made-up towns.
OSRM_REPLY = {
    "code": "Ok",
    "routes": [
        {
            "distance": 690.9 * 1609.344,
            "duration": 10 * 3600,
            "geometry": {"coordinates": [[-100, 0], [-95, 0], [-90, 0]]},
        }
    ],
}


class RouteApiTests(TestCase):
    """The routing service is always faked, so the tests never use the internet."""

    @classmethod
    def setUpTestData(cls):
        for key, lon in (("westtown", -100), ("easttown", -90)):
            Place.objects.create(city_key=key, city=key.title(), state="KS", lat=0, lon=lon)
        for opis_id, lon, price in ((1, -100, 4.0), (2, -97, 3.0)):
            FuelStation.objects.create(
                opis_id=opis_id, name=f"Stop {opis_id}", address="I-70", city="X", state="KS",
                price=price, lat=0, lon=lon,
            )

    def setUp(self):
        cache.clear()
        places._place_vectors.cache_clear()
        stations.get_index.cache_clear()
        patcher = patch("routing.services.directions.requests.get", return_value=Mock(json=lambda: OSRM_REPLY))
        self.get = patcher.start()
        self.addCleanup(patcher.stop)

    def plan(self, start="West Town, KS", finish="East Town, KS", **extra):
        body = {"start": start, "finish": finish, **extra}
        return self.client.post("/api/route/", body, content_type="application/json")

    def test_returns_route_stops_and_total_cost(self):
        data = self.plan().json()
        self.assertEqual([s["name"] for s in data["fuel_stops"]], ["Stop 1", "Stop 2"])
        self.assertAlmostEqual(data["total_gallons"], 69.09, delta=0.02)
        # About 20.7 gallons at $4 to reach the cheaper station, then 48.4 at $3.
        self.assertAlmostEqual(data["total_fuel_cost"], 228.0, delta=0.5)
        self.assertEqual(data["route"]["type"], "LineString")
        self.assertIn("/map/?start=West+Town", data["map_url"])

    def test_calls_the_routing_api_once_and_then_uses_the_cache(self):
        self.assertEqual(self.plan().json()["routing_api_calls"], 1)
        self.assertEqual(self.plan().json()["routing_api_calls"], 0)
        self.assertEqual(self.get.call_count, 1)

    def test_accepts_coordinates(self):
        self.assertEqual(self.plan(start="0,-100", finish="0,-90").status_code, 200)

    def test_rejects_places_outside_the_usa(self):
        for start in ("Toronto, ON", "51.5,-0.12", "nonsense"):
            with self.subTest(start=start):
                response = self.plan(start=start)
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.json())
        self.get.assert_not_called()

    def test_missing_field(self):
        response = self.client.post("/api/route/", {"start": "West Town, KS"}, content_type="application/json")
        self.assertEqual(response.status_code, 400)

    def test_tank_bigger_than_the_truck_is_rejected(self):
        self.assertEqual(self.plan(start_gallons=51).status_code, 400)

    def test_gap_without_fuel(self):
        FuelStation.objects.filter(opis_id=2).delete()
        response = self.plan()
        self.assertEqual(response.status_code, 422)
        self.assertIn("No reachable fuel station", response.json()["error"])

    def test_routing_service_down(self):
        self.get.side_effect = requests.Timeout
        self.assertEqual(self.plan().status_code, 502)

    def test_start_far_from_any_station(self):
        # Move the start station away: the truck must leave with enough fuel to reach Stop 2,
        # about 207 miles away, and that fuel is charged at Stop 2's price.
        FuelStation.objects.filter(opis_id=1).delete()
        data = self.plan().json()
        self.assertEqual([s["name"] for s in data["fuel_stops"]], ["Stop 2"])
        self.assertAlmostEqual(data["starting_fuel"]["gallons"], 20.7, delta=0.1)
        self.assertEqual(data["starting_fuel"]["price_per_gallon"], 3.0)
        self.assertAlmostEqual(data["total_fuel_cost"], 69.09 * 3.0, delta=0.5)
        self.assertTrue(data["notes"])

    def test_reports_the_lowest_possible_cost(self):
        data = self.plan().json()
        self.assertLessEqual(data["lowest_possible_cost"], data["total_fuel_cost"])
        self.assertEqual(data["detour_miles"], 0)

    def test_map_page(self):
        response = self.client.get("/map/", {"start": "West Town, KS", "finish": "East Town, KS"})
        self.assertContains(response, "Stop 2")
