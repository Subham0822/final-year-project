import os
import tempfile
import unittest
from unittest.mock import patch

from scripts.benchmark_trip_eta import benchmark, timestamp
from services.api_gateway import main as gateway
from services.platform import domain, routing, telemetry
from services.platform.tests.offline_osrm import offline_osrm
from services.platform.tests.test_ev_offline_regression import _request


class ProviderEtaTests(unittest.TestCase):
    def test_osrm_snapshot_export_and_benchmark(self):
        trip = _request()
        points = [trip.origin.model_dump(), trip.destination.model_dump()]
        hour = domain.parse_datetime(trip.departureTime).hour
        with offline_osrm():
            raw = domain.route_waypoints(points, fallback_hour=hour)["providerDriveMinutes"]
            result = routing.recommend_route(trip, [], lambda *_: None)
        self.assertEqual(domain.traffic_multiplier(9), 1.35)
        self.assertEqual(domain.traffic_multiplier(23), 0.9)
        route = result["bestRoute"]
        self.assertTrue(route["feasible"])
        self.assertEqual(route["providerDriveMinutes"], raw)
        self.assertEqual(route["totalDriveMinutes"], round(raw * domain.traffic_multiplier(hour)))
        self.assertEqual(route["providerEtaVersion"], 1)
        with (tempfile.TemporaryDirectory() as directory,
              patch.dict(os.environ, VOLTPATH_TELEMETRY_DIR=directory),
              patch.object(telemetry, "_now_iso", side_effect=["2026-03-29T08:00:00Z", "2026-03-29T12:00:00Z"])):
            rid = telemetry.log_recommendation(trip.model_dump(), result)
            gateway.feedback_outcome(dict(recommendationId=rid, routeId=route["id"], completed=True,
                observation=dict(journeyId="drive-1", consent=True, country="IN", source="measured", actualLegs=[
                    dict(legIndex=0, departedAt="2026-03-29T14:30:00+05:30", arrivedAt="2026-03-29T16:30:00+05:30")])))
            samples = telemetry.field_study_dataset()
        self.assertTrue(samples[0]["evaluation"]["eligible"])
        self.assertEqual(samples[0]["observation"]["journeyId"], "drive-1")
        self.assertEqual(samples[0]["observation"]["actualLegs"][0]["departedAt"], "2026-03-29T14:30:00+05:30")
        self.assertEqual(samples[0]["plannedRoute"], route)
        self.assertEqual(samples[0]["plannedLegs"][0]["providerDriveMinutes"], raw)
        score = benchmark(samples, timestamp("2026-03-29T00:00:00Z"), field_study=True)
        self.assertEqual(score["matchedTrips"], 1)
        self.assertAlmostEqual(score["drivingMinutes"]["provider"]["bias"], raw - 120)
        self.assertEqual(score["drivingMinutes"]["voltpath"]["bias"], route["totalDriveMinutes"] - 120)
