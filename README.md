# Fuel Route API

Give it a start and a finish in the USA. It returns the driving route, the cheapest places to
refuel along the way, and what the fuel will cost. Built with Django 6.1.

The truck goes 500 miles on a tank and gets 10 miles per gallon.

## Run it

Needs Python 3.12 or newer. No API keys.

```bash
python3.12 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
python manage.py migrate && python manage.py load_stations
python manage.py runserver
```

Run the tests with `python manage.py test`. They never use the internet.

## Use it

```bash
curl -X POST http://localhost:8000/api/route/ \
  -H "Content-Type: application/json" \
  -d '{"start": "New York, NY", "finish": "Los Angeles, CA"}'
```

| Field | | |
|---|---|---|
| `start`, `finish` | required | `"City, ST"` or `"lat,lon"` |
| `start_gallons` | optional | Fuel already in the tank, 0 to 50. Default 0, so the total covers the whole trip. |

Shortened reply:

```json
{
  "map_url": "http://localhost:8000/map/?start=New+York%2C+NY&finish=Los+Angeles%2C+CA&start_gallons=0.0",
  "distance_miles": 2810.5,
  "total_fuel_cost": 858.44,
  "lowest_possible_cost": 852.52,
  "fuel_stops": [
    {"name": "BOLLA MARKET", "city": "Elizabeth", "state": "NJ", "mile": 0.0,
     "price_per_gallon": 3.099, "gallons": 7.21, "cost": 22.35}
  ],
  "routing_api_calls": 1,
  "route": {"type": "LineString", "coordinates": [[-73.94, 40.66]]}
}
```

Open `map_url` in a browser to see the route and the stops on a map. There is also a
[Postman collection](postman_collection.json).

| Status | Meaning |
|---|---|
| 400 | A place wasn't found in the USA, or a field is wrong |
| 422 | There is a stretch longer than the truck's range with no station |
| 502 | The routing service failed |

## How it works

1. **Find the two places.** Looked up in a local table of US towns, so no API call.
2. **Get the route.** One call to [OSRM](https://project-osrm.org), saved for 24 hours.
3. **Find stations near the road.** Anything within 10 miles of the route, with how far along it is.
4. **Choose the stops.** See below.

### Choosing the stops

At each station, look at every station within one full tank ahead:

- If one is as cheap or cheaper, buy just enough to reach it. No reason to carry expensive fuel past
  cheaper fuel.
- If not, this is the cheapest place around, so fill up and drive to the cheapest one in range.

This gives the lowest possible fuel cost. The tests check it against a brute-force search on 300
random trips.

The cheapest plan on paper also stops for a fraction of a gallon to save a few cents, which no driver
would do. So a second step drops any stop that saves less than $5. New York to Los Angeles then needs
8 stops instead of 21, for about $6 more. The reply shows both totals (`total_fuel_cost` and
`lowest_possible_cost`) and says what skipping stops cost in `notes`.

### Where the trip starts

The truck starts empty and fills up at the cheapest station within 25 miles of the start. Some big
cities, like San Francisco and Houston, have no station in the price file. Then the truck leaves with
just enough fuel to reach the first station on the route, and that fuel is charged at that station's
price (`starting_fuel`). So the total always covers the whole trip.

### Speed

The first request for a trip takes 1 to 2 seconds, nearly all of it waiting for the free OSRM server,
which is sometimes slower. The same trip again takes about 0.03 seconds.

Stations are kept in memory as points on a sphere, so checking thousands of them against a route is a
single matrix multiplication.

## What I found in the price file

- **No coordinates.** I place each station at its city, using free US Census and GeoNames data that is
  saved in this repo. All 6,626 US stations get a location.
- **Duplicates.** 8,151 rows but 6,738 stations. I keep the lowest price for each one.
- **Canada.** 112 stations are Canadian, so they are skipped.
- **Missing cities.** Some big cities, like Houston and San Francisco, have no station nearby. See
  "Where the trip starts" above.

## Limits

- A station can be a few miles from where the map shows it, because it is placed by city.
- The drive off the highway to a station isn't added to the distance or the cost. Each stop shows an
  estimate (`detour_miles`, there and back), and the reply adds them up. Coast to coast it is about 60
  miles, roughly 2% extra fuel.
- OSRM gives car routes. It doesn't know about low bridges or truck-only rules.

In production I would geocode the exact addresses, use a truck routing service, and store the cache in
Redis so every server shares it.

## Credits

Routes: OSRM. Map: OpenStreetMap. Town locations: US Census Gazetteer and
[GeoNames](https://www.geonames.org) (CC BY 4.0).
