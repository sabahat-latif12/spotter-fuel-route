"""One-off: build data/places.csv (US city -> lat/lon) from two free datasets.

    python scripts/build_places.py <gazetteer_places.txt> <geonames_postal_US.txt>

* US Census Gazetteer "places" (public domain) is the main source.
* GeoNames US postal codes (CC BY 4.0) fills in unincorporated towns.

The result is committed, so nobody needs to run this again to use the app.
"""

import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from routing.services.places import normalize_city  # noqa: E402

SUFFIX = re.compile(
    r"( city and borough| consolidated government| metropolitan government"
    r"| unified government| metro government| municipality| city| town"
    r"| village| borough| CDP)?( \(balance\))?$"
)


def main(gazetteer, postal):
    places = {}

    rows = [[c.strip() for c in line.split("\t")] for line in open(gazetteer, encoding="utf-8")][1:]
    # Same name twice in a state: prefer a real municipality over a CDP, then the larger one.
    rows.sort(key=lambda r: (r[3].endswith("CDP"), -int(r[6])))
    for r in rows:
        name = SUFFIX.sub("", r[3])
        places.setdefault((normalize_city(name), r[0]), (name, r[10], r[11]))

    for line in open(postal, encoding="utf-8"):
        r = line.rstrip("\n").split("\t")
        if r[4]:
            places.setdefault((normalize_city(r[2]), r[4]), (r[2], r[9], r[10]))

    out = Path(__file__).resolve().parent.parent / "data" / "places.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["city_key", "state", "city", "lat", "lon"])
        for (key, state), (name, lat, lon) in sorted(places.items(), key=lambda p: (p[0][1], p[0][0])):
            writer.writerow([key, state, name, f"{float(lat):.5f}", f"{float(lon):.5f}"])
    print(f"{len(places)} places written to {out}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
