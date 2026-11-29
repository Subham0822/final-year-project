from __future__ import annotations

import json
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

# Cache for route_waypoints to avoid duplicate road-provider requests
_route_waypoints_cache = {}

# Diagnostic counters for road-provider calls
_osrm_diagnostics = {
    "call_count": 0,
    "cache_hits": 0,
    "network_calls": 0,
    "timeouts": 0,
    "errors": 0,
    "total_time": 0.0,
    "slowest_call": 0.0,
    "call_times": [],
    "mapbox_attempts": 0,
    "mapbox_successes": 0,
    "mapbox_errors": 0,
}

ROAD_MULTIPLIER = 1.18
INDIA_TIME = timezone(timedelta(hours=5, minutes=30))
OSRM_URL = os.getenv("OSRM_URL", "https://router.project-osrm.org").rstrip("/")
OSRM_TIMEOUT_SECONDS = float(os.getenv("OSRM_TIMEOUT_SECONDS", "5.0"))
OSRM_PROFILE = os.getenv("OSRM_PROFILE", "driving")
OSRM_DATA_VERSION = os.getenv("OSRM_DATA_VERSION", "").strip()
MAPBOX_DIRECTIONS_URL = "https://api.mapbox.com/directions/v5/mapbox/driving"
MAPBOX_ACCESS_TOKEN = os.getenv("MAPBOX_ACCESS_TOKEN", "").strip()
MAPBOX_TIMEOUT_SECONDS = float(os.getenv("MAPBOX_TIMEOUT_SECONDS", "5.0"))
ROUTING_PROVIDER = os.getenv("ROUTING_PROVIDER", "osrm").strip().lower()
OFFLINE_BASELINE_VERSION = "india-geodesic-1"
ROAD_PROVIDERS = frozenset({"osrm", "mapbox"})
FROZEN_OSRM = "frozen_osrm"


def traffic_multiplier(hour: int) -> float:
    """Return an illustrative time-of-day adjustment for India planning."""
    if 8 <= hour <= 10 or 17 <= hour <= 21:
        return 1.35
    if 11 <= hour <= 16:
        return 1.12
    if hour >= 22 or hour <= 5:
        return 0.9
    return 1.0


def parse_datetime(value: str) -> datetime:
    """Resolve Indian trip times, including API timestamps supplied in UTC."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=INDIA_TIME)
    return parsed.astimezone(INDIA_TIME)


def clamp(value: float, minimum: float, maximum: float) -> float:
    return min(max(value, minimum), maximum)


def haversine_distance_km(a: dict[str, float], b: dict[str, float]) -> float:
    radius_km = 6371
    d_lat = math.radians(b["lat"] - a["lat"])
    d_lng = math.radians(b["lng"] - a["lng"])
    lat_1 = math.radians(a["lat"])
    lat_2 = math.radians(b["lat"])
    h = math.sin(d_lat / 2) ** 2 + math.sin(d_lng / 2) ** 2 * math.cos(lat_1) * math.cos(lat_2)
    return 2 * radius_km * math.asin(math.sqrt(h))


def road_distance_km(a: dict[str, float], b: dict[str, float]) -> float:
    return haversine_distance_km(a, b) * ROAD_MULTIPLIER


def average_speed(hour: int) -> float:
    return clamp(72 / traffic_multiplier(hour), 32, 88)


def heuristic_segment(a: dict[str, float], b: dict[str, float], fallback_hour: int) -> dict[str, Any]:
    distance_km = road_distance_km(a, b)
    return {
        "distanceKm": round(distance_km, 2),
        "durationMinutes": round((distance_km / average_speed(fallback_hour)) * 60, 2),
        "geometry": [a, b],
        "source": "heuristic",
    }


def routing_provenance(source: str) -> dict[str, Any]:
    if source == FROZEN_OSRM:
        return {"source": source, "provider": "osrm", "profile": "driving", "isRealtime": False,
                "etaBasis": "historical_provider_estimate", "geometryBasis": "approximate_waypoint_lines"}
    if source == "osrm":
        # The public endpoint does not identify a stable graph release.
        public = urlparse(OSRM_URL).hostname == "router.project-osrm.org"
        version = None if public else OSRM_DATA_VERSION or None
        return {"source": source, "profile": OSRM_PROFILE, "dataVersion": version,
                "versionStatus": "operator_declared" if version else "unpinned",
                "etaBasis": "time_band_assumption_v1",
                "geometryBasis": "approximate_waypoint_lines" if version == "approximate-fixture-v1" else None}
    if source == "mapbox":
        return {"source": source, "profile": "driving", "dataVersion": None,
                "versionStatus": "unpinned", "etaBasis": "provider_estimate"}
    if source == "heuristic":
        return {"source": source, "profile": "geodesic", "dataVersion": OFFLINE_BASELINE_VERSION,
                "versionStatus": "pinned", "etaBasis": "time_band_assumption_v1"}
    return {"source": source, "dataVersion": None, "versionStatus": "unpinned"}


def routing_cache_identity() -> tuple[str, ...]:
    return (ROUTING_PROVIDER, OSRM_URL, OSRM_PROFILE, OSRM_DATA_VERSION,
            "mapbox_configured" if MAPBOX_ACCESS_TOKEN else "mapbox_disabled",
            OFFLINE_BASELINE_VERSION)


def _routing_cache_key(waypoints: list[dict[str, float]], fallback_hour: int) -> tuple[Any, ...]:
    return (routing_cache_identity(), tuple((wp["lat"], wp["lng"]) for wp in waypoints), fallback_hour)


def _nonnegative_number(value: Any) -> bool:
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def _provider_route(url: str, timeout: float, source: str, hour: int, leg_count: int) -> dict[str, Any] | None:
    started = time.monotonic()
    if source == "mapbox":
        _osrm_diagnostics["mapbox_attempts"] += 1
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = json.load(response)
        if payload.get("code", "Ok") != "Ok":
            raise ValueError("Road provider reported no route")
        route = payload["routes"][0]
        distance, duration = route["distance"], route["duration"]
        if not all(_nonnegative_number(value) for value in (distance, duration)):
            raise ValueError("Invalid road distance or duration")
        geometry = [{"lat": lat, "lng": lng} for lng, lat, *_ in route["geometry"]["coordinates"]]
        if len(geometry) < 2 or any(
            not all(type(point[key]) in (float, int) and abs(point[key]) <= limit
                    for key, limit in (("lat", 90), ("lng", 180)))
            for point in geometry
        ):
            raise ValueError("Invalid road geometry")
        raw_minutes = duration / 60
        result = {
            "distanceKm": round(distance / 1000, 2),
            "durationMinutes": round(raw_minutes * traffic_multiplier(hour), 2) if source == "osrm" else round(raw_minutes, 2),
            "providerDriveMinutes": raw_minutes,
            "geometry": geometry,
            "source": source,
        }
        legs = route.get("legs") or []
        if len(legs) == leg_count and all(
            _nonnegative_number(leg.get(key)) for leg in legs for key in ("distance", "duration")
        ):
            result["legs"] = [{key: leg[key] for key in ("distance", "duration")} for leg in legs]
        if source == "mapbox":
            _osrm_diagnostics["mapbox_successes"] += 1
        return result
    except (urllib.error.URLError, TimeoutError, AttributeError, KeyError, IndexError, TypeError, ValueError) as error:
        timeout_error = error.reason if isinstance(error, urllib.error.URLError) else error
        _osrm_diagnostics["timeouts" if isinstance(timeout_error, TimeoutError) else "errors"] += 1
        if source == "mapbox":
            _osrm_diagnostics["mapbox_errors"] += 1
        return None
    finally:
        elapsed = time.monotonic() - started
        _osrm_diagnostics["call_count"] += 1
        _osrm_diagnostics["network_calls"] += 1
        _osrm_diagnostics["total_time"] += elapsed
        _osrm_diagnostics["slowest_call"] = max(_osrm_diagnostics["slowest_call"], elapsed)
        _osrm_diagnostics["call_times"].append(elapsed)


def route_segment(a: dict[str, float], b: dict[str, float], fallback_hour: int) -> dict[str, Any]:
    return route_waypoints([a, b], fallback_hour)


def route_waypoints(waypoints: list[dict[str, float]], fallback_hour: int = 12) -> dict[str, Any]:
    """Try OSRM, configured Mapbox, then approximate geometry."""
    if len(waypoints) < 2:
        return {"geometry": waypoints, "distanceKm": 0, "durationMinutes": 0, "source": "fallback"}

    key = _routing_cache_key(waypoints, fallback_hour)
    if key in _route_waypoints_cache:
        _osrm_diagnostics["cache_hits"] += 1
        return _route_waypoints_cache[key]

    if ROUTING_PROVIDER != "offline":
        coords = ";".join(f"{point['lng']},{point['lat']}" for point in waypoints)
        query = "overview=full&geometries=geojson"
        result = _provider_route(
            f"{OSRM_URL}/route/v1/{OSRM_PROFILE}/{coords}?{query}",
            OSRM_TIMEOUT_SECONDS, "osrm", fallback_hour, len(waypoints) - 1,
        )
        if result is not None:
            _route_waypoints_cache[key] = result
            return result
        if MAPBOX_ACCESS_TOKEN and len(waypoints) <= 25:
            token = urllib.parse.urlencode({"access_token": MAPBOX_ACCESS_TOKEN})
            result = _provider_route(
                f"{MAPBOX_DIRECTIONS_URL}/{coords}?{query}&{token}",
                MAPBOX_TIMEOUT_SECONDS, "mapbox", fallback_hour, len(waypoints) - 1,
            )
            if result is not None:
                return result

    if len(waypoints) == 2:
        return heuristic_segment(*waypoints, fallback_hour)
    legs = [heuristic_segment(a, b, fallback_hour) for a, b in zip(waypoints, waypoints[1:])]
    return {
        "geometry": waypoints,
        "distanceKm": round(sum(leg["distanceKm"] for leg in legs), 2),
        "durationMinutes": round(sum(leg["durationMinutes"] for leg in legs), 2),
        "source": "heuristic",
    }


def stable_hash_payload(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def encode_query(params: dict[str, Any]) -> str:
    return urllib.parse.urlencode({key: value for key, value in params.items() if value is not None})


def get_osrm_diagnostics():
    """Get current road-provider diagnostics and reset counters."""
    global _osrm_diagnostics
    diagnostics = _osrm_diagnostics.copy()
    # Reset counters for next request
    _osrm_diagnostics = {
        "call_count": 0,
        "cache_hits": 0,
        "network_calls": 0,
        "timeouts": 0,
        "errors": 0,
        "total_time": 0.0,
        "slowest_call": 0.0,
        "call_times": [],
        "mapbox_attempts": 0,
        "mapbox_successes": 0,
        "mapbox_errors": 0,
    }
    return diagnostics
