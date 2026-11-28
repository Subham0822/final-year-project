from __future__ import annotations

import json
import math
import urllib.error
import urllib.request
from typing import Any

DEFAULT_GOOGLE_ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"

FIELD_MASK = ",".join(
    [
        "routes.distanceMeters",
        "routes.duration",
        "routes.staticDuration",
        "routes.polyline.encodedPolyline",
        "routes.polyline.geoJsonLinestring",
        "routes.legs.distanceMeters",
        "routes.legs.duration",
        "routes.legs.staticDuration",
    ]
)


def _lat_lng(waypoint: dict[str, float]) -> dict[str, Any]:
    return {
        "location": {
            "latLng": {
                "latitude": waypoint["lat"],
                "longitude": waypoint["lng"],
            }
        }
    }


def build_request_payload(waypoints: list[dict[str, float]]) -> dict[str, Any]:
    """Build a Routes API computeRoutes request for an ordered waypoint list."""
    return {
        "origin": _lat_lng(waypoints[0]),
        "destination": _lat_lng(waypoints[-1]),
        "intermediates": [_lat_lng(waypoint) for waypoint in waypoints[1:-1]],
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_AWARE",
        "polylineQuality": "HIGH_QUALITY",
        "polylineEncoding": "ENCODED_POLYLINE",
        "units": "METRIC",
        "optimizeWaypointOrder": False,
        "computeAlternativeRoutes": False,
    }


MAX_POLYLINE_SHIFT = 60


def decode_polyline(encoded: str) -> list[dict[str, float]]:
    """Decode a Google encoded polyline into the internal lat/lng format.

    Returns an empty list if the polyline is malformed, truncated, or contains
    coordinates outside valid latitude/longitude bounds. Partial geometry is
    never returned.
    """
    if not isinstance(encoded, str) or not encoded:
        return []

    points: list[dict[str, float]] = []
    index = 0
    latitude = 0
    longitude = 0
    length = len(encoded)

    while index < length:
        deltas: list[int] = []
        for _ in range(2):
            shift = 0
            result = 0
            while True:
                if index >= length:
                    return []
                char_value = ord(encoded[index]) - 63
                index += 1
                if char_value < 0 or char_value > 63:
                    return []
                result |= (char_value & 0x1F) << shift
                if char_value < 0x20:
                    break
                shift += 5
                if shift > MAX_POLYLINE_SHIFT:
                    return []
            delta = ~(result >> 1) if result & 1 else result >> 1
            deltas.append(delta)

        latitude += deltas[0]
        longitude += deltas[1]
        point = {"lat": latitude / 1e5, "lng": longitude / 1e5}
        if (
            not math.isfinite(point["lat"])
            or not math.isfinite(point["lng"])
            or not -90.0 <= point["lat"] <= 90.0
            or not -180.0 <= point["lng"] <= 180.0
        ):
            return []
        points.append(point)

    return points


def parse_duration_seconds(value: Any) -> float | None:
    """Parse a Routes API duration value such as '10161s' into seconds."""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if text.endswith("s"):
            text = text[:-1]
        try:
            return float(text)
        except ValueError:
            return None
    return None


def _parse_finite_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _parse_non_negative_number(value: Any) -> float | None:
    number = _parse_finite_number(value)
    if number is None or number < 0:
        return None
    return number


def _validated_waypoints(waypoints: Any) -> list[dict[str, float]] | None:
    """Return a normalized waypoint list, or None if the input is unusable.

    Rejecting bad input here keeps compute_route() from raising and lets the
    caller fall back to OSRM/heuristic routing.
    """
    if not isinstance(waypoints, (list, tuple)) or len(waypoints) < 2:
        return None

    validated: list[dict[str, float]] = []
    for waypoint in waypoints:
        if not isinstance(waypoint, dict):
            return None
        latitude = _parse_finite_number(waypoint.get("lat"))
        longitude = _parse_finite_number(waypoint.get("lng"))
        if (
            latitude is None
            or longitude is None
            or not -90.0 <= latitude <= 90.0
            or not -180.0 <= longitude <= 180.0
        ):
            return None
        validated.append({"lat": latitude, "lng": longitude})
    return validated


def _legs_from_route(
    route: dict[str, Any], expected_legs: int | None = None
) -> list[dict[str, float]] | None:
    raw_legs = route.get("legs")
    if not isinstance(raw_legs, list):
        return None
    if expected_legs is not None and len(raw_legs) != expected_legs:
        return None

    legs: list[dict[str, float]] = []
    for leg in raw_legs:
        if not isinstance(leg, dict):
            return None
        distance_meters = _parse_non_negative_number(leg.get("distanceMeters"))
        if distance_meters is None:
            return None
        duration_seconds = parse_duration_seconds(leg.get("duration"))
        if duration_seconds is None:
            duration_seconds = parse_duration_seconds(leg.get("staticDuration"))
        if duration_seconds is None or not math.isfinite(duration_seconds) or duration_seconds < 0:
            return None
        legs.append({"distance": distance_meters, "duration": duration_seconds})

    if expected_legs is not None and len(legs) != expected_legs:
        return None
    return legs


def _geometry_from_route(route: dict[str, Any]) -> list[dict[str, float]]:
    polyline = route.get("polyline") or {}
    if not isinstance(polyline, dict):
        return []
    if "encodedPolyline" in polyline:
        encoded = polyline.get("encodedPolyline")
        if not isinstance(encoded, str) or not encoded:
            return []
        return decode_polyline(encoded)

    line = polyline.get("geoJsonLinestring") or {}
    if not isinstance(line, dict):
        return []
    coordinates = line.get("coordinates") or []
    if not isinstance(coordinates, list):
        return []
    geometry: list[dict[str, float]] = []
    for coordinate in coordinates:
        if not isinstance(coordinate, (list, tuple)) or len(coordinate) < 2:
            return []
        lat = _parse_finite_number(coordinate[1])
        lng = _parse_finite_number(coordinate[0])
        if (
            lat is None
            or lng is None
            or not -90.0 <= lat <= 90.0
            or not -180.0 <= lng <= 180.0
        ):
            return []
        geometry.append({"lat": lat, "lng": lng})
    return geometry


def compute_route(
    waypoints: list[dict[str, float]],
    *,
    api_key: str,
    timeout: float,
    url: str = DEFAULT_GOOGLE_ROUTES_URL,
) -> dict[str, Any] | None:
    """Call Routes API computeRoutes and normalize the response for routing.py.

    Returns None on missing configuration, transport failures, malformed
    responses, or missing essential fields so callers can fall back to OSRM
    or the heuristic router.
    """
    if not api_key:
        return None

    normalized_waypoints = _validated_waypoints(waypoints)
    if normalized_waypoints is None:
        return None

    payload = build_request_payload(normalized_waypoints)

    try:
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "X-Goog-Api-Key": api_key,
                "X-Goog-FieldMask": FIELD_MASK,
            },
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (
        urllib.error.URLError,
        TimeoutError,
        OSError,
        json.JSONDecodeError,
        ValueError,
        TypeError,
    ):
        return None

    try:
        routes = data.get("routes") or []
        if not routes:
            return None
        route = routes[0]
        if not isinstance(route, dict):
            return None

        expected_legs = len(normalized_waypoints) - 1
        legs = _legs_from_route(route, expected_legs=expected_legs)
        if legs is None:
            return None

        distance_meters = _parse_non_negative_number(route.get("distanceMeters"))
        if distance_meters is None:
            distance_meters = sum(leg["distance"] for leg in legs)

        duration_seconds = parse_duration_seconds(route.get("duration"))
        if duration_seconds is None:
            duration_seconds = parse_duration_seconds(route.get("staticDuration"))
        if duration_seconds is None:
            duration_seconds = sum(leg["duration"] for leg in legs)
        if not math.isfinite(duration_seconds) or duration_seconds < 0:
            return None

        geometry = _geometry_from_route(route)
        if len(geometry) < 2:
            return None

        result: dict[str, Any] = {
            "distanceKm": round(distance_meters / 1000.0, 2),
            "durationMinutes": round(duration_seconds / 60.0, 2),
            "providerDriveMinutes": duration_seconds / 60.0,
            "geometry": geometry,
            "source": "google",
        }
        result["legs"] = legs
        return result
    except (AttributeError, KeyError, IndexError, TypeError, ValueError):
        return None
