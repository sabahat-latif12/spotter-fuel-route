import csv

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from routing.models import FuelStation, Place
from routing.services import places, stations
from routing.services.places import normalize_city

CANADA = {"AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"}


class Command(BaseCommand):
    help = "Load US places and fuel stations from the data folder. Safe to run again."

    @transaction.atomic
    def handle(self, *args, **options):
        coords = self._load_places()
        self._load_stations(coords)
        places._place_vectors.cache_clear()
        stations.get_index.cache_clear()

    def _load_places(self):
        with open(settings.DATA_DIR / "places.csv", encoding="utf-8") as fh:
            rows = [Place(**{**r, "lat": float(r["lat"]), "lon": float(r["lon"])}) for r in csv.DictReader(fh)]
        Place.objects.all().delete()
        Place.objects.bulk_create(rows, batch_size=2000)
        self.stdout.write(f"{len(rows)} places loaded")
        return {(p.city_key, p.state): (p.lat, p.lon) for p in rows}

    def _load_stations(self, coords):
        with open(settings.DATA_DIR / "fuel-prices.csv", encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))

        best, canadian, unplaced = cheapest_by_id(rows), 0, 0
        found = []
        for row in best.values():
            city, state = row["City"].strip(), row["State"].strip()
            if state in CANADA:
                canadian += 1
                continue
            position = coords.get((normalize_city(city), state))
            if position is None:
                unplaced += 1
                continue
            found.append(
                FuelStation(
                    opis_id=int(row["OPIS Truckstop ID"]),
                    name=row["Truckstop Name"].strip(),
                    address=" ".join(row["Address"].split()),
                    city=city,
                    state=state,
                    price=float(row["Retail Price"]),
                    lat=position[0],
                    lon=position[1],
                )
            )
        FuelStation.objects.all().delete()
        FuelStation.objects.bulk_create(found, batch_size=2000)
        self.stdout.write(
            self.style.SUCCESS(
                f"{len(found)} stations loaded from {len(rows)} rows "
                f"({len(rows) - len(best)} duplicates merged, {canadian} in Canada skipped, "
                f"{unplaced} with an unknown city skipped)"
            )
        )


def cheapest_by_id(rows):
    """The file lists some stations more than once. Keep each station's lowest price."""
    best = {}
    for row in rows:
        key = row["OPIS Truckstop ID"]
        if key not in best or float(row["Retail Price"]) < float(best[key]["Retail Price"]):
            best[key] = row
    return best
