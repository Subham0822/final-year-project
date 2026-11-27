import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from scripts.benchmark_trip_eta import benchmark, timestamp
from services.api_gateway import main as gateway
from services.platform.telemetry import _storage_file, analytics_summary, log_recommendation, training_dataset


class MeasuredTelemetry(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"VOLTPATH_TELEMETRY_DIR": folder}))
        self.route = dict(id="r", totalDriveMinutes=25, providerDriveMinutes=18,
                          totalDistanceKm=20, routeSource="google", totalTravelMinutes=30,
                          legs=[{"distanceKm": 20, "energyKwh": 4}])
        self.plan = dict(mode="fastest", vehicle={"batteryCapacityKwh": 45})
        self.obs = dict(consent=True, source="measured", country="IN", actualLegs=[
            dict(legIndex=0, departedAt="2099-01-02T10:00:00+05:30",
                 arrivedAt="2099-01-02T10:20:00+05:30", arrivalSoc=42, batteryUsedKwh=3,
                 waitMinutes=0, billedKwh=2, billedInr=50)])

    def submit(self, **fields):
        rid = log_recommendation(self.plan, {"bestRoute": self.route})
        payload = dict(recommendationId=rid, routeId="r", completed=True, **fields)
        gateway.feedback_outcome(payload)
        return payload

    def test_restart_benchmark_and_retry(self):
        payload = self.submit(observation=self.obs, actualTravelMinutes=28)
        gateway.feedback_outcome(payload)
        result = subprocess.check_output([sys.executable, "-c",
            "from services.api_gateway.main import analytics_training_data; "
            "print(analytics_training_data().body.decode())"], text=True)
        samples = json.loads(result)["data"]["samples"]
        self.assertEqual(len(samples), 1)
        self.assertEqual(samples[0]["plannedRoute"], self.route)
        self.assertEqual(samples[0]["vehicle"], self.plan["vehicle"])
        self.assertEqual(samples[0]["observation"]["actualLegs"][0]["billedInr"], 50)
        result = benchmark(samples, timestamp("2099-01-01T00:00:00Z"))
        self.assertEqual(result["matchedTrips"], 1)
        self.assertEqual([v["mae"] for v in result["drivingMinutes"].values()], [2, 10, 5])
        result = benchmark(samples, timestamp("2099-02-01T00:00:00Z"))
        self.assertEqual(result["matchedTrips"], 0)
        for changes in (dict(consent=False), dict(actualLegs=[dict(legIndex=1)]),
                        dict(actualLegs=[dict(legIndex=0, arrivalSoc=101)])):
            with self.assertRaises(HTTPException) as ctx:
                gateway.feedback_outcome({**payload, "observation": {**self.obs, **changes}})
            self.assertEqual(ctx.exception.status_code, 400)
        self.assertEqual(analytics_summary()["legAccuracy"]["batteryUsedKwh"], {"matchedLegs": 1, "mae": 1})
        self.assertEqual(training_dataset(), samples)
        with self.assertRaises(HTTPException) as ctx:
            gateway.feedback_outcome({**payload, "routeId": "other"})
        self.assertEqual(ctx.exception.status_code, 404)

    def test_all_rows_and_unknowns(self):
        for actual in range(7):
            self.submit(observation=self.obs, actualTravelMinutes=actual)
        self.submit(actualTravelMinutes=100)
        self.submit(observation={**self.obs, "source": "synthetic"}, actualTravelMinutes=100)
        self.submit(observation={**self.obs, "country": "BE"}, actualTravelMinutes=100)
        self.plan["simulationScenario"] = "price_surge"
        self.submit(observation=self.obs, actualTravelMinutes=100)
        self.assertEqual(benchmark(training_dataset(), timestamp("2099-01-01T00:00:00Z"))["matchedTrips"], 7)
        summary = analytics_summary()
        self.assertEqual(len(summary["recentOutcomes"]), 6)
        self.assertEqual(summary["matchedOutcomeCounts"], dict(travelMinutes=7, chargingCost=0, waitMinutes=0))
        self.assertEqual(summary["predictionAccuracy"]["travelMinutesMae"], 27)
        self.assertIsNone(summary["predictionAccuracy"]["chargingCostMae"])

    def test_missing_provider_and_observed_zero(self):
        self.route["roadLegs"] = [{"distanceKm": 20, "durationMinutes": 25, "arrivalSoc": 43, "energyKwh": 4}]
        self.route.pop("legs")
        del self.route["providerDriveMinutes"]
        self.route["totalWaitMinutes"] = 0
        self.submit(observation=self.obs, actualWaitMinutes=0)
        stats = analytics_summary()
        self.assertEqual(stats["matchedOutcomeCounts"]["waitMinutes"], 1)
        self.assertEqual(stats["predictionAccuracy"]["waitMinutesMae"], 0)
        self.assertEqual(stats["legAccuracy"]["arrivalSoc"], {"matchedLegs": 1, "mae": 1})
        result = benchmark(training_dataset(), timestamp("2099-01-01T00:00:00Z"))
        self.assertEqual(result["excluded"], {"missingProviderDuration": 1})
        self.assertIsNone(result["drivingMinutes"]["provider"]["mae"])

    def test_legacy_database(self):
        payload = self.submit(actualTravelMinutes=0)
        with closing(sqlite3.connect(_storage_file())) as conn, conn:
            conn.execute("DROP TABLE outcome_observations")
        sample, = training_dataset()
        self.assertIsNone(sample["observation"])
        self.assertEqual(sample["recommendationId"], payload["recommendationId"])
        self.assertEqual(sample["actualTravelMinutes"], 0)
        self.assertIsNone(analytics_summary()["predictionAccuracy"]["travelMinutesMae"])
