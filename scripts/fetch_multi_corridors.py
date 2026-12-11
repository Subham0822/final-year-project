"""Freeze public road, charger-listing and 2025 weather inputs for diverse Indian corridors.

This is a bounded research download. It does not collect measured trip, queue,
price or charger-availability outcomes. Run once; training reads frozen files.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CORRIDORS = {
    "bengaluru-chennai": ((12.9716, 77.5946), (13.0827, 80.2707)),
    "bengaluru-coimbatore": ((12.9716, 77.5946), (11.0168, 76.9558)),
    "chennai-madurai": ((13.0827, 80.2707), (9.9252, 78.1198)),
    "kochi-bengaluru": ((9.9312, 76.2673), (12.9716, 77.5946)),
    "bengaluru-mangaluru": ((12.9716, 77.5946), (12.9141, 74.8560)),
    "chennai-coimbatore": ((13.0827, 80.2707), (11.0168, 76.9558)),
    "thiruvananthapuram-coimbatore": ((8.5241, 76.9366), (11.0168, 76.9558)),
    "bengaluru-hyderabad": ((12.9716, 77.5946), (17.385, 78.4867)),
}
ROAD_FILE = ROOT / "data/multi-corridors-osrm-v1.json"
WEATHER_FILE = ROOT / "data/multi-corridors-weather-2025-v1.json.gz"


def get_json(url: str, limit: int = 5_000_000):
    request = Request(url, headers={"User-Agent": "VoltPath-research/1.0 (academic EV route study)"})
    with urlopen(request, timeout=35) as response:
        raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Provider response exceeded the size limit")
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def road(points, *, geometry=False):
    coordinates = ";".join(f"{lng:.6f},{lat:.6f}" for lat, lng in points)
    query = urlencode({"overview": "full" if geometry else "false", "geometries": "geojson", "steps": "false"})
    url = f"https://router.project-osrm.org/route/v1/driving/{coordinates}?{query}"
    body, digest = get_json(url)
    if body.get("code") != "Ok" or not body.get("routes"):
        raise ValueError("OSRM found no route")
    item = body["routes"][0]
    if len(item["legs"]) != len(points) - 1:
        raise ValueError("OSRM returned an unexpected number of legs")
    return item, {"requestUrl": url, "responseSha256": digest,
                  "retrievedAt": datetime.now(timezone.utc).isoformat()}


def station_catalog():
    rows = json.loads((ROOT / "data/stations.india.json").read_text())["stations"]
    selected = []
    for row in rows:
        equipment = [entry for entry in row.get("equipment", [])
                     if entry.get("connectorType") == "CCS2" and (entry.get("sourcePowerKw") or 0) >= 30]
        point = row.get("coordinates") or {}
        if (equipment and row.get("dataSource") != "synthetic" and row.get("sourceAccessTypeId") != 2
                and point.get("lat") is not None and point.get("lng") is not None):
            selected.append({"id": row["id"], "name": row["name"], "coordinates": point,
                             "ports": sum(entry.get("sourceQuantity") or 1 for entry in equipment),
                             "powerKw": max(entry["sourcePowerKw"] for entry in equipment),
                             "sourceUrl": row.get("sourceUrl"), "dataSource": row.get("dataSource")})
    return selected


def near_route(station, geometry):
    """Approximate distance and progress along a provider polyline in km."""
    lat, lng = station["coordinates"]["lat"], station["coordinates"]["lng"]
    cosine = math.cos(math.radians(lat))
    x, y = lng * 111.2 * cosine, lat * 111.2
    best = (float("inf"), 0.0)
    traveled = 0.0
    for (lng_a, lat_a), (lng_b, lat_b) in zip(geometry, geometry[1:]):
        ax, ay = lng_a * 111.2 * cosine, lat_a * 111.2
        bx, by = lng_b * 111.2 * cosine, lat_b * 111.2
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        fraction = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / max(length * length, 1e-12)))
        distance = math.hypot(x - ax - fraction * dx, y - ay - fraction * dy)
        if distance < best[0]:
            best = (distance, traveled + length * fraction)
        traveled += length
    return best


def select_stations(rows, geometry, route_km):
    nearby = []
    for station in rows:
        distance, progress = near_route(station, geometry)
        if distance <= 12 and 25 < progress < route_km - 25:
            nearby.append((progress, distance, station))
    nearby.sort(key=lambda item: item[0])
    # One accessible CCS2 listing around each 60-km progress target; alternate
    # policy skips a redundant stop when the provider road remains reachable.
    chosen = []
    for target in range(60, int(route_km), 60):
        options = [item for item in nearby if abs(item[0] - target) <= 36
                   and item[2]["id"] not in {prior["id"] for prior in chosen}]
        if options:
            progress, distance, station = min(options, key=lambda item: (abs(item[0] - target), item[1]))
            chosen.append({**station, "progressKm": round(progress, 2), "offsetKm": round(distance, 2)})
    chosen.sort(key=lambda item: item["progressKm"])
    if len(chosen) < 3:
        raise ValueError("Too few eligible chargers along the road")
    return chosen


def route_record(name, points, catalog):
    direct, direct_source = road(points, geometry=True)
    geometry = direct["geometry"]["coordinates"]
    route_km = direct["distance"] / 1000
    stops = select_stations(catalog, geometry, route_km)
    variants = []
    for policy in ("all", "alternate"):
        kept = stops if policy == "all" else [stop for index, stop in enumerate(stops) if index % 3 != 1]
        points_with_stops = [points[0]] + [(stop["coordinates"]["lat"], stop["coordinates"]["lng"]) for stop in kept] + [points[1]]
        item, source = road(points_with_stops)
        legs = [{"from": "origin" if index == 0 else kept[index - 1]["id"],
                 "to": "destination" if index == len(kept) else kept[index]["id"],
                 "distanceKm": leg["distance"] / 1000, "providerMinutes": leg["duration"] / 60}
                for index, leg in enumerate(item["legs"])]
        if max(leg["distanceKm"] for leg in legs) > 175:
            raise ValueError(f"{policy} route has a leg longer than 175 km")
        variants.append({"policy": policy, "waypoints": ["origin"] + [stop["id"] for stop in kept] + ["destination"],
                         "legs": legs, "roadSource": source})
    return {"id": name, "origin": {"lat": points[0][0], "lng": points[0][1]},
            "destination": {"lat": points[1][0], "lng": points[1][1]},
            "providerDirectKm": route_km, "directRoadSource": direct_source,
            "stations": stops, "variants": variants}


def weather_record(corridor):
    origin, destination = corridor["origin"], corridor["destination"]
    points = [(origin["lat"], origin["lng"]),
              ((origin["lat"] + destination["lat"]) / 2, (origin["lng"] + destination["lng"]) / 2),
              (destination["lat"], destination["lng"])]
    output = []
    for lat, lng in points:
        query = urlencode({"latitude": lat, "longitude": lng, "start_date": "2025-01-01", "end_date": "2025-12-31",
                           "hourly": "temperature_2m,rain,wind_speed_10m", "timezone": "Asia/Kolkata"})
        url = f"https://archive-api.open-meteo.com/v1/archive?{query}"
        body, digest = get_json(url, limit=2_000_000)
        hourly = body["hourly"]
        if len(hourly["time"]) < 8700:
            raise ValueError("Incomplete hourly weather")
        output.append({"coordinates": [lat, lng], "requestUrl": url, "responseSha256": digest,
                       "hourly": hourly})
    return output


def main():
    catalog = station_catalog()
    roads = {"version": 1, "retrievedAt": datetime.now(timezone.utc).isoformat(),
             "stationCatalog": "data/stations.india.json", "source": "OSRM provider route API", "corridors": {}}
    weather = {"version": 1, "source": "Open-Meteo historical weather reanalysis", "year": 2025, "corridors": {}}
    for name, points in CORRIDORS.items():
        try:
            item = route_record(name, points, catalog)
            roads["corridors"][name] = item
            print(f"{name}: {item['providerDirectKm']:.0f} km; {len(item['stations'])} listed chargers")
            weather["corridors"][name] = weather_record(item)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            print(f"{name}: excluded ({exc})")
            roads["corridors"].pop(name, None)
            weather["corridors"].pop(name, None)
        ROAD_FILE.write_text(json.dumps(roads, separators=(",", ":"), allow_nan=False) + "\n")
        with gzip.open(WEATHER_FILE, "wt") as stream:
            json.dump(weather, stream, separators=(",", ":"), allow_nan=False)
        time.sleep(0.5)
    if len(roads["corridors"]) < 5:
        raise ValueError("Fewer than five corridors have complete frozen inputs")
    print(f"Wrote {len(roads['corridors'])} corridors to {ROAD_FILE} and {WEATHER_FILE}")


if __name__ == "__main__":
    main()
