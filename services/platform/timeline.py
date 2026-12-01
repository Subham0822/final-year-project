"""Recalculate fixed, road-verified candidates using a bounded synthetic timeline."""

from datetime import timedelta
from time import monotonic

from .domain import parse_datetime
from .energy import SOC_EPSILON, energy_estimate, physics_energy, required_soc
from .inference import InferenceFallback, SimulationInference, get_bundle
from .predictors import DriveTimePredictor, EnergyPredictor

MAX_PASSES = 3
INFERENCE_BUDGET_SECONDS = 0.250


def _compatible(previous, current):
    for old, new in zip(previous, current, strict=True):
        for key in ("arrival", "departure"):
            a, b = old[key], new[key]
            if a.date() != b.date() or a.hour != b.hour or abs((a - b).total_seconds()) > 60:
                return False
        if abs(old["arrivalSoc"] - new["arrivalSoc"]) > 0.5 or abs(old["departureSoc"] - new["departureSoc"]) > 0.5:
            return False
        if old["charging"] != new["charging"]:
            return False
    return True


def _station_departure(request, inference, stop, station_id, arrival, soc, next_consumption_soc):
    needed = request.reserveSoc + next_consumption_soc
    if needed > inference.charge_max and soc < needed:
        raise InferenceFallback("unsupported_charge_window")
    target = max(soc, min(inference.charge_max, max(inference.charge_max - 14, needed + 12, soc + 5)))
    supported_charge = inference.charge_min <= soc <= inference.charge_max - 10 and target - soc >= 5
    if soc >= needed and not supported_charge:
        target = soc
    station = inference.station_row(stop, station_id, arrival)
    demo = request.planningMode == "demo"
    power = min(inference.vehicle_kw, station["modeled_nameplate_kw_assumption"], stop["chargingPowerKw"])
    pack = (target - soc) * inference.capacity / 100
    wait = active = bill = 0.0
    rate = model_wait = wait_estimate_basis = None
    if pack > 0:
        if not supported_charge or power <= 0:
            raise InferenceFallback("unsupported_charge_window")
        if demo:
            model_wait = inference.predict("wait_minutes", station, high=1440)
            wait = model_wait
            wait_estimate_basis = "simulation_bundle"
            selected_wait = inference.metadata["targets"].get("synthetic_wait_minutes", {}).get("selected")
            if selected_wait == "baseline" and model_wait == 0:
                # A zero training median says nothing about the queue on arrival.
                wait = stop["forecast"]["predictedWaitMinutes"]
                wait_estimate_basis = "deterministic_demo_baseline_stop"
        else:
            # Zero advances the internal timeline when no wait assumption is available.
            wait = request.assumedWaitMinutesPerStop or 0
        charge_start = arrival + timedelta(minutes=wait)
        # The selected charging model is conditioned on the station snapshot at
        # arrival. Waiting advances the timeline but does not mutate that snapshot.
        row = dict(station, usable_battery_kwh_assumption=inference.capacity,
                   charge_start_soc_pct=soc, charge_target_soc_pct=target,
                   vehicle_cap_kw_assumption=inference.vehicle_kw)
        active = inference.predict("active_charge_minutes", row, high=1440)
        active = max(active, pack / power * 60)
        if demo:
            rate = inference.predict("tariff_paise_per_kwh", station, high=1000)
            bill = inference.predict("bill_paise", row, high=100000)
    else:
        charge_start = arrival
    departure = charge_start + timedelta(minutes=active)
    forecast = None
    if demo:
        ports = station["listed_ccs2_plugs"]
        free = inference.predict("free_plugs", station, high=ports)
        forecast = {
            "stationId": stop["station"]["id"],
            "timestamp": arrival.isoformat(),
            "isSimulated": True,
            "isRealtime": False,
            "availabilityState": "simulated",
            "availablePorts": round(free),
            "availabilityRatio": free / ports,
            "predictedAvailabilityProbability": inference.predict("available_probability", station, high=1),
            "predictedOccupiedPorts": inference.predict("occupied_plugs", station, high=ports),
            "modelWaitMinutes": model_wait,
            "waitEstimateBasis": wait_estimate_basis,
            "source": "synthetic_simulation",
            "predictedWaitMinutes": wait,
            "predictedPricePerKwh": rate,
        }
    if pack == 0:
        wait_basis = cost_basis = "no_charging"
    elif demo:
        wait_basis = cost_basis = "simulated"
    else:
        wait = request.assumedWaitMinutesPerStop
        wait_basis = "unknown" if wait is None else "user_assumption"
        bill, cost_basis = None, "unknown"
    return dict(
        stop, arrivalSoc=round(soc, 2), departureSoc=round(target, 2),
        expectedArrivalAt=arrival.isoformat(), expectedDepartureAt=departure.isoformat(),
        chargedEnergyKwh=round(pack, 2), chargingPowerKw=power, chargingMinutes=active,
        waitMinutes=wait, chargingCost=bill, pricePerKwh=rate, forecast=forecast,
        waitBasis=wait_basis, costBasis=cost_basis,
    ), departure, target


def _physics_energy(request, road, minutes):
    # A shortened model ETA must not reduce the deterministic HVAC floor.
    hvac = request.simulationInference.hvacKw * max(road["durationMinutes"], minutes) / 60
    return max(road["energyKwh"], physics_energy(request, road["distanceKm"], hvac))


def _model_comparison(inference, energy_predictor, rows, roads):
    """Expose side-by-side synthetic estimates for the same selected road legs.

    These are predictions, never observed outcomes. A missing model is explicit.
    The planner's result and feasibility decision are not changed by this view.
    """
    if not inference.regional:
        return None
    hybrid = energy_predictor.hybrid
    if hybrid is None:
        try:
            from services.ai.simulation.hybrid_energy import load as load_hybrid
            hybrid = load_hybrid()
        except (OSError, ValueError, ImportError, EOFError, TypeError):
            pass
    values = {"physics": 0.0, "regionalRidge": 0.0, "hybridResidual": 0.0}
    try:
        for row, road in zip(rows, roads, strict=True):
            floor = road["physicsEnergyFloorKwh"]
            values["physics"] += floor
            values["regionalRidge"] += max(
                floor, inference.predict("required_pack_kwh", row, high=500),
            )
            if hybrid is None:
                values["hybridResidual"] = None
            elif values["hybridResidual"] is not None:
                try:
                    values["hybridResidual"] += max(floor, hybrid.predict(row))
                except (ValueError, OverflowError):
                    values["hybridResidual"] = None
    except InferenceFallback:
        return None
    return {
        "evidence": "synthetic_model_scenario", "scope": "selected_road_legs",
        "physicsEnergyKwh": round(values["physics"], 3),
        "regionalRidgeEnergyKwh": round(values["regionalRidge"], 3),
        "hybridResidualEnergyKwh": (round(values["hybridResidual"], 3)
                                    if values["hybridResidual"] is not None else None),
        "ridgeDriveMinutes": round(sum(leg["durationMinutes"] for leg in roads), 2),
        "providerDriveMinutes": (round(sum(leg["providerDriveMinutes"] for leg in roads), 2)
                                 if all(leg.get("providerDriveMinutes") is not None for leg in roads) else None),
    }


def _candidate(request, route, inference, route_option, direct_distance):
    roads, stops = route["roadLegs"], route["stops"]
    points = [request.origin.model_dump(), *(stop["station"]["coordinates"] for stop in stops),
              request.destination.model_dump()]
    ids = [None, *(inference.reference_station_id(stop["station"]) for stop in stops), None]
    reference_edges = [
        inference.edge(points[index], points[index + 1], ids[index], ids[index + 1], road)
        for index, road in enumerate(roads)
    ]
    next_requirements = [
        required_soc(request, energy_estimate(request, _physics_energy(request, road, road["durationMinutes"])))
        for road in roads
    ]
    departure_time = parse_datetime(request.departureTime)
    drive_predictor = DriveTimePredictor(inference)
    energy_predictor = EnergyPredictor(inference, request)
    previous = None
    for pass_count in range(1, MAX_PASSES + 1):
        when, soc = departure_time, request.startingSoc
        new_roads, new_stops, state, arrival_soc, requirements, model_rows = [], [], [], [], [], []
        for index, (road, reference) in enumerate(zip(roads, reference_edges, strict=True)):
            row = inference.drive_row(reference, when)
            model_rows.append(row)
            minutes = drive_predictor.predict(row).value
            physics_energy = _physics_energy(request, road, minutes)
            estimate = energy_predictor.predict(dict(row, physics_floor_kwh=physics_energy))
            consumption_soc = required_soc(request, estimate)
            requirements.append(consumption_soc)
            arrival = when + timedelta(minutes=minutes)
            arrive_soc = soc - consumption_soc
            arrival_soc.append(arrive_soc)
            new_roads.append(dict(
                road, durationMinutes=minutes, energyKwh=estimate.value, energyEstimateKwh=estimate.model_dump(mode="json"),
                modelEnergyKwh=energy_predictor.last_raw_energy_kwh, physicsEnergyFloorKwh=physics_energy,
                arrivalSoc=round(arrive_soc, 2),
                expectedDepartureAt=when.isoformat(), expectedArrivalAt=arrival.isoformat(),
            ))
            state.append(dict(arrival=arrival, departure=when, arrivalSoc=arrive_soc,
                              departureSoc=soc, charging=False))
            if index < len(stops):
                stop, when, soc = _station_departure(
                    request, inference, stops[index], ids[index + 1], arrival, arrive_soc, next_requirements[index + 1],
                )
                new_stops.append(stop)
                state.append(dict(arrival=arrival, departure=when, arrivalSoc=arrive_soc,
                                  departureSoc=soc, charging=stop["chargedEnergyKwh"] > 0))
        if previous is not None and _compatible(previous, state):
            if min(arrival_soc) < request.reserveSoc - SOC_EPSILON:
                raise InferenceFallback("simulation_reserve")
            result = route_option(
                request, route["label"], route["geometry"], new_stops, direct_distance,
                route["totalDistanceKm"], sum(leg["durationMinutes"] for leg in new_roads), route["routeSource"],
            )
            result.update(
                feasible=True, providerDriveMinutes=route["providerDriveMinutes"], roadLegs=new_roads,
                finalSoc=round(arrival_soc[-1], 2), minimumArrivalSoc=round(min(arrival_soc), 2),
                drivingEnergyKwh=sum(leg["energyKwh"] for leg in new_roads), availabilityProbability=None,
                expectedArrivalAt=new_roads[-1]["expectedArrivalAt"], simulationTimelinePasses=pass_count,
            )
            return result, model_rows, energy_predictor
        previous = state
        next_requirements = requirements
    raise InferenceFallback("nonconvergence")


def evaluate_candidates(
    request, candidates, *, bundle_path, enabled, route_deadline, route_option, direct_distance,
    scope_failure=None,
):
    """Evaluate each candidate atomically within a shared inference budget."""
    provenance = {
        "schemaVersion": 1,
        "simulationOnly": True,
    }
    requested_inputs = request.simulationInference.model_dump(mode="json")

    def fallback(reason):
        return dict(provenance, basis="deterministic_demo", reason=reason)

    def fallback_pool(reason):
        prediction = fallback(reason)
        return (
            [dict(route, prediction=prediction) for route in candidates],
            dict(prediction, requestedInputs=requested_inputs),
        )

    if scope_failure:
        return fallback_pool(scope_failure)
    if not any(route["feasible"] for route in candidates):
        return fallback_pool("no_feasible_candidates")
    if not enabled:
        return fallback_pool("disabled")
    if not bundle_path:
        return fallback_pool("bundle_unavailable")
    deadline = min(route_deadline, monotonic() + INFERENCE_BUDGET_SECONDS)
    if monotonic() >= deadline:
        return fallback_pool("deadline")
    try:
        predictor, digest = get_bundle(bundle_path, deadline)
        if monotonic() >= deadline:
            raise InferenceFallback("deadline")
        inference = SimulationInference(predictor, request, deadline)
    except InferenceFallback as exc:
        return fallback_pool(exc.reason)
    except OverflowError:
        return fallback_pool("invalid_timeline")

    metadata = inference.metadata
    modeled = dict(
        provenance, basis="simulation_bundle", bundleSha256=digest,
        energyBasis="max_simulation_and_physics_floor",
        modelVersion=metadata["version"], modelSchema=metadata["schema"], source=metadata["source"],
        bundleCreatedAt=metadata["created_at"],
    )
    evaluated = []
    fallback_reasons = set()
    modeled_count = 0
    for route in candidates:
        if route["feasible"]:
            try:
                inference.check_deadline()
                result, model_rows, energy_predictor = _candidate(
                    request, route, inference, route_option, direct_distance,
                )
                inference.check_deadline()
            except InferenceFallback as exc:
                reason = exc.reason
            except OverflowError:
                reason = "invalid_timeline"
            else:
                # Optional evidence work runs after the route's budget check;
                # it can never veto an otherwise valid candidate.
                result["modelComparison"] = _model_comparison(
                    inference, energy_predictor, model_rows, result["roadLegs"],
                )
                energy_sources = {leg["energyEstimateKwh"]["source"] for leg in result["roadLegs"]}
                energy_model = next(iter(energy_sources)) if len(energy_sources) == 1 else "mixed"
                card = None
                if energy_model == "hybrid_simulated":
                    from services.ai.simulation.hybrid_energy import load as load_hybrid
                    hybrid_card = load_hybrid().card
                    card = {key: hybrid_card[key] for key in (
                        "estimator", "source", "simulationOnly", "calibrationRelativeError90",
                        "intervalFloorRelative", "modelSha256", "limitations",
                    )}
                evaluated.append(dict(result, prediction=dict(modeled, energyModel=energy_model,
                                                              energyModelCard=card)))
                modeled_count += 1
                continue
        else:
            reason = "no_feasible_candidates"
        evaluated.append(dict(route, prediction=fallback(reason)))
        fallback_reasons.add(reason)

    if modeled_count == len(candidates):
        summary = modeled
    elif modeled_count:
        summary = dict(provenance, basis="mixed", modeledRouteCount=modeled_count,
                       fallbackRouteCount=len(candidates) - modeled_count)
    else:
        reason = next(iter(fallback_reasons)) if len(fallback_reasons) == 1 else "candidate_fallbacks"
        summary = fallback(reason)
    return evaluated, dict(summary, requestedInputs=requested_inputs)
