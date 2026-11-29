import unittest
from unittest.mock import patch

from pydantic import ValidationError

from services.platform import routing
from services.platform.models import TripRequest
from services.platform.tests.test_ev_offline_regression import _forecast, _request, _station


class ChargerGraphTests(unittest.TestCase):
    def setUp(self):
        self.trip = _request(starting_soc=95, reserve_soc=10)
        self.trip.vehicle.batteryCapacityKwh = 10
        self.trip.vehicle.efficiencyKmPerKwh = 10
        self.trip.departureTime = "2026-11-28T09:00:00+05:30"
        self.trip.destination.lat = 30
        self.stations = [_station(name, lat=lat) for name, lat in
                         (("dead", 28.51), ("A", 28.4), ("B", 29), ("C", 29.5))]
        self.checked = []
        self.edges = {(28, 28.51), (28, 28.4), (28.4, 29), (29, 29.5), (29.5, 30)}

    def road(self, a, b, hour):
        edge = (a["lat"], b["lat"])
        self.checked.append(edge)
        return dict(distanceKm=75 if edge in self.edges else 240,
                    durationMinutes=30, providerDriveMinutes=20 if edge in self.edges else 100, geometry=[a, b], source="osrm")

    def forecast(self, name, offset):
        return dict(_forecast(name), predictedWaitMinutes=35, predictedPricePerKwh=10 if offset < 90 else 30,
                    offset=offset)

    def plan(self, forecast=None):
        with patch.object(routing, "route_segment", self.road):
            return routing.recommend_route(self.trip, self.stations, forecast or self.forecast)

    def test_demo_backtracks_and_prices_at_final_arrivals(self):
        self.trip.planningMode = "demo"
        result = self.plan()
        r = result["bestRoute"]
        self.assertTrue(result["feasible"])
        self.assertLess(self.checked.index((28, 28.51)), self.checked.index((28, 28.4)))
        self.assertEqual([s["station"]["id"] for s in r["stops"]], ["A", "B", "C"])
        self.assertEqual(r["providerDriveMinutes"], 80)
        self.assertEqual(r["totalDriveMinutes"], 120)
        eta = 30
        for s in r["stops"]:
            self.assertEqual(s["forecast"]["offset"], eta)
            self.assertEqual(s["forecast"]["predictedPricePerKwh"], 10 if eta < 90 else 30)
            eta += s["chargingMinutes"] + s["waitMinutes"] + 30
        self.assertEqual(eta, r["totalTravelMinutes"])
        self.assertEqual(r["totalChargingCost"], round(sum(s["chargingCost"] for s in r["stops"]), 2))
        self.assertGreaterEqual(r["minimumArrivalSoc"], 10)

    def test_incomplete_or_unsupported_provider_has_no_route_baseline(self):
        for override in ({"source": "google"}, {"providerDriveMinutes": None}, {"source": "other"}):
            def partial(a, b, hour):
                leg = self.road(a, b, hour)
                if a["lat"] == 29:
                    leg.update(override)
                return leg

            with self.subTest(override=override), patch.object(routing, "route_segment", partial):
                route = routing.recommend_route(self.trip, self.stations, self.forecast)["bestRoute"]
                self.assertTrue(route["feasible"])
                self.assertIsNone(route["providerDriveMinutes"])
                self.assertEqual(route["roadLegs"][0]["providerDriveMinutes"], 20)

    def test_supported_mixed_route_preserves_raw_per_leg_provider_eta(self):
        def mixed(a, b, hour):
            leg = self.road(a, b, hour)
            if (a["lat"], b["lat"]) == (29, 29.5):
                leg["source"] = "mapbox"
            return leg

        with patch.object(routing, "route_segment", mixed):
            route = routing.recommend_route(self.trip, self.stations)["bestRoute"]
        self.assertTrue(route["feasible"])
        self.assertEqual(route["routeSource"], "mixed")
        self.assertEqual([leg["routeSource"] for leg in route["roadLegs"]],
                         ["osrm", "osrm", "mapbox", "osrm"])
        self.assertEqual(route["providerDriveMinutes"], 80)
        self.assertEqual(route["totalDriveMinutes"], 120)

    def test_demo_unusable_bridge_blocks_route(self):
        self.trip.planningMode = "demo"
        for patch_fields in (dict(liveStatus="Planned For Future Date"), dict(isOperational=False),
                             dict(liveStatus="Closed"), dict(availablePorts=0), dict(totalPorts=0)):
            with self.subTest(patch_fields=patch_fields):
                with patch.dict(self.stations[2], patch_fields):
                    self.assertFalse(self.plan()["feasible"])
        for unavailable in (None, dict(_forecast("B"), availablePorts=0)):
            self.assertFalse(self.plan(lambda name, eta: unavailable if name == "B" else self.forecast(name, eta))["feasible"])

    def test_normal_ignores_simulated_and_historical_outages(self):
        with patch.dict(self.stations[2], dict(isOperational=False, availablePorts=0, totalPorts=0)):
            route = self.plan(lambda *_: self.fail("Normal planning requested a forecast"))["bestRoute"]
        self.assertTrue(route["feasible"])
        self.assertEqual([stop["station"]["id"] for stop in route["stops"]], ["A", "B", "C"])
        self.assertEqual(route["providerDriveMinutes"], 80)
        self.assertIsNone(route["totalWaitMinutes"])
        self.assertIsNone(route["totalChargingCost"])
        self.assertIsNone(route["totalTravelMinutes"])
        self.assertGreater(route["plannedMinutes"], route["totalDriveMinutes"])
        for stop in route["stops"]:
            self.assertEqual(stop["availabilityState"], "unknown")
            self.assertIsNone(stop["forecast"])
            self.assertIsNone(stop["chargingCost"])
            self.assertIsNone(stop["waitMinutes"])

    def test_normal_respects_evidence_based_restrictions(self):
        for evidence in (dict(sourceAccessTypeId=2), dict(stationType="mobile"),
                         dict(catalogStatus="planned"), dict(dataSource="synthetic")):
            with self.subTest(evidence=evidence), patch.dict(self.stations[2], evidence):
                route = self.plan()["bestRoute"]
                self.assertFalse(route["feasible"])
                self.assertIsNone(route["totalChargingCost"])

    def test_exact_reserve_and_ac(self):
        self.stations = []
        self.trip.startingSoc = 92.5
        self.edges.add((28, 30))
        self.assertEqual(self.plan()["bestRoute"]["finalSoc"], 10)
        self.trip.simulateAcUsage = True
        self.assertEqual(self.plan()["blockingGap"]["code"], "reserve_gap")

    def test_wider_spread_and_lower_soc_cannot_make_direct_leg_feasible(self):
        self.stations = []
        self.edges.add((28, 30))
        for starting_soc, expected in ((85, [False, False, False]), (95, [True, True, False])):
            self.trip.startingSoc = starting_soc
            actual = []
            for spread in (0, 0.10, 0.20):
                self.trip.energySpread = spread
                actual.append(self.plan()["feasible"])
            self.assertEqual(actual, expected)

    def test_vehicle_energy_factor_changes_feasibility(self):
        self.stations = []
        self.edges.add((28, 30))
        self.assertTrue(self.plan()["feasible"])
        self.trip.vehicle.k_energy = 1.1
        self.assertFalse(self.plan()["feasible"])

    def test_provider_failure(self):
        with patch.object(routing, "route_segment", return_value=dict(distanceKm=50, durationMinutes=20, geometry=[], source="heuristic")):
            result = routing.recommend_route(self.trip, [], self.forecast)
        self.assertFalse(result["feasible"])
        self.assertEqual(result["blockingGap"]["code"], "provider_unavailable")
        self.assertIsNone(result["bestRoute"]["providerDriveMinutes"])

    def test_invalid_requests(self):
        for field, value in (("origin", dict(lat=91, lng=0)), ("departureTime", "yesterday"), ("startingSoc", 10),
                             ("vehicle", dict(self.trip.vehicle.model_dump(), efficiencyKmPerKwh=float("inf"))),
                             ("vehicle", dict(self.trip.vehicle.model_dump(), connectorType=" "))):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                TripRequest.model_validate(dict(self.trip.model_dump(), **{field: value}))
