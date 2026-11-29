from __future__ import annotations

import unittest
from datetime import UTC, datetime
from unittest.mock import patch

from services.platform import routing
from services.platform.domain import average_speed, road_distance_km
from services.platform.models import Coordinates, TripRequest, VehicleInput
from services.platform.repository import load_stations
from services.platform.tests.offline_osrm import offline_osrm
from services.routing_service.main import build_forecast_resolver


def _request(*, starting_soc: float = 80.0, reserve_soc: float = 15.0) -> TripRequest:
    return TripRequest(
        origin=Coordinates(lat=28.0, lng=77.2),
        destination=Coordinates(lat=29.0, lng=77.2),
        departureTime=datetime(2026, 3, 29, 9, 0, tzinfo=UTC).isoformat(),
        startingSoc=starting_soc,
        reserveSoc=reserve_soc,
        vehicle=VehicleInput(
            batteryCapacityKwh=60,
            efficiencyKmPerKwh=6.0,
            maxChargingPowerKw=50,
            connectorType="CCS2",
        ),
    )


def _station(
    station_id: str = "compatible",
    *,
    lat: float = 28.55,
    lng: float = 77.2,
    connector: str = "CCS2",
    price: float = 22.0,
    reliability: float = 0.85,
) -> dict:
    return {
        "id": station_id,
        "name": station_id,
        "coordinates": {"lat": lat, "lng": lng},
        "connectorType": connector,
        "connectorTypes": [connector],
        "maxPowerKw": 100,
        "totalPorts": 4,
        "basePricePerKwh": 20.0,
        "priceSensitivity": 1.0,
        "reliabilityScore": reliability,
        "areaType": "highway",
        "demandProfile": "commuter_corridor",
        "busyFactor": 0.5,
        "amenityScore": 0.8,
    }


def _forecast(station_id: str) -> dict:
    return {
        "stationId": station_id,
        "availablePorts": 2,
        "availabilityRatio": 0.8,
        "predictedWaitMinutes": 6,
        "currentPricePerKwh": 21.0,
        "predictedPricePerKwh": 22.0,
        "trafficMultiplier": 1.0,
        "timestamp": datetime(2026, 3, 29, 9, 0, tzinfo=UTC).isoformat(),
        "confidence": 0.8,
        "demandIndex": 0.5,
    }


def _forecast_resolver(station_id: str, offset_minutes: float) -> dict:
    return _forecast(station_id)


def _fake_route_segment(a: dict, b: dict, fallback_hour: int) -> dict:
    distance = road_distance_km(a, b)
    speed = average_speed(fallback_hour)
    return {
        "distanceKm": round(distance, 2),
        "durationMinutes": round((distance / speed) * 60, 2),
        "geometry": [a, b],
        "source": "mock",
    }


def _fake_route_waypoints(waypoints: list[dict], fallback_hour: int = 12) -> dict:
    legs = []
    total_distance = 0.0
    total_duration = 0.0
    speed = average_speed(fallback_hour)
    for start, end in zip(waypoints, waypoints[1:]):
        distance = road_distance_km(start, end)
        duration = (distance / speed) * 60
        total_distance += distance
        total_duration += duration
        legs.append({"distance": distance * 1000, "duration": duration * 60})
    return {
        "geometry": waypoints,
        "distanceKm": round(total_distance, 2),
        "durationMinutes": round(total_duration, 2),
        "source": "mock",
        "legs": legs,
    }


class EVOfflineRegressionTests(unittest.TestCase):
    def setUp(self):
        self._offline = offline_osrm()
        self._offline.start()
        self.addCleanup(self._offline.stop)

    def test_battery_soc_and_charging_calculation(self):
        request = _request(starting_soc=80, reserve_soc=15)
        request.planningMode = "demo"
        station = _station()
        stop = routing.build_stop(
            request,
            station,
            current_soc=80,
            segment_distance_km=120,
            next_leg_distance_km=100,
            forecast=_forecast(station["id"]),
        )

        self.assertIsNotNone(stop)
        full_range = request.vehicle.batteryCapacityKwh * request.vehicle.efficiencyKmPerKwh
        arrival = 80 - (120 / full_range) * 100 * 1.10
        expected_arrival = round(arrival, 2)
        required_departure = request.reserveSoc + (100 / full_range) * 100 * 1.10 + 12
        expected_departure = round(required_departure, 2)
        raw_energy = (required_departure - arrival) / 100 * request.vehicle.batteryCapacityKwh
        expected_energy = round(raw_energy, 2)

        self.assertEqual(stop["arrivalSoc"], expected_arrival)
        self.assertEqual(stop["departureSoc"], expected_departure)
        self.assertEqual(stop["chargedEnergyKwh"], expected_energy)
        self.assertEqual(stop["chargingCost"], round(raw_energy * 22.0, 2))
        self.assertGreater(stop["chargingMinutes"], 0)

    def test_reserve_soc_constraint_rejects_stop(self):
        request = _request(starting_soc=80, reserve_soc=15)
        station = _station()

        stop = routing.build_stop(
            request,
            station,
            current_soc=80,
            segment_distance_km=240,
            next_leg_distance_km=50,
            forecast=_forecast(station["id"]),
        )

        self.assertIsNone(stop)

    def test_station_selection_uses_connector_compatibility(self):
        request = _request(starting_soc=45, reserve_soc=15)
        compatible = _station("compatible", lat=28.55, lng=77.2, connector="CCS2")
        incompatible = _station("incompatible", lat=28.55, lng=77.2, connector="CHAdeMO")

        with (
            patch.object(routing, "route_segment", side_effect=_fake_route_segment),
            patch.object(routing, "route_waypoints", side_effect=_fake_route_waypoints),
        ):
            result = routing.recommend_route(
                request, [incompatible, compatible], _forecast_resolver
            )

        self.assertTrue(result["feasible"])
        stops = result["bestRoute"]["stops"]
        self.assertGreaterEqual(len(stops), 1)
        self.assertTrue(all(stop["station"]["id"] == "compatible" for stop in stops))
        self.assertTrue(
            all(stop["station"]["connectorType"] == "CCS2" for stop in stops)
        )

    def test_demo_charging_stop_rejects_unavailable_or_incompatible(self):
        request = _request(starting_soc=80, reserve_soc=15)
        request.planningMode = "demo"
        station = _station()
        forecast_no_ports = {**_forecast(station["id"]), "availablePorts": 0}

        self.assertIsNone(
            routing.build_stop(
                request, station, 80, 50, 50, forecast_no_ports
            )
        )

        incompatible_vehicle = request.model_copy(
            update={
                "vehicle": request.vehicle.model_copy(
                    update={"connectorType": "TYPE2"}
                )
            }
        )
        self.assertIsNone(
            routing.build_stop(
                incompatible_vehicle,
                station,
                80,
                50,
                50,
                _forecast(station["id"]),
            )
        )

    def test_route_scoring_and_ranking(self):
        request = _request(starting_soc=90, reserve_soc=15)
        fast_route = routing.route_option(
            request,
            "Fast Route",
            [],
            [],
            direct_distance_km=100,
            total_distance_km=100,
            total_drive_minutes=80,
            route_source="mock",
        )
        slow_route = routing.route_option(
            request,
            "Slow Route",
            [],
            [],
            direct_distance_km=100,
            total_distance_km=200,
            total_drive_minutes=200,
            route_source="mock",
        )

        self.assertGreater(fast_route["score"], slow_route["score"])

        finalized = routing.finalize_routes([fast_route, slow_route], request)
        self.assertEqual(finalized[0]["routeCategory"], "recommended")
        self.assertEqual(finalized[0]["weightedScore"], finalized[0]["score"])
        self.assertTrue(finalized[0]["isParetoOptimal"])
        self.assertFalse(finalized[1]["isParetoOptimal"])
        self.assertGreater(finalized[1]["dominanceCount"], 0)

    def test_rank_modes_use_validated_cost_and_time_and_skip_infeasible_routes(self):
        request = _request()
        fast = routing.route_option(request, "Fast", [], [], 100, 100, 100, "osrm")
        cheap = routing.route_option(request, "Cheap", [], [], 100, 100, 120, "osrm")
        blocked = routing.route_option(request, "Blocked", [], [], 100, 100, 80, "osrm")
        fast["totalChargingCost"] = 568
        cheap["totalChargingCost"] = 510
        blocked["feasible"] = False

        for mode, expected in (("cheapest", cheap), ("fastest", fast)):
            with self.subTest(mode=mode):
                finalized = routing.finalize_routes(
                    [blocked, fast, cheap], request.model_copy(update={"mode": mode})
                )
                self.assertIs(finalized[0], expected)
                self.assertIs(finalized[-1], blocked)
                self.assertFalse(blocked["isParetoOptimal"])

    def test_known_cost_ranks_first_and_unknown_cost_is_not_fabricated(self):
        request = _request().model_copy(update={"mode": "cheapest"})
        quoted = routing.route_option(request, "Quoted", [], [], 100, 100, 120, "osrm")
        unknown = routing.route_option(request, "Unknown", [], [], 100, 100, 90, "osrm")
        quoted["totalChargingCost"] = 500
        unknown["totalChargingCost"] = None
        ranked = routing.finalize_routes([quoted, unknown], request)
        self.assertIs(ranked[0], quoted)
        self.assertIn("known cost rank first", unknown["costRankingNote"])
        self.assertEqual(unknown["chargingCostEstimateInr"],
                         dict(value=None, low=None, high=None, source="unknown", as_of=None))
        self.assertEqual(quoted["chargingCostEstimateInr"]["value"], 500)
        self.assertNotIn("cheapest", [route["routeCategory"] for route in ranked])
        self.assertEqual(routing.tradeoff_chart(ranked), [])
        quoted["totalChargingCost"] = None
        ranked = routing.finalize_routes(ranked, request)
        self.assertTrue(all(route["routeCategory"] != "cheapest" for route in ranked))
        self.assertTrue(all(route["totalChargingCost"] is None for route in ranked))
        self.assertTrue(all("ordered by planned time" in route["costRankingNote"] for route in ranked))

    def test_direct_route_reports_battery_charge_at_destination(self):
        request = _request(starting_soc=95)
        with (
            patch.object(routing, "route_segment", side_effect=_fake_route_segment),
            patch.object(routing, "route_waypoints", side_effect=_fake_route_waypoints),
        ):
            route = routing.recommend_route(request, [], _forecast_resolver)["bestRoute"]

        expected_final_soc = request.startingSoc - (
            route["totalDistanceKm"] / routing.full_range_km(request)
        ) * 100 * 1.10
        self.assertTrue(route["feasible"])
        self.assertAlmostEqual(route["finalSoc"], expected_final_soc, places=2)
        estimate = route["energyEstimateKwh"]
        self.assertEqual(estimate["source"], "physics")
        self.assertTrue(estimate["as_of"])
        self.assertAlmostEqual(estimate["high"], 1.10 * estimate["value"])
        self.assertAlmostEqual(estimate["low"], 0.90 * estimate["value"])
        self.assertEqual(route["minimumArrivalSoc"], route["finalSoc"])

    def test_forecast_uses_india_time_for_equivalent_departure_timestamps(self):
        station_id = load_stations()[0].id
        evening_utc = build_forecast_resolver("2026-11-27T18:45:00Z")(station_id, 20)
        evening_ist = build_forecast_resolver("2026-11-28T00:15:00+05:30")(station_id, 20)

        self.assertEqual(evening_utc, evening_ist)
        self.assertEqual(evening_utc["timestamp"], "2026-11-28T00:35:00+05:30")


if __name__ == "__main__":
    unittest.main()
