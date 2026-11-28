from __future__ import annotations

import json
import unittest
import urllib.error
from unittest.mock import patch

from services.platform import domain, routing
from services.platform.models import Coordinates, TripRequest, VehicleInput
from services.platform.providers import google_routes


class _FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        return False


class _RawResponse:
    def __init__(self, body: bytes):
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        return False


ORIGIN = {"lat": 28.6139, "lng": 77.2090}
STOP = {"lat": 26.9124, "lng": 75.7873}
DESTINATION = {"lat": 23.0225, "lng": 72.5714}
ENCODED_POLYLINE = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"


class GoogleRoutesProviderTests(unittest.TestCase):
    def test_decode_polyline(self):
        points = google_routes.decode_polyline(ENCODED_POLYLINE)
        self.assertEqual(len(points), 3)
        self.assertAlmostEqual(points[0]["lat"], 38.5, places=5)
        self.assertAlmostEqual(points[0]["lng"], -120.2, places=5)
        self.assertAlmostEqual(points[-1]["lat"], 43.252, places=5)
        self.assertAlmostEqual(points[-1]["lng"], -126.453, places=5)

    def test_parse_duration_seconds(self):
        self.assertEqual(google_routes.parse_duration_seconds("10161s"), 10161.0)
        self.assertEqual(google_routes.parse_duration_seconds("12.5s"), 12.5)
        self.assertEqual(google_routes.parse_duration_seconds(90), 90.0)
        self.assertIsNone(google_routes.parse_duration_seconds(None))
        self.assertIsNone(google_routes.parse_duration_seconds("bad"))

    def test_build_request_payload_includes_intermediates(self):
        payload = google_routes.build_request_payload([ORIGIN, STOP, DESTINATION])
        self.assertEqual(payload["travelMode"], "DRIVE")
        self.assertEqual(payload["routingPreference"], "TRAFFIC_AWARE")
        self.assertEqual(payload["polylineQuality"], "HIGH_QUALITY")
        self.assertEqual(payload["polylineEncoding"], "ENCODED_POLYLINE")
        self.assertEqual(payload["units"], "METRIC")
        self.assertFalse(payload["optimizeWaypointOrder"])
        self.assertEqual(len(payload["intermediates"]), 1)
        self.assertEqual(
            payload["intermediates"][0]["location"]["latLng"]["latitude"], STOP["lat"]
        )
        self.assertEqual(
            payload["origin"]["location"]["latLng"]["latitude"], ORIGIN["lat"]
        )
        self.assertEqual(
            payload["origin"]["location"]["latLng"]["longitude"], ORIGIN["lng"]
        )
        self.assertEqual(
            payload["destination"]["location"]["latLng"]["latitude"],
            DESTINATION["lat"],
        )
        self.assertEqual(
            payload["destination"]["location"]["latLng"]["longitude"],
            DESTINATION["lng"],
        )

    def test_compute_route_normalizes_google_response(self):
        response = {
            "routes": [
                {
                    "distanceMeters": 1500000,
                    "duration": "10161s",
                    "polyline": {"encodedPolyline": ENCODED_POLYLINE},
                    "legs": [
                        {"distanceMeters": 700000, "duration": "5000s"},
                        {"distanceMeters": 800000, "duration": "5161s"},
                    ],
                }
            ]
        }
        with patch.object(
            google_routes.urllib.request, "urlopen", return_value=_FakeResponse(response)
        ):
            result = google_routes.compute_route(
                [ORIGIN, STOP, DESTINATION],
                api_key="test-key",
                timeout=5.0,
            )

        self.assertIsNotNone(result)
        self.assertEqual(result["source"], "google")
        self.assertEqual(result["distanceKm"], 1500.0)
        self.assertEqual(result["durationMinutes"], 169.35)
        self.assertEqual(result["providerDriveMinutes"], 10161 / 60)
        self.assertEqual(len(result["geometry"]), 3)
        self.assertEqual(result["legs"][0]["distance"], 700000.0)
        self.assertEqual(result["legs"][1]["duration"], 5161.0)

    def test_compute_route_builds_exact_request(self):
        response = {
            "routes": [
                {
                    "distanceMeters": 1500000,
                    "duration": "10161s",
                    "polyline": {"encodedPolyline": ENCODED_POLYLINE},
                    "legs": [
                        {"distanceMeters": 700000, "duration": "5000s"},
                        {"distanceMeters": 800000, "duration": "5161s"},
                    ],
                }
            ]
        }
        url = "https://routes.googleapis.com/directions/v2:computeRoutes"
        with patch.object(
            google_routes.urllib.request, "urlopen", return_value=_FakeResponse(response)
        ) as urlopen:
            result = google_routes.compute_route(
                [ORIGIN, STOP, DESTINATION],
                api_key="test-key",
                timeout=5.0,
                url=url,
            )

        self.assertIsNotNone(result)
        urlopen.assert_called_once()
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, url)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 5.0)

        headers = {key.lower(): value for key, value in request.header_items()}
        self.assertEqual(headers["content-type"], "application/json")
        self.assertEqual(headers["x-goog-api-key"], "test-key")
        self.assertEqual(headers["x-goog-fieldmask"], google_routes.FIELD_MASK)

        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(
            body["origin"],
            {
                "location": {
                    "latLng": {
                        "latitude": ORIGIN["lat"],
                        "longitude": ORIGIN["lng"],
                    }
                }
            },
        )
        self.assertEqual(
            body["destination"],
            {
                "location": {
                    "latLng": {
                        "latitude": DESTINATION["lat"],
                        "longitude": DESTINATION["lng"],
                    }
                }
            },
        )
        self.assertEqual(len(body["intermediates"]), 1)
        self.assertEqual(
            body["intermediates"][0],
            {
                "location": {
                    "latLng": {
                        "latitude": STOP["lat"],
                        "longitude": STOP["lng"],
                    }
                }
            },
        )
        self.assertEqual(body["travelMode"], "DRIVE")
        self.assertEqual(body["routingPreference"], "TRAFFIC_AWARE")
        self.assertEqual(body["polylineQuality"], "HIGH_QUALITY")
        self.assertEqual(body["polylineEncoding"], "ENCODED_POLYLINE")
        self.assertEqual(body["units"], "METRIC")
        self.assertFalse(body["optimizeWaypointOrder"])
        self.assertFalse(body["computeAlternativeRoutes"])

    def test_compute_route_returns_none_on_malformed_polyline(self):
        response = {
            "routes": [
                {
                    "distanceMeters": 100000,
                    "duration": "3600s",
                    "polyline": {"encodedPolyline": ENCODED_POLYLINE[:-1]},
                    "legs": [{"distanceMeters": 100000, "duration": "3600s"}],
                }
            ]
        }
        with patch.object(
            google_routes.urllib.request, "urlopen", return_value=_FakeResponse(response)
        ):
            result = google_routes.compute_route(
                [ORIGIN, DESTINATION], api_key="test-key", timeout=5.0
            )
        self.assertIsNone(result)

    def test_decode_polyline_rejects_truncated_input(self):
        self.assertEqual(google_routes.decode_polyline(ENCODED_POLYLINE[:-1]), [])

    def test_decode_polyline_rejects_invalid_characters(self):
        self.assertEqual(google_routes.decode_polyline(ENCODED_POLYLINE + "#"), [])

    def test_compute_route_returns_none_when_leg_count_is_wrong(self):
        response = {
            "routes": [
                {
                    "distanceMeters": 1500000,
                    "duration": "10161s",
                    "polyline": {"encodedPolyline": ENCODED_POLYLINE},
                    "legs": [{"distanceMeters": 700000, "duration": "5000s"}],
                }
            ]
        }
        with patch.object(
            google_routes.urllib.request, "urlopen", return_value=_FakeResponse(response)
        ):
            result = google_routes.compute_route(
                [ORIGIN, STOP, DESTINATION],
                api_key="test-key",
                timeout=5.0,
            )
        self.assertIsNone(result)

    def test_compute_route_returns_none_when_leg_distance_is_missing(self):
        response = {
            "routes": [
                {
                    "distanceMeters": 1500000,
                    "duration": "10161s",
                    "polyline": {"encodedPolyline": ENCODED_POLYLINE},
                    "legs": [
                        {"duration": "5000s"},
                        {"distanceMeters": 800000, "duration": "5161s"},
                    ],
                }
            ]
        }
        with patch.object(
            google_routes.urllib.request, "urlopen", return_value=_FakeResponse(response)
        ):
            result = google_routes.compute_route(
                [ORIGIN, STOP, DESTINATION],
                api_key="test-key",
                timeout=5.0,
            )
        self.assertIsNone(result)

    def test_compute_route_returns_none_when_leg_duration_is_invalid(self):
        response = {
            "routes": [
                {
                    "distanceMeters": 1500000,
                    "duration": "10161s",
                    "polyline": {"encodedPolyline": ENCODED_POLYLINE},
                    "legs": [
                        {"distanceMeters": 700000, "duration": "not-a-duration"},
                        {"distanceMeters": 800000, "duration": "5161s"},
                    ],
                }
            ]
        }
        with patch.object(
            google_routes.urllib.request, "urlopen", return_value=_FakeResponse(response)
        ):
            result = google_routes.compute_route(
                [ORIGIN, STOP, DESTINATION],
                api_key="test-key",
                timeout=5.0,
            )
        self.assertIsNone(result)

    def test_compute_route_returns_none_when_legs_are_missing(self):
        response = {
            "routes": [
                {
                    "distanceMeters": 100000,
                    "duration": "3600s",
                    "polyline": {"encodedPolyline": ENCODED_POLYLINE},
                }
            ]
        }
        with patch.object(
            google_routes.urllib.request, "urlopen", return_value=_FakeResponse(response)
        ):
            result = google_routes.compute_route(
                [ORIGIN, DESTINATION], api_key="test-key", timeout=5.0
            )
        self.assertIsNone(result)

    def test_legs_from_route_returns_none_instead_of_skipping_invalid_leg(self):
        route = {
            "legs": [
                {"distanceMeters": 700000, "duration": "5000s"},
                {"distanceMeters": None, "duration": "5161s"},
            ]
        }
        self.assertIsNone(google_routes._legs_from_route(route, expected_legs=2))

    def test_compute_route_returns_none_without_routes(self):
        with patch.object(
            google_routes.urllib.request, "urlopen", return_value=_FakeResponse({})
        ):
            result = google_routes.compute_route(
                [ORIGIN, DESTINATION], api_key="test-key", timeout=5.0
            )
        self.assertIsNone(result)

    def test_compute_route_returns_none_on_transport_error(self):
        with patch.object(
            google_routes.urllib.request,
            "urlopen",
            side_effect=urllib.error.URLError("offline"),
        ):
            result = google_routes.compute_route(
                [ORIGIN, DESTINATION], api_key="test-key", timeout=5.0
            )
        self.assertIsNone(result)

    def test_compute_route_returns_none_on_timeout(self):
        with patch.object(
            google_routes.urllib.request,
            "urlopen",
            side_effect=TimeoutError("timed out"),
        ):
            result = google_routes.compute_route(
                [ORIGIN, DESTINATION], api_key="test-key", timeout=5.0
            )
        self.assertIsNone(result)

    def test_compute_route_returns_none_on_malformed_json(self):
        with patch.object(
            google_routes.urllib.request,
            "urlopen",
            return_value=_RawResponse(b"this is not json"),
        ):
            result = google_routes.compute_route(
                [ORIGIN, DESTINATION], api_key="test-key", timeout=5.0
            )
        self.assertIsNone(result)

    def test_compute_route_returns_none_when_geometry_missing(self):
        response = {
            "routes": [
                {
                    "distanceMeters": 1000,
                    "duration": "60s",
                    "polyline": {"encodedPolyline": ""},
                }
            ]
        }
        with patch.object(
            google_routes.urllib.request, "urlopen", return_value=_FakeResponse(response)
        ):
            result = google_routes.compute_route(
                [ORIGIN, DESTINATION], api_key="test-key", timeout=5.0
            )
        self.assertIsNone(result)

    def test_compute_route_requires_api_key(self):
        with patch.object(google_routes.urllib.request, "urlopen") as urlopen:
            result = google_routes.compute_route(
                [ORIGIN, DESTINATION], api_key="", timeout=5.0
            )
        self.assertIsNone(result)
        urlopen.assert_not_called()

    def test_decode_polyline_never_returns_partial_geometry(self):
        full = google_routes.decode_polyline(ENCODED_POLYLINE)
        self.assertGreaterEqual(len(full), 3)
        for end in range(1, len(ENCODED_POLYLINE)):
            prefix = google_routes.decode_polyline(ENCODED_POLYLINE[:end])
            self.assertTrue(
                prefix == [] or prefix == full[: len(prefix)],
                f"partial geometry returned for prefix length {end}: {prefix}",
            )

    def test_decode_polyline_rejects_dangling_continuation_chunk(self):
        self.assertEqual(google_routes.decode_polyline(ENCODED_POLYLINE + "~"), [])

    def test_decode_polyline_round_trips_generated_polyline(self):
        points = [
            {"lat": 28.6139, "lng": 77.2090},
            {"lat": 26.9124, "lng": 75.7873},
            {"lat": 23.0225, "lng": 72.5714},
            {"lat": 19.0760, "lng": 72.8777},
        ]
        encoded = _encode_polyline(points)
        self.assertEqual(google_routes.decode_polyline(encoded), points)

    def test_decode_polyline_rejects_out_of_range_coordinates(self):
        encoded = _encode_polyline([{"lat": 120.0, "lng": 0.0}, {"lat": 10.0, "lng": 10.0}])
        self.assertEqual(google_routes.decode_polyline(encoded), [])

    def test_compute_route_returns_none_for_malformed_waypoints(self):
        for bad_waypoints in (
            [ORIGIN],
            [ORIGIN, {"lat": DESTINATION["lat"]}],
            [ORIGIN, {"lat": "north", "lng": 1.0}],
            [ORIGIN, None],
            "not-a-list",
        ):
            with patch.object(google_routes.urllib.request, "urlopen") as urlopen:
                result = google_routes.compute_route(
                    bad_waypoints, api_key="test-key", timeout=5.0
                )
            self.assertIsNone(result)
            urlopen.assert_not_called()

    def test_compute_route_accepts_four_waypoints_with_three_legs(self):
        fourth = {"lat": 21.1702, "lng": 72.8311}
        response = {
            "routes": [
                {
                    "distanceMeters": 2000000,
                    "duration": "20000s",
                    "polyline": {"encodedPolyline": ENCODED_POLYLINE},
                    "legs": [
                        {"distanceMeters": 500000, "duration": "5000s"},
                        {"distanceMeters": 600000, "duration": "6000s"},
                        {"distanceMeters": 900000, "duration": "9000s"},
                    ],
                }
            ]
        }
        with patch.object(
            google_routes.urllib.request, "urlopen", return_value=_FakeResponse(response)
        ):
            result = google_routes.compute_route(
                [ORIGIN, STOP, DESTINATION, fourth],
                api_key="test-key",
                timeout=5.0,
            )
        self.assertIsNotNone(result)
        self.assertEqual(len(result["legs"]), 3)
        self.assertEqual(result["legs"][2]["distance"], 900000.0)

    def test_compute_route_rejects_four_waypoints_with_two_legs(self):
        fourth = {"lat": 21.1702, "lng": 72.8311}
        response = {
            "routes": [
                {
                    "distanceMeters": 2000000,
                    "duration": "20000s",
                    "polyline": {"encodedPolyline": ENCODED_POLYLINE},
                    "legs": [
                        {"distanceMeters": 500000, "duration": "5000s"},
                        {"distanceMeters": 600000, "duration": "6000s"},
                    ],
                }
            ]
        }
        with patch.object(
            google_routes.urllib.request, "urlopen", return_value=_FakeResponse(response)
        ):
            result = google_routes.compute_route(
                [ORIGIN, STOP, DESTINATION, fourth],
                api_key="test-key",
                timeout=5.0,
            )
        self.assertIsNone(result)


def _encode_polyline(points: list[dict[str, float]]) -> str:
    """Minimal offline Google encoded-polyline encoder used by decoder tests."""

    def encode_value(value: int) -> str:
        value = ~(value << 1) if value < 0 else value << 1
        chunks = []
        while value >= 0x20:
            chunks.append(chr((0x20 | (value & 0x1F)) + 63))
            value >>= 5
        chunks.append(chr(value + 63))
        return "".join(chunks)

    encoded = []
    previous_lat = 0
    previous_lng = 0
    for point in points:
        lat = int(round(point["lat"] * 1e5))
        lng = int(round(point["lng"] * 1e5))
        encoded.append(encode_value(lat - previous_lat))
        encoded.append(encode_value(lng - previous_lng))
        previous_lat = lat
        previous_lng = lng
    return "".join(encoded)


class GoogleRoutesConfigValidationTests(unittest.TestCase):
    def test_valid_config_without_key_returns_fallback_warning(self):
        warnings = domain.validate_google_routing_config(
            provider="google",
            api_key="",
            url="https://routes.googleapis.com/directions/v2:computeRoutes",
            timeout_seconds=8.0,
        )
        self.assertEqual(len(warnings), 1)
        self.assertIn("GOOGLE_MAPS_API_KEY is empty", warnings[0])

    def test_valid_config_with_key_has_no_warnings(self):
        warnings = domain.validate_google_routing_config(
            provider="google",
            api_key="AIza" + ("x" * 35),
            url="https://routes.googleapis.com/directions/v2:computeRoutes",
            timeout_seconds=8.0,
        )
        self.assertEqual(warnings, [])

    def test_invalid_provider_raises(self):
        with self.assertRaisesRegex(ValueError, "ROUTING_PROVIDER"):
            domain.validate_google_routing_config(
                provider="invalid",
                api_key="",
                url="https://routes.googleapis.com/directions/v2:computeRoutes",
                timeout_seconds=8.0,
            )

    def test_non_https_url_raises(self):
        with self.assertRaisesRegex(ValueError, "must use https"):
            domain.validate_google_routing_config(
                provider="google",
                api_key="AIza" + ("x" * 35),
                url="http://routes.googleapis.com/directions/v2:computeRoutes",
                timeout_seconds=8.0,
            )

    def test_untrusted_host_raises(self):
        with self.assertRaisesRegex(ValueError, "host must be"):
            domain.validate_google_routing_config(
                provider="google",
                api_key="AIza" + ("x" * 35),
                url="https://example.com/directions/v2:computeRoutes",
                timeout_seconds=8.0,
            )

    def test_invalid_timeout_raises(self):
        with self.assertRaisesRegex(ValueError, "GOOGLE_ROUTES_TIMEOUT_SECONDS"):
            domain.validate_google_routing_config(
                provider="google",
                api_key="AIza" + ("x" * 35),
                url="https://routes.googleapis.com/directions/v2:computeRoutes",
                timeout_seconds=0,
            )

    def test_api_key_never_appears_in_validation_errors(self):
        api_key = "secret-key-value-that-must-not-appear"
        with self.assertRaises(ValueError) as caught:
            domain.validate_google_routing_config(
                provider="google",
                api_key=api_key,
                url="http://example.com/directions/v2:computeRoutes",
                timeout_seconds=8.0,
            )
        self.assertNotIn(api_key, str(caught.exception))


class DomainGoogleIntegrationTests(unittest.TestCase):
    def setUp(self):
        domain._route_waypoints_cache.clear()

    def tearDown(self):
        domain._route_waypoints_cache.clear()

    def test_route_waypoints_uses_google_when_enabled(self):
        google_result = {
            "distanceKm": 450.5,
            "durationMinutes": 400.0,
            "geometry": [ORIGIN, STOP, DESTINATION],
            "source": "google",
            "legs": [
                {"distance": 200000.0, "duration": 10000.0},
                {"distance": 250500.0, "duration": 14000.0},
            ],
        }
        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", "test-key"),
            patch.object(domain, "ROUTING_PROVIDER", "google"),
            patch.object(
                domain.google_routes, "compute_route", return_value=google_result
            ) as compute_route,
        ):
            waypoints = [ORIGIN, STOP, DESTINATION]
            result = domain.route_waypoints(waypoints, fallback_hour=12)

        self.assertEqual(result["source"], "google")
        self.assertEqual(result["distanceKm"], 450.5)
        self.assertEqual(len(result["legs"]), 2)
        compute_route.assert_called_once()
        self.assertEqual(compute_route.call_args.args[0], waypoints)

    def test_recommend_route_reports_google_as_route_source(self):
        request = TripRequest(
            origin=Coordinates(lat=19.076, lng=72.8777),
            destination=Coordinates(lat=18.5204, lng=73.8567),
            departureTime="2026-03-29T09:30:00+00:00",
            startingSoc=90,
            reserveSoc=15,
            vehicle=VehicleInput(
                batteryCapacityKwh=75,
                efficiencyKmPerKwh=6.4,
                maxChargingPowerKw=90,
                connectorType="CCS2",
            ),
        )
        google_result = {
            "distanceKm": 150.0,
            "durationMinutes": 180.0,
            "geometry": [ORIGIN, DESTINATION],
            "source": "google",
        }

        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", "test-key"),
            patch.object(domain, "ROUTING_PROVIDER", "google"),
            patch.object(
                domain.google_routes, "compute_route", return_value=google_result
            ),
        ):
            result = routing.recommend_route(request, [], lambda *_: None)

        self.assertTrue(result["feasible"])
        self.assertEqual(result["routeSource"], "google")
        self.assertEqual(result["bestRoute"]["routeSource"], "google")
        self.assertGreaterEqual(len(result["bestRoute"]["geometry"]), 2)

    def test_repeated_google_route_requests_use_cache(self):
        google_result = {
            "distanceKm": 450.5,
            "durationMinutes": 400.0,
            "geometry": [ORIGIN, STOP, DESTINATION],
            "source": "google",
            "legs": [
                {"distance": 200000.0, "duration": 10000.0},
                {"distance": 250500.0, "duration": 14000.0},
            ],
        }
        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", "test-key"),
            patch.object(domain, "ROUTING_PROVIDER", "google"),
            patch.object(
                domain.google_routes, "compute_route", return_value=google_result
            ) as compute_route,
        ):
            first = domain.route_waypoints(
                [ORIGIN, STOP, DESTINATION], fallback_hour=12
            )
            second = domain.route_waypoints(
                [ORIGIN, STOP, DESTINATION], fallback_hour=12
            )

        compute_route.assert_called_once()
        self.assertEqual(first, second)
        self.assertEqual(second["source"], "google")
        self.assertEqual(second["geometry"], google_result["geometry"])
        self.assertEqual(second["distanceKm"], google_result["distanceKm"])
        self.assertEqual(second["durationMinutes"], google_result["durationMinutes"])
        self.assertEqual(second["legs"], google_result["legs"])

    def test_switching_providers_never_returns_wrong_provider_cache(self):
        google_result = {
            "distanceKm": 150.0,
            "durationMinutes": 180.0,
            "geometry": [ORIGIN, DESTINATION],
            "source": "google",
            "legs": [{"distance": 150000.0, "duration": 10800.0}],
        }
        osrm_response = {
            "routes": [
                {
                    "distance": 160000,
                    "duration": 9000,
                    "geometry": {
                        "coordinates": [
                            [ORIGIN["lng"], ORIGIN["lat"]],
                            [
                                (ORIGIN["lng"] + DESTINATION["lng"]) / 2,
                                (ORIGIN["lat"] + DESTINATION["lat"]) / 2,
                            ],
                            [DESTINATION["lng"], DESTINATION["lat"]],
                        ]
                    },
                    "legs": [{"distance": 160000, "duration": 9000}],
                }
            ]
        }

        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", "test-key"),
            patch.object(domain, "ROUTING_PROVIDER", "google"),
            patch.object(
                domain.google_routes, "compute_route", return_value=google_result
            ),
        ):
            google_cached = domain.route_waypoints(
                [ORIGIN, DESTINATION], fallback_hour=12
            )

        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", ""),
            patch.object(domain, "ROUTING_PROVIDER", "osrm"),
            patch.object(domain, "traffic_multiplier", return_value=1.0),
            patch.object(
                domain.urllib.request,
                "urlopen",
                return_value=_FakeResponse(osrm_response),
            ),
        ):
            osrm_cached = domain.route_waypoints(
                [ORIGIN, DESTINATION], fallback_hour=12
            )

        self.assertEqual(google_cached["source"], "google")
        self.assertEqual(osrm_cached["source"], "osrm")
        self.assertNotEqual(google_cached["geometry"], osrm_cached["geometry"])

        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", "test-key"),
            patch.object(domain, "ROUTING_PROVIDER", "google"),
            patch.object(domain.google_routes, "compute_route") as compute_route,
        ):
            google_again = domain.route_waypoints(
                [ORIGIN, DESTINATION], fallback_hour=12
            )

        compute_route.assert_not_called()
        self.assertEqual(google_again, google_cached)
        self.assertEqual(google_again["source"], "google")

    def test_route_segment_cache_preserves_google_legs_and_provider_switch(self):
        google_result = {
            "distanceKm": 100.0,
            "durationMinutes": 90.0,
            "providerDriveMinutes": 90.004,
            "geometry": [ORIGIN, DESTINATION],
            "source": "google",
            "legs": [{"distance": 100000.0, "duration": 5400.0}],
        }
        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", "test-key"),
            patch.object(domain, "ROUTING_PROVIDER", "google"),
            patch.object(
                domain.google_routes, "compute_route", return_value=google_result
            ),
        ):
            segment = domain.route_segment(ORIGIN, DESTINATION, fallback_hour=12)

        self.assertEqual(segment["source"], "google")
        self.assertEqual(segment["distanceKm"], 100.0)
        self.assertEqual(segment["durationMinutes"], 90.0)
        self.assertEqual(segment["providerDriveMinutes"], 90.004)
        self.assertEqual(segment["geometry"], [ORIGIN, DESTINATION])
        self.assertEqual(segment["legs"], google_result["legs"])

        osrm_response = {
            "routes": [
                {
                    "distance": 160000,
                    "duration": 9000,
                    "geometry": {
                        "coordinates": [
                            [ORIGIN["lng"], ORIGIN["lat"]],
                            [
                                (ORIGIN["lng"] + DESTINATION["lng"]) / 2,
                                (ORIGIN["lat"] + DESTINATION["lat"]) / 2,
                            ],
                            [DESTINATION["lng"], DESTINATION["lat"]],
                        ]
                    },
                    "legs": [{"distance": 160000, "duration": 9000}],
                }
            ]
        }
        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", ""),
            patch.object(domain, "ROUTING_PROVIDER", "osrm"),
            patch.object(domain, "traffic_multiplier", return_value=1.0),
            patch.object(
                domain.urllib.request,
                "urlopen",
                return_value=_FakeResponse(osrm_response),
            ),
        ):
            osrm_segment = domain.route_segment(ORIGIN, DESTINATION, fallback_hour=12)

        self.assertEqual(osrm_segment["source"], "osrm")
        self.assertEqual(osrm_segment["distanceKm"], 160.0)
        self.assertNotEqual(osrm_segment["geometry"], segment["geometry"])

        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", "test-key"),
            patch.object(domain, "ROUTING_PROVIDER", "google"),
            patch.object(domain.google_routes, "compute_route") as compute_route,
        ):
            cached_google_segment = domain.route_segment(
                ORIGIN, DESTINATION, fallback_hour=12
            )

        compute_route.assert_not_called()
        self.assertEqual(cached_google_segment["providerDriveMinutes"], 90.004)
        self.assertEqual(cached_google_segment["source"], "google")
        self.assertEqual(cached_google_segment["legs"], google_result["legs"])

    def test_malformed_google_geometry_falls_back_to_osrm(self):
        osrm_response = {
            "routes": [
                {
                    "distance": 100000,
                    "duration": 3600,
                    "geometry": {
                        "coordinates": [
                            [ORIGIN["lng"], ORIGIN["lat"]],
                            [DESTINATION["lng"], DESTINATION["lat"]],
                        ]
                    },
                    "legs": [{"distance": 100000, "duration": 3600}],
                }
            ]
        }
        malformed_google = {
            "routes": [
                {
                    "distanceMeters": 100000,
                    "duration": "3600s",
                    "polyline": {"encodedPolyline": ENCODED_POLYLINE[:-1]},
                    "legs": [{"distanceMeters": 100000, "duration": "3600s"}],
                }
            ]
        }

        def fake_urlopen(request, timeout=None):
            url = getattr(request, "full_url", request)
            if "routes.googleapis.com" in url:
                return _FakeResponse(malformed_google)
            return _FakeResponse(osrm_response)

        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", "test-key"),
            patch.object(domain, "ROUTING_PROVIDER", "google"),
            patch.object(domain.urllib.request, "urlopen", side_effect=fake_urlopen),
        ):
            result = domain.route_waypoints([ORIGIN, DESTINATION], fallback_hour=12)

        self.assertEqual(result["source"], "osrm")
        self.assertEqual(result["distanceKm"], 100.0)

    def test_cache_key_distinguishes_provider_and_hour(self):
        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", "test-key"),
            patch.object(domain, "ROUTING_PROVIDER", "google"),
        ):
            google_key = domain._routing_cache_key([ORIGIN, DESTINATION], 12)
            google_key_later = domain._routing_cache_key([ORIGIN, DESTINATION], 13)

        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", ""),
            patch.object(domain, "ROUTING_PROVIDER", "google"),
        ):
            osrm_key = domain._routing_cache_key([ORIGIN, DESTINATION], 12)

        self.assertEqual(google_key[0], "google")
        self.assertEqual(osrm_key[0], "osrm")
        self.assertNotEqual(google_key, osrm_key)
        self.assertNotEqual(google_key, google_key_later)

    def test_extract_leg_infos_accepts_google_multi_leg_response(self):
        from services.platform.routing import _extract_leg_infos

        waypoints = [ORIGIN, STOP, DESTINATION]
        overall_info = {
            "distanceKm": 450.5,
            "durationMinutes": 400.0,
            "geometry": [ORIGIN, STOP, DESTINATION],
            "source": "google",
            "legs": [
                {"distance": 200000, "duration": 10000},
                {"distance": 250500, "duration": 14000},
            ],
        }

        leg_infos = _extract_leg_infos(overall_info, waypoints, departure_hour=12)

        self.assertEqual(len(leg_infos), 2)
        self.assertEqual(leg_infos[0]["distanceKm"], 200.0)
        self.assertEqual(leg_infos[1]["distanceKm"], 250.5)
        self.assertGreater(leg_infos[0]["durationMinutes"], 0)
        self.assertGreater(leg_infos[1]["durationMinutes"], 0)

    def test_extract_leg_infos_attributes_google_legs_to_google(self):
        from services.platform.routing import _extract_leg_infos, average_speed

        waypoints = [ORIGIN, STOP, DESTINATION]
        overall_info = {
            "distanceKm": 450.5,
            "durationMinutes": 400.0,
            "geometry": [ORIGIN, STOP, DESTINATION],
            "source": "google",
            "legs": [
                {"distance": 200000, "duration": 10000},
                {"distance": 250500, "duration": 14000},
            ],
        }

        leg_infos = _extract_leg_infos(overall_info, waypoints, departure_hour=12)

        self.assertEqual([leg["source"] for leg in leg_infos], ["google", "google"])
        self.assertEqual([leg["distanceKm"] for leg in leg_infos], [200.0, 250.5])
        speed = average_speed(12)
        self.assertEqual(leg_infos[0]["durationMinutes"], round((200.0 / speed) * 60, 2))
        self.assertEqual(leg_infos[1]["durationMinutes"], round((250.5 / speed) * 60, 2))

    def test_extract_leg_infos_attributes_osrm_legs_to_osrm(self):
        from services.platform.routing import _extract_leg_infos, average_speed

        waypoints = [ORIGIN, STOP, DESTINATION]
        overall_info = {
            "distanceKm": 450.5,
            "durationMinutes": 400.0,
            "geometry": [ORIGIN, STOP, DESTINATION],
            "source": "osrm",
            "legs": [
                {"distance": 200000, "duration": 10000},
                {"distance": 250500, "duration": 14000},
            ],
        }

        leg_infos = _extract_leg_infos(overall_info, waypoints, departure_hour=12)

        self.assertEqual([leg["source"] for leg in leg_infos], ["osrm", "osrm"])
        speed = average_speed(12)
        self.assertEqual(leg_infos[0]["durationMinutes"], round((200.0 / speed) * 60, 2))

    def test_route_segment_uses_google_when_enabled(self):
        google_result = {
            "distanceKm": 100.0,
            "durationMinutes": 90.0,
            "geometry": [ORIGIN, DESTINATION],
            "source": "google",
            "legs": [{"distance": 100000.0, "duration": 5400.0}],
        }
        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", "test-key"),
            patch.object(domain, "ROUTING_PROVIDER", "google"),
            patch.object(
                domain.google_routes, "compute_route", return_value=google_result
            ),
        ):
            result = domain.route_segment(ORIGIN, DESTINATION, fallback_hour=12)

        self.assertEqual(result["source"], "google")
        self.assertEqual(result["durationMinutes"], 90.0)

    def test_route_waypoints_falls_back_to_osrm_when_google_fails(self):
        osrm_response = {
            "routes": [
                {
                    "distance": 100000,
                    "duration": 3600,
                    "geometry": {
                        "coordinates": [
                            [ORIGIN["lng"], ORIGIN["lat"]],
                            [DESTINATION["lng"], DESTINATION["lat"]],
                        ]
                    },
                    "legs": [{"distance": 100000, "duration": 3600}],
                }
            ]
        }
        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", "test-key"),
            patch.object(domain, "ROUTING_PROVIDER", "google"),
            patch.object(domain.google_routes, "compute_route", return_value=None),
            patch.object(
                domain.urllib.request,
                "urlopen",
                return_value=_FakeResponse(osrm_response),
            ),
        ):
            result = domain.route_waypoints([ORIGIN, DESTINATION], fallback_hour=12)

        self.assertEqual(result["source"], "osrm")
        self.assertEqual(result["distanceKm"], 100.0)

    def test_route_waypoints_falls_back_to_heuristic_when_all_providers_fail(self):
        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", ""),
            patch.object(domain, "ROUTING_PROVIDER", "google"),
            patch.object(
                domain.urllib.request,
                "urlopen",
                side_effect=urllib.error.URLError("offline"),
            ),
        ):
            result = domain.route_waypoints([ORIGIN, DESTINATION], fallback_hour=12)

        self.assertEqual(result["source"], "heuristic")
        self.assertGreater(result["distanceKm"], 0)
        self.assertGreaterEqual(len(result["geometry"]), 2)

    def test_google_is_skipped_without_api_key(self):
        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", ""),
            patch.object(domain, "ROUTING_PROVIDER", "google"),
            patch.object(domain.google_routes, "compute_route") as compute_route,
        ):
            result = domain._try_google_route([ORIGIN, DESTINATION])

        self.assertIsNone(result)
        compute_route.assert_not_called()

    def test_google_is_skipped_when_provider_is_osrm(self):
        with (
            patch.object(domain, "GOOGLE_MAPS_API_KEY", "test-key"),
            patch.object(domain, "ROUTING_PROVIDER", "osrm"),
            patch.object(domain.google_routes, "compute_route") as compute_route,
        ):
            result = domain._try_google_route([ORIGIN, DESTINATION])

        self.assertIsNone(result)
        compute_route.assert_not_called()


if __name__ == "__main__":
    unittest.main()
