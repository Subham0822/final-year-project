"""Deterministic offline OSRM fixture for tests.

The routing tests must never contact the public OSRM server. This module patches
``services.platform.domain.urllib.request.urlopen`` (the same module object used by
every routing code path) with a fixture that derives a stable route response from
the coordinates in the request URL.

No sockets are opened and no environment configuration is read from the network.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import patch
from urllib.parse import urlsplit

from services.platform import domain

# Distance factor used by the heuristic router (domain.ROAD_MULTIPLIER) so the
# fixture stays close to real road distances without any network access.
ROAD_DISTANCE_MULTIPLIER = domain.ROAD_MULTIPLIER
# Constant speed used to derive a deterministic duration in seconds.
FAKE_OSRM_SPEED_KMH = 60.0


class _FakeResponse:
    def __init__(self, payload: dict[str, Any]):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        return False


def _coords_from_url(url: str) -> list[dict[str, float]]:
    path = urlsplit(url).path
    raw = path.rsplit("/", 1)[-1]
    coordinates: list[dict[str, float]] = []
    for pair in raw.split(";"):
        if not pair:
            continue
        lng_text, lat_text = pair.split(",")
        coordinates.append({"lat": float(lat_text), "lng": float(lng_text)})
    return coordinates


def fake_osrm_payload(url: str) -> dict[str, Any]:
    coordinates = _coords_from_url(url)
    if len(coordinates) < 2:
        return {"routes": []}

    legs: list[dict[str, float]] = []
    total_distance_m = 0.0
    total_duration_s = 0.0
    for start, end in zip(coordinates, coordinates[1:]):
        distance_km = domain.haversine_distance_km(start, end) * ROAD_DISTANCE_MULTIPLIER
        duration_s = (distance_km / FAKE_OSRM_SPEED_KMH) * 3600.0
        legs.append({"distance": distance_km * 1000.0, "duration": duration_s})
        total_distance_m += distance_km * 1000.0
        total_duration_s += duration_s

    return {
        "routes": [
            {
                "distance": total_distance_m,
                "duration": total_duration_s,
                "geometry": {
                    "coordinates": [[point["lng"], point["lat"]] for point in coordinates]
                },
                "legs": legs,
            }
        ]
    }


def fake_osrm_urlopen(request: Any, timeout: float | None = None) -> _FakeResponse:
    url = getattr(request, "full_url", request)
    if isinstance(url, bytes):
        url = url.decode("utf-8")
    return _FakeResponse(fake_osrm_payload(str(url)))


def clear_route_cache() -> None:
    """Drop cached road-provider results so tests stay order independent."""
    domain._route_waypoints_cache.clear()
    domain._osrm_diagnostics.update(
        {
            "call_count": 0,
            "cache_hits": 0,
            "network_calls": 0,
            "timeouts": 0,
            "errors": 0,
            "total_time": 0.0,
            "slowest_call": 0.0,
            "call_times": [],
            "google_attempts": 0,
            "google_successes": 0,
            "google_errors": 0,
        }
    )


class OfflineOsrm:
    """Patch every road-provider HTTP call with a deterministic fixture.

    Supports both ``with offline_osrm():`` and explicit ``start()``/``stop()``
    so it can be used from ``setUp``/``addCleanup``.
    """

    def __init__(self) -> None:
        self._patcher = None

    def start(self) -> "OfflineOsrm":
        if self._patcher is None:
            clear_route_cache()
            self._patcher = patch.object(
                domain.urllib.request, "urlopen", side_effect=fake_osrm_urlopen
            )
            self._patcher.start()
        return self

    def stop(self) -> None:
        if self._patcher is not None:
            self._patcher.stop()
            self._patcher = None
            clear_route_cache()

    def __enter__(self) -> "OfflineOsrm":
        return self.start()

    def __exit__(self, exc_type, exc, traceback) -> bool:
        self.stop()
        return False


def offline_osrm() -> OfflineOsrm:
    return OfflineOsrm()