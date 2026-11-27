from __future__ import annotations

import json
import unittest
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch

from services.platform import response_cache
from services.platform.models import Coordinates, TripRequest, VehicleInput
from services.routing_service import main as routing_service

GOOGLE_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"


class _MemoryCache:
    """Small offline stand-in for the Redis-backed JsonCache."""

    def __init__(self) -> None:
        self.store: dict[str, dict[str, Any]] = {}
        self.ttls: list[int] = []

    def get_json(self, key: str) -> dict[str, Any] | None:
        value = self.store.get(key)
        return json.loads(json.dumps(value)) if value is not None else None

    def set_json(self, key: str, value: dict[str, Any], ttl_seconds: int) -> None:
        self.ttls.append(ttl_seconds)
        self.store[key] = json.loads(json.dumps(value))

    def status(self) -> str:
        return "memory"


def _payload() -> TripRequest:
    return TripRequest(
        origin=Coordinates(lat=28.6139, lng=77.2090),
        destination=Coordinates(lat=26.9124, lng=75.7873),
        departureTime=datetime(2026, 3, 29, 9, 0, tzinfo=UTC).isoformat(),
        startingSoc=90,
        reserveSoc=15,
        vehicle=VehicleInput(
            batteryCapacityKwh=60,
            efficiencyKmPerKwh=6.5,
            maxChargingPowerKw=120,
            connectorType="CCS2",
        ),
    )


class ResponseCacheKeyTests(unittest.TestCase):
    def test_key_is_stable_for_identical_inputs(self):
        payload = {"origin": {"lat": 1.0, "lng": 2.0}}
        first = response_cache.build_route_cache_key(
            payload,
            provider="google",
            google_enabled=True,
            google_routes_url=GOOGLE_URL,
            resolved_source="google",
        )
        second = response_cache.build_route_cache_key(
            payload,
            provider="google",
            google_enabled=True,
            google_routes_url=GOOGLE_URL,
            resolved_source="google",
        )
        self.assertEqual(first, second)

    def test_key_separates_resolved_source_provider_and_url(self):
        payload = {"origin": {"lat": 1.0, "lng": 2.0}}
        base = {
            "provider": "google",
            "google_enabled": True,
            "google_routes_url": GOOGLE_URL,
            "resolved_source": "google",
        }
        baseline = response_cache.build_route_cache_key(payload, **base)

        self.assertNotEqual(
            baseline,
            response_cache.build_route_cache_key(
                payload, **{**base, "resolved_source": "osrm"}
            ),
        )
        self.assertNotEqual(
            baseline,
            response_cache.build_route_cache_key(
                payload, **{**base, "resolved_source": "heuristic"}
            ),
        )
        self.assertNotEqual(
            baseline,
            response_cache.build_route_cache_key(payload, **{**base, "provider": "osrm"}),
        )
        self.assertNotEqual(
            baseline,
            response_cache.build_route_cache_key(
                payload, **{**base, "google_routes_url": "https://example.com/other"}
            ),
        )
        self.assertNotEqual(
            baseline,
            response_cache.build_route_cache_key(
                payload, **{**base, "google_enabled": False}
            ),
        )

    def test_candidate_sources(self):
        self.assertEqual(response_cache.candidate_sources(True), ("google",))
        self.assertEqual(
            response_cache.candidate_sources(False),
            ("osrm", "fallback", "heuristic"),
        )

    def test_resolve_route_source(self):
        self.assertEqual(
            response_cache.resolve_route_source({"routeSource": "google"}), "google"
        )
        self.assertEqual(
            response_cache.resolve_route_source({"routeSource": "osrm"}), "osrm"
        )
        self.assertEqual(
            response_cache.resolve_route_source({"routeSource": "heuristic"}),
            "heuristic",
        )
        self.assertEqual(
            response_cache.resolve_route_source({"routeSource": "fallback"}),
            "fallback",
        )
        self.assertEqual(response_cache.resolve_route_source({}), "heuristic")
        self.assertEqual(response_cache.resolve_route_source(None), "heuristic")


class RoutingServiceResponseCacheTests(unittest.TestCase):
    @contextmanager
    def _patched(
        self,
        cache_obj: _MemoryCache,
        *,
        recommend_return: dict[str, Any] | None = None,
        recommend_side_effect: list[dict[str, Any]] | None = None,
        google_enabled: bool = True,
        provider: str = "google",
    ):
        with ExitStack() as stack:
            stack.enter_context(patch.object(routing_service, "cache", cache_obj))
            stack.enter_context(
                patch.object(routing_service, "GOOGLE_ROUTING_ENABLED", google_enabled)
            )
            stack.enter_context(
                patch.object(routing_service, "ROUTING_PROVIDER", provider)
            )
            stack.enter_context(
                patch.object(routing_service, "resolve_candidate_stations", return_value=[])
            )
            stack.enter_context(
                patch.object(
                    routing_service,
                    "build_forecast_resolver",
                    return_value=lambda *_: None,
                )
            )
            recommend = stack.enter_context(
                patch.object(
                    routing_service,
                    "recommend_route",
                    return_value=recommend_return,
                    side_effect=recommend_side_effect,
                )
            )
            yield recommend

    def test_google_success_is_cached_once_with_ttl(self):
        payload = _payload()
        memory = _MemoryCache()
        google_result = {"routeSource": "google", "feasible": True}

        with self._patched(memory, recommend_return=google_result) as recommend:
            first = routing_service.route_recommend(payload)
            second = routing_service.route_recommend(payload)

        recommend.assert_called_once()
        self.assertEqual(first["routeSource"], "google")
        self.assertFalse(first["_diagnostics"]["from_cache"])
        self.assertTrue(second["_diagnostics"]["from_cache"])
        self.assertEqual(second["routeSource"], "google")
        self.assertEqual(memory.ttls, [routing_service.ROUTE_TTL_SECONDS])
        stored_sources = [
            json.loads(key)["_resolved_source"] for key in memory.store
        ]
        self.assertEqual(stored_sources, ["google"])

    def test_google_failure_fallback_then_recovery(self):
        payload = _payload()
        memory = _MemoryCache()
        osrm_result = {"routeSource": "osrm", "feasible": True}
        google_result = {"routeSource": "google", "feasible": True}

        with self._patched(
            memory, recommend_side_effect=[osrm_result, google_result]
        ) as recommend:
            fallback = routing_service.route_recommend(payload)
            recovered = routing_service.route_recommend(payload)

        self.assertEqual(fallback["routeSource"], "osrm")
        self.assertEqual(recovered["routeSource"], "google")
        # The OSRM fallback entry must not be served as a Google result.
        self.assertEqual(recommend.call_count, 2)
        stored_sources = [
            json.loads(key)["_resolved_source"] for key in memory.store
        ]
        self.assertEqual(stored_sources, ["osrm", "google"])

    def test_google_failure_does_not_cache_a_google_result(self):
        payload = _payload()
        memory = _MemoryCache()
        osrm_result = {"routeSource": "osrm", "feasible": True}

        with self._patched(memory, recommend_return=osrm_result):
            routing_service.route_recommend(payload)

        stored_sources = [
            json.loads(key)["_resolved_source"] for key in memory.store
        ]
        self.assertEqual(stored_sources, ["osrm"])
        self.assertNotIn("google", stored_sources)

    def test_provider_switch_does_not_serve_other_provider(self):
        payload = _payload()
        memory = _MemoryCache()
        google_result = {"routeSource": "google", "feasible": True}
        osrm_result = {"routeSource": "osrm", "feasible": True}

        with self._patched(
            memory, recommend_return=google_result, google_enabled=True, provider="google"
        ):
            google_cached = routing_service.route_recommend(payload)

        with self._patched(
            memory,
            recommend_return=osrm_result,
            google_enabled=False,
            provider="osrm",
        ) as recommend:
            osrm_result_returned = routing_service.route_recommend(payload)

        self.assertEqual(google_cached["routeSource"], "google")
        self.assertEqual(osrm_result_returned["routeSource"], "osrm")
        self.assertEqual(recommend.call_count, 1)

        with self._patched(
            memory,
            recommend_return={"routeSource": "heuristic"},
            google_enabled=True,
            provider="google",
        ) as recommend:
            google_again = routing_service.route_recommend(payload)

        recommend.assert_not_called()
        self.assertEqual(google_again["routeSource"], "google")

    def test_google_routes_url_change_invalidates_cache(self):
        payload = _payload()
        memory = _MemoryCache()
        google_result = {"routeSource": "google", "feasible": True}

        with self._patched(
            memory,
            recommend_return=google_result,
            google_enabled=True,
            provider="google",
        ):
            routing_service.route_recommend(payload)

        with patch.object(routing_service, "GOOGLE_ROUTES_URL", "https://example.com/other"):
            with self._patched(
                memory,
                recommend_return=google_result,
                google_enabled=True,
                provider="google",
            ) as recommend:
                routing_service.route_recommend(payload)

        recommend.assert_called_once()


if __name__ == "__main__":
    unittest.main()