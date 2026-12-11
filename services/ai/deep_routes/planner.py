"""Bridge the Trip Planner's supplied road legs to the model-only runtime."""
import math
from datetime import datetime
from zoneinfo import ZoneInfo

from .runtime import (MAX_SEGMENTS, ModelInputError, ModelUnavailableError,
                      load_models, predict_segments, rank_candidates)


class PlannerModels:
    def __init__(self, request):
        load_models()  # Fail before route search if either required model is unavailable.
        self.request = request
        departure = datetime.fromisoformat(request.departureTime.replace("Z", "+00:00"))
        self.departure = (departure.replace(tzinfo=ZoneInfo("Asia/Kolkata")) if departure.tzinfo is None
                          else departure.astimezone(ZoneInfo("Asia/Kolkata")))
        # Normal TripRequest has no weather/payload observation fields. These
        # explicit scenario inputs must be disclosed in response provenance.
        self.assumptions = dict(ambientC=30, windKmh=0, rain=False, payloadKg=150,
                               missingWaitMinutesPerStop=10, missingPriceInrPerKwh=20,
                               queueTariffSource="explicit_selector_scenario_when_unknown; not live estimates",
                               equipmentAtRoadEnd="not supplied; zero feature",
                               weatherSource="explicit_generic_scenario_not_forecast")

    def predict_roads(self, roads):
        """Predict the supplied bounded directed graph once, preserving road order.

        Each road is (start_point, end_point, provider_leg). Shared coordinate
        values identify shared nodes, independent of list position or direction.
        """
        if not isinstance(roads, list) or not 1 <= len(roads) <= MAX_SEGMENTS:
            raise ModelInputError(f"Supply 1..{MAX_SEGMENTS} roads")

        def node(point):
            if not isinstance(point, dict):
                raise ModelInputError("Road endpoints need lat/lng coordinates")
            coordinates = []
            for key, limit in (("lat", 90), ("lng", 180)):
                value = point.get(key)
                if (isinstance(value, bool) or not isinstance(value, (int, float))
                        or not math.isfinite(value) or not -limit <= value <= limit):
                    raise ModelInputError(f"Road endpoint {key} must be a finite valid coordinate")
                # Canonical float representation also treats integer/float and
                # signed-zero representations of the same point identically.
                coordinates.append(float(value) if value else 0.0)
            return ",".join(repr(value) for value in coordinates)

        segments = []
        for index, road in enumerate(roads):
            if not isinstance(road, (tuple, list)) or len(road) != 3:
                raise ModelInputError("Each road needs start, end and provider leg")
            start, end, leg = road
            if not isinstance(leg, dict) or leg.get("providerDriveMinutes") is None:
                raise ModelInputError("Raw providerDriveMinutes is required for GNN inference")
            # Never reuse durationMinutes: it may contain the old ETA multiplier.
            segments.append(dict(id=f"road:{index}", start=node(start), end=node(end),
                distanceKm=leg.get("distanceKm"), providerMinutes=leg["providerDriveMinutes"],
                ports=0, powerKw=0))
        predictions = predict_segments(segments,
            hour=self.departure.hour, weekend=self.departure.weekday() >= 5, rain=False,
            ambient_c=30, wind_kmh=0, payload_kg=150)
        if not isinstance(predictions, list) or len(predictions) != len(segments):
            raise ModelUnavailableError("GNN returned an incomplete road batch")
        results = []
        for segment, prediction in zip(segments, predictions, strict=True):
            if not isinstance(prediction, dict) or prediction.get("id") != segment["id"]:
                raise ModelUnavailableError("GNN returned misaligned road predictions")
            for field in ("predictedDriveMinutes", "predictedEnergyKwh"):
                value = prediction.get(field)
                if (isinstance(value, bool) or not isinstance(value, (int, float))
                        or not math.isfinite(value) or value <= 0):
                    raise ModelUnavailableError("GNN returned invalid road predictions")
            if (prediction.get("predictionSource") != "trained_gnn"
                    or prediction.get("evidence") != "synthetic_training_only"):
                raise ModelUnavailableError("GNN returned invalid road provenance")
            results.append(dict(durationMinutes=prediction["predictedDriveMinutes"],
                energyKwh=prediction["predictedEnergyKwh"], source="gnn_synthetic",
                evidence=prediction["evidence"], assumptions=self.assumptions))
        return results

    def predict_leg(self, start, end, leg):
        """Compatibility for single-road callers; normal planning uses predict_roads."""
        return self.predict_roads([(start, end, leg)])[0]

    def select_routes(self, routes):
        candidates = []
        for route in routes:
            legs, stops = route["roadLegs"], route["stops"]
            if len(legs) != len(stops) + 1:
                raise ModelInputError("Planner road legs must align with charging stops")
            segments = []
            for index, leg in enumerate(legs):
                stop = stops[index - 1] if index > 0 else None
                energy = leg["energyKwh"]
                values = dict(predictedDriveMinutes=leg["durationMinutes"], predictedEnergyKwh=energy,
                    distanceKm=leg["distanceKm"], ports=0, powerKw=0, waitMinutes=0,
                    pricePerKwh=0, chargeKwh=0, chargeMinutes=0, chargeTargetSoc=.8)
                if stop:
                    charged = stop["chargedEnergyKwh"]
                    wait = stop["waitMinutes"] if stop["waitMinutes"] is not None else 10
                    cost = stop["chargingCost"]
                    if cost is None:
                        cost = charged * 20
                    # Effective price retains fees and billing loss in LSTM cost totals.
                    station = stop["station"]
                    ports = station.get("sourcePortCount")
                    if ports is None:
                        ports = sum(item.get("sourceQuantity") or 0 for item in (station.get("equipment") or [])
                                    if item.get("connectorType") == self.request.vehicle.connectorType)
                    values.update(ports=ports,
                        powerKw=stop["chargingPowerKw"], waitMinutes=wait,
                        pricePerKwh=cost / charged if charged > 0 else 0,
                        chargeKwh=charged, chargeMinutes=stop["chargingMinutes"],
                        chargeTargetSoc=stop["departureSoc"] / 100)
                segments.append(values)
            candidates.append(dict(id=route["id"], feasible=route["feasible"], segments=segments))
        preferences = self.request.preferences
        defaults = {"balanced": (.5, .2, .3), "fastest": (.8, .1, .1), "cheapest": (.1, .1, .8)}
        time, wait, cost = ((preferences.time, preferences.waitTime, preferences.cost) if preferences
                            else defaults[self.request.mode])
        result = rank_candidates(candidates, hour=self.departure.hour, rain=False,
                                 time_weight=time, wait_weight=wait, cost_weight=cost)
        by_id = {row["id"]: row for row in routes}
        ordered = []
        for row in result["rankedCandidates"]:
            ordered.append(dict(by_id[row["id"]], selectorScore=row["selectorScore"]))
        return ordered, dict(status="available", evidence="synthetic_training_only",
            outcomeModel="GNN", selectorModel="LSTM", assumptions=self.assumptions,
            limitations=["No measured vehicle energy accuracy or calibrated uncertainty",
                         "Battery usage preference is not a trained LSTM context input",
                         "Graph context is limited to the supplied bounded road graph",
                         "Only one held-out corridor evaluated; arbitrary corridor transfer unverified"])


def planner_models(request):
    return PlannerModels(request)
