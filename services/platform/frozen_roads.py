"""Offline road facts for the explicitly selected Tirupati–Kavali preset."""

from dataclasses import dataclass
from functools import lru_cache

from .domain import FROZEN_OSRM, traffic_multiplier
from .inference import InferenceFallback, reference_waypoints, verified_references

SCENARIO_ID = "tirupati-kavali"
RECEIPT_ID = "osrm-eastbound"
WAYPOINT_IDS = ("statiq-6764", "statiq-8337", "statiq-8800")


def _coordinates(point):
    return point["lat"], point["lng"]


@lru_cache(maxsize=1)
def _scenario_reference():
    refs = verified_references()
    route = refs.routes[RECEIPT_ID]
    receipt = refs.register["requests"][RECEIPT_ID]
    if route["sourceReceipt"] != RECEIPT_ID or route["requestUrl"] != receipt["url"]:
        raise ValueError("Frozen route and receipt disagree")
    waypoints = reference_waypoints(route)
    pairs = list(zip(WAYPOINT_IDS, WAYPOINT_IDS[1:]))
    legs = [
        (index, leg) for index, leg in enumerate(route["legs"])
        if (leg["from"], leg["to"]) in pairs
    ]
    if [(leg["from"], leg["to"]) for _, leg in legs] != pairs:
        raise ValueError("Frozen route lacks the directed preset legs")
    provenance = {
        "id": SCENARIO_ID,
        "source": FROZEN_OSRM,
        "provider": "osrm",
        "isRealtime": False,
        "sourceReceipt": RECEIPT_ID,
        "sourceUrl": receipt["url"],
        "acquiredAt": receipt["acquiredAt"],
        "providerGraphDataVersion": route["graphDataVersionIfReturned"],
        "geometryBasis": "approximate_waypoint_lines",
        "candidatePool": "preset_corridor_only",
        "referenceDistanceBasis": "sum_of_frozen_legs",
    }
    return waypoints, legs, provenance


@dataclass(frozen=True)
class FrozenScenario:
    stations: list[dict]
    segments: dict
    preview: dict
    provenance: dict

    def resolve(self, origin, destination, _hour):
        return self.segments.get((_coordinates(origin), _coordinates(destination)))


def prepare_scenario(request, stations, hour):
    try:
        waypoints, legs, provenance = _scenario_reference()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise InferenceFallback("reference_unavailable") from exc
    if ((request.origin.lat, request.origin.lng), (request.destination.lat, request.destination.lng)) != (
        waypoints[WAYPOINT_IDS[0]], waypoints[WAYPOINT_IDS[-1]]
    ):
        raise InferenceFallback("unsupported_frozen_trip")

    stop_id = WAYPOINT_IDS[1]
    selected = [
        station for station in stations if station["id"] == stop_id
        and station.get("dataSource") != "synthetic"
        and _coordinates(station["coordinates"]) == waypoints[stop_id]
    ]
    if len(selected) != 1:
        raise InferenceFallback("frozen_station_unavailable")
    segments = {}
    geometry = [dict(zip(("lat", "lng"), waypoints[identifier])) for identifier in WAYPOINT_IDS]
    for (index, leg), start, end in zip(legs, geometry[:-1], geometry[1:], strict=True):
        minutes = leg["rawDriveSeconds"] / 60
        segments[waypoints[leg["from"]], waypoints[leg["to"]]] = {
            "source": FROZEN_OSRM,
            "distanceKm": leg["distanceMetres"] / 1000,
            "durationMinutes": round(minutes * traffic_multiplier(hour), 2),
            "providerDriveMinutes": minutes,
            "geometry": [start, end],
            "provenance": {
                "sourceReceipt": RECEIPT_ID,
                "legIndex": index,
                "from": leg["from"],
                "to": leg["to"],
                "distanceMetres": leg["distanceMetres"],
                "rawDriveSeconds": leg["rawDriveSeconds"],
            },
        }
    preview = {"source": FROZEN_OSRM, "geometry": geometry}
    for key in ("distanceKm", "durationMinutes", "providerDriveMinutes"):
        preview[key] = sum(segment[key] for segment in segments.values())
    return FrozenScenario(selected, segments, preview, provenance)
