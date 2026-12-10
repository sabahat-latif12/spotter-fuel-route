"""Turn what the user typed ("Dallas, TX" or "32.78,-96.80") into coordinates.

The lookup is a local table of US places, so it costs no API call, and anything
that is not in the USA is rejected.
"""

import re
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from .errors import LocationNotFound
from .geo import miles_from_dot, unit_vectors

# A lat/lon further than this from every US town is treated as outside the USA.
MAX_MILES_FROM_US_PLACE = 40

LAT_LON = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")

ABBREVIATIONS = {"st": "saint", "ste": "sainte", "ft": "fort", "mt": "mount"}

STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "district of columbia": "DC",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID", "illinois": "IL",
    "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
    "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR",
    "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD",
    "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA",
    "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}


@dataclass(frozen=True)
class Location:
    label: str
    lat: float
    lon: float


def normalize_city(name):
    """"St. Louis", "Saint Louis" and "ST LOUIS" must all give the same key."""
    words = re.sub(r"[.'’]", "", name.lower()).replace("-", " ").split()
    if words:
        words[0] = ABBREVIATIONS.get(words[0], words[0])
    return "".join(words)  # no spaces, so "De Forest" == "DeForest"


def resolve(text):
    match = LAT_LON.match(text)
    if match:
        return _from_coordinates(float(match[1]), float(match[2]))
    return _from_city(text)


def _from_city(text):
    from routing.models import Place

    parts = [p.strip() for p in text.split(",")]
    if parts and parts[-1].lower() in {"usa", "us", "united states"}:
        parts.pop()
    if len(parts) != 2:
        raise LocationNotFound(f"Could not read '{text}'. Use 'City, ST' (e.g. 'Dallas, TX') or 'lat,lon'.")

    city, state = parts
    state = STATES.get(state.lower(), state.upper())
    place = Place.objects.filter(city_key=normalize_city(city), state=state).first()
    if place is None:
        raise LocationNotFound(f"Could not find '{text}' in the USA. Check the spelling, or send 'lat,lon'.")
    return Location(str(place), place.lat, place.lon)


def _from_coordinates(lat, lon):
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise LocationNotFound(f"'{lat},{lon}' is not a valid latitude and longitude.")
    nearest = miles_from_dot((_place_vectors() @ unit_vectors([lat], [lon])[0]).max())
    if nearest > MAX_MILES_FROM_US_PLACE:
        raise LocationNotFound(f"'{lat},{lon}' is not in the USA.")
    return Location(f"{lat}, {lon}", lat, lon)


@lru_cache(maxsize=1)
def _place_vectors():
    from routing.models import Place

    coords = np.array(list(Place.objects.values_list("lat", "lon")), dtype=float).reshape(-1, 2)
    return unit_vectors(coords[:, 0], coords[:, 1])
