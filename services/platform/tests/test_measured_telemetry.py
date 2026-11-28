import json
import os
import sqlite3
from contextlib import closing
import tempfile
import unittest
from uuid import uuid4
from unittest.mock import patch

from fastapi import HTTPException
from scripts.benchmark_trip_eta import benchmark, timestamp
from services.api_gateway import main as gateway
from services.platform.telemetry import _storage_file, analytics_summary, field_study_dataset, log_recommendation


class MeasuredTelemetry(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"VOLTPATH_TELEMETRY_DIR": folder}))
        self.enterContext(patch("services.platform.telemetry._now_iso", return_value="2099-01-03T00:00:00Z"))
        self.route = dict(id="r", feasible=True, totalDriveMinutes=25, providerDriveMinutes=18,
                          totalDistanceKm=20, routeSource="google", totalTravelMinutes=30,
                          legs=[{"distanceKm": 20, "energyKwh": 4}])
        self.plan = dict(mode="fastest", vehicle={"batteryCapacityKwh": 45})
        self.obs = dict(journeyId="study-A-trip-1", consent=True, source="measured", country="IN", actualLegs=[
            dict(legIndex=0, departedAt="2099-01-02T10:00:00+05:30",
                 arrivedAt="2099-01-02T10:20:00+05:30", arrivalSoc=42, batteryUsedKwh=3,
                 waitMinutes=0, billedKwh=2, billedInr=50)])

    def submit(self, planned_at="2099-01-01T00:00:00Z", **fields):
        with patch("services.platform.telemetry._now_iso", return_value=planned_at):
            rid = log_recommendation(self.plan, {"bestRoute": self.route})
        payload = dict(recommendationId=rid, routeId="r", completed=True, **fields)
        gateway.feedback_outcome(payload)
        return payload

    def test_restart_benchmark_and_retry(self):
        payload = self.submit(observation=self.obs, actualTravelMinutes=28)
        gateway.feedback_outcome(payload)
        samples = field_study_dataset()
        self.assertEqual(len(samples), 1)
        self.assertEqual(samples[0]["plannedRoute"], self.route)
        self.assertEqual(samples[0]["vehicle"], self.plan["vehicle"])
        self.assertEqual(samples[0]["observation"]["actualLegs"][0]["billedInr"], 50)
        result = benchmark(samples, timestamp("2099-01-01T00:00:00Z"), field_study=True)
        self.assertEqual(result["matchedTrips"], 1)
        self.assertEqual([v["mae"] for v in result["drivingMinutes"].values()], [2, 10, 5])
        result = benchmark(samples, timestamp("2099-02-01T00:00:00Z"), field_study=True)
        self.assertEqual(result["matchedTrips"], 0)
        for changes in (dict(consent=False), dict(actualLegs=[dict(legIndex=1)]),
                        dict(actualLegs=[dict(legIndex=0, arrivalSoc=101)])):
            with self.assertRaises(HTTPException) as ctx:
                gateway.feedback_outcome({**payload, "observation": {**self.obs, **changes}})
            self.assertEqual(ctx.exception.status_code, 400)
        self.assertEqual(analytics_summary()["legAccuracy"]["batteryUsedKwh"], {"matchedLegs": 1, "mae": 1})
        self.assertEqual(field_study_dataset(), samples)
        with self.assertRaises(HTTPException) as ctx:
            gateway.feedback_outcome({**payload, "routeId": "other"})
        self.assertEqual(ctx.exception.status_code, 404)

    def test_public_training_and_evaluation_reject_self_reports_and_fixtures(self):
        self.submit(observation=self.obs, actualTravelMinutes=28)
        self.submit(observation={**self.obs, "source": "synthetic"})
        self.submit(actualTravelMinutes=100)
        exported = json.loads(gateway.analytics_training_data().body)["data"]
        self.assertEqual(exported["samples"], [])
        self.assertEqual(exported["status"], "noApprovedPublicTripData")
        self.assertEqual(analytics_summary()["totals"]["retrainingSamples"], 0)

        cutoff = timestamp("2099-01-01T00:00:00Z")
        reports = field_study_dataset()
        self.assertEqual(len(reports), 3)
        for report in reports:
            with self.assertRaisesRegex(ValueError, "No approved public trip source"):
                benchmark([report], cutoff)
        field_results = benchmark(reports, cutoff, field_study=True)
        self.assertEqual(field_results["evaluationScope"], "selfReportedFieldStudy")
        self.assertEqual(field_results["matchedTrips"], 1)
        self.assertEqual(field_results["excluded"], {"notConsentedMeasured": 2})

    def test_synthetic_station_in_observed_trip_is_excluded(self):
        self.route["stops"] = [{"station": {"id": "fixture", "dataSource": "synthetic"}}]
        self.route["legs"] *= 2
        self.submit(observation=self.obs)
        self.assert_excluded("syntheticStation")

    def test_demo_plan_cannot_enter_the_measured_field_study(self):
        self.route["planningMode"] = "demo"
        self.submit(observation=self.obs, actualTravelMinutes=28)
        self.assert_excluded("simulatedScenario")
        recent = analytics_summary()["recentOutcomes"][0]
        self.assertEqual(recent["outcomeSource"], "measured")
        self.assertFalse(recent["fieldStudyEligible"])

    def test_all_rows_and_unknowns(self):
        for actual in range(7):
            self.submit(observation={**self.obs, "journeyId": str(uuid4())}, actualTravelMinutes=actual)
        self.submit(actualTravelMinutes=100)
        self.submit(observation={**self.obs, "source": "synthetic"}, actualTravelMinutes=100)
        self.submit(observation={**self.obs, "country": "BE"}, actualTravelMinutes=100)
        self.plan["simulationScenario"] = "price_surge"
        self.submit(observation=self.obs, actualTravelMinutes=100)
        self.assertEqual(benchmark(field_study_dataset(), timestamp("2099-01-01T00:00:00Z"), field_study=True)["matchedTrips"], 7)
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
        result = benchmark(field_study_dataset(), timestamp("2099-01-01T00:00:00Z"), field_study=True)
        self.assertEqual(result["excluded"], {"missingProviderDuration": 1})
        self.assertIsNone(result["drivingMinutes"]["provider"]["mae"])

    def assert_excluded(self, reason):
        sample, = field_study_dataset()
        self.assertEqual(sample["evaluation"], {"eligible": False, "exclusionReason": reason})
        summary = analytics_summary()
        self.assertEqual(summary["tripEvaluation"], {"eligibleJourneys": 0, "excluded": {reason: 1}})
        self.assertEqual(summary["totals"]["retrainingSamples"], 0)
        result = benchmark([sample], timestamp("2099-01-01T00:00:00Z"), field_study=True)
        self.assertEqual(result["excluded"], {reason: 1})
        self.assertEqual(result["matchedTrips"], 0)

    def test_infeasible_preview(self):
        self.route["feasible"] = False
        self.submit(observation=self.obs, actualTravelMinutes=10)
        self.assert_excluded("infeasibleRoute")

    def test_partial_itinerary(self):
        self.route["stops"] = [{"station": {"id": "stop"}}]
        self.route["legs"] *= 2
        payload = self.submit(observation=self.obs, actualTravelMinutes=10)
        self.assert_excluded("incompleteObservedItinerary")
        sample, = field_study_dataset()
        first, = sample["observation"]["actualLegs"]
        next_leg = dict(legIndex=1, departedAt=first["arrivedAt"], arrivedAt="2099-01-02T10:45:00+05:30")
        gateway.feedback_outcome({**payload, "observation": {**self.obs, "actualLegs": [next_leg, first]}})
        self.assertEqual(analytics_summary()["tripEvaluation"]["eligibleJourneys"], 1)
        self.assertEqual(analytics_summary()["legAccuracy"]["batteryUsedKwh"]["matchedLegs"], 1)

    def test_unknown_leg_time(self):
        partial = {"legIndex": 0, "batteryUsedKwh": 3}
        self.submit(observation={**self.obs, "actualLegs": [partial]}, actualTravelMinutes=30)
        self.assert_excluded("unknownChronology")

    def test_overlapping_leg_times(self):
        self.route["stops"] = [{"station": {"id": "stop"}}]
        self.route["legs"] *= 2
        first, = self.obs["actualLegs"]
        self.submit(observation={**self.obs, "actualLegs": [first, {**first, "legIndex": 1}]})
        self.assert_excluded("invalidLegChronology")

    def test_missing_feasibility(self):
        self.route.pop("feasible")
        self.submit(observation=self.obs, actualTravelMinutes=30)
        self.assert_excluded("unknownFeasibility")

    def test_postdeparture_plan(self):
        self.submit(planned_at="2099-01-02T10:01:00+05:30", observation=self.obs)
        self.assert_excluded("planNotBeforeDeparture")

    def test_unknown_planning_time(self):
        self.submit(planned_at="2099-01-01T00:00:00", observation=self.obs)
        self.assert_excluded("unknownChronology")

    def test_observed_after_submission(self):
        leg = {**self.obs["actualLegs"][0], "arrivedAt": "2099-01-04T00:00:00Z"}
        self.submit(observation={**self.obs, "actualLegs": [leg]})
        self.assert_excluded("observationAfterSubmission")

    def test_duplicate_across_plans_and_retry(self):
        first = self.submit(observation=self.obs, actualTravelMinutes=29)
        second = self.submit(planned_at="2099-01-01T01:00:00Z", observation=self.obs, actualTravelMinutes=10)
        gateway.feedback_outcome(first)
        result = analytics_summary()
        self.assertEqual(result["tripEvaluation"], {"eligibleJourneys": 1, "excluded": {"duplicateJourney": 1}})
        self.assertEqual(result["predictionAccuracy"]["travelMinutesMae"], 1)
        samples = field_study_dataset()
        self.assertEqual([s["recommendationId"] for s in samples if s["evaluation"]["eligible"]],
                         [first["recommendationId"]])
        for rows in (samples, samples[::-1]):
            score = benchmark(rows, timestamp("2099-01-01T00:00:00Z"), field_study=True)
            self.assertEqual(score["matchedTrips"], 1)
            self.assertEqual(score["excluded"], {"duplicateJourney": 1})
        with self.assertRaises(HTTPException):
            gateway.feedback_outcome({**second, "observation": {**self.obs, "journeyId": "different"}})
        self.assertEqual(field_study_dataset(), samples)

    def test_unknown_identity_and_energy(self):
        legacy_obs = {k: v for k, v in self.obs.items() if k != "journeyId"}
        self.route["legs"] = [{"distanceKm": 20}]
        payload = self.submit(observation=legacy_obs)
        self.assert_excluded("unknownJourneyId")
        gateway.feedback_outcome({**payload, "observation": self.obs})
        sample, = field_study_dataset()
        self.assertTrue(sample["evaluation"]["eligible"])
        self.assertIsNone(sample["plannedLegs"][0]["energyKwh"])
        self.assertEqual(analytics_summary()["legAccuracy"]["batteryUsedKwh"], {"matchedLegs": 0, "mae": None})

    def test_legacy_database(self):
        payload = self.submit(actualTravelMinutes=0)
        with closing(sqlite3.connect(_storage_file())) as conn, conn:
            conn.execute("DROP TABLE outcome_observations")
            conn.execute("DROP TABLE journey_bindings")
        sample, = field_study_dataset()
        self.assertIsNone(sample["observation"])
        self.assertEqual(sample["recommendationId"], payload["recommendationId"])
        self.assertEqual(sample["actualTravelMinutes"], 0)
        self.assertIsNone(analytics_summary()["predictionAccuracy"]["travelMinutesMae"])
