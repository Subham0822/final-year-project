"""Bridge the Trip Planner's supplied road legs to the model-only runtime."""
from datetime import datetime
from zoneinfo import ZoneInfo

from .runtime import ModelInputError, load_models, predict_segments, rank_candidates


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

    def predict_leg(self, start, end, leg):
        def node(point):
            return f'{point["lat"]:.7f},{point["lng"]:.7f}'
        # Never reuse durationMinutes: it may contain the old ETA multiplier.
        raw_minutes = leg.get("providerDriveMinutes")
        if raw_minutes is None:
            raise ModelInputError("Raw providerDriveMinutes is required for GNN inference")
        prediction = predict_segments([dict(id="road", start=node(start), end=node(end),
            distanceKm=leg["distanceKm"], providerMinutes=raw_minutes, ports=0, powerKw=0)],
            hour=self.departure.hour, weekend=self.departure.weekday() >= 5, rain=False,
            ambient_c=30, wind_kmh=0, payload_kg=150)[0]
        return dict(durationMinutes=prediction["predictedDriveMinutes"],
                    energyKwh=prediction["predictedEnergyKwh"], source="gnn_synthetic",
                    evidence=prediction["evidence"], assumptions=self.assumptions)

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
                         "Leg-wise inference has no neighboring graph context",
                         "Only one held-out corridor evaluated; arbitrary corridor transfer unverified"])


def planner_models(request):
    return PlannerModels(request)
