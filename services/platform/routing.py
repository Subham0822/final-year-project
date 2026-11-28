from __future__ import annotations

import math
from time import monotonic
from datetime import UTC, datetime, timedelta
from typing import Any, Callable

from .domain import average_speed, clamp, haversine_distance_km, heuristic_segment, parse_datetime, road_distance_km, route_segment, route_waypoints
from .models import TripRequest

FALLBACK_EXPLANATION = (
    "Generated using fallback routing because complete charging coverage was unavailable."
)
MAX_ROAD_CHECKS = 36
MAX_STOPS = 18
MAX_EXPANSIONS = 128


def _sanitize_for_json(obj: Any) -> Any:
    """Recursively replace non-finite float values (inf, -inf, nan) with None for JSON serialization."""
    if isinstance(obj, float):
        if not math.isfinite(obj):
            return None
        return obj
    if isinstance(obj, dict):
        return {k: _sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_for_json(item) for item in obj]
    if isinstance(obj, tuple):
        return tuple(_sanitize_for_json(item) for item in obj)
    return obj


def full_range_km(request: TripRequest) -> float:
    return request.vehicle.batteryCapacityKwh * request.vehicle.efficiencyKmPerKwh


def usable_range_km(request: TripRequest, soc: float) -> float:
    return full_range_km(request) * (soc / 100)


def weights(mode: str) -> dict[str, float]:
    if mode == "fastest":
        return {"distance": 0.18, "time": 0.34, "price": 0.12, "availability": 0.2, "detour": 0.16}
    if mode == "cheapest":
        return {"distance": 0.16, "time": 0.16, "price": 0.34, "availability": 0.18, "detour": 0.16}
    return {"distance": 0.2, "time": 0.26, "price": 0.2, "availability": 0.18, "detour": 0.16}


def optimization_preferences(request: TripRequest) -> dict[str, int]:
    if request.preferences:
        raw = request.preferences.model_dump()
    elif request.mode == "fastest":
        raw = {"time": 48, "cost": 16, "batteryUsage": 18, "waitTime": 18}
    elif request.mode == "cheapest":
        raw = {"time": 18, "cost": 46, "batteryUsage": 22, "waitTime": 14}
    else:
        raw = {"time": 32, "cost": 24, "batteryUsage": 24, "waitTime": 20}

    total = sum(raw.values())
    if total <= 0:
        return {"time": 25, "cost": 25, "batteryUsage": 25, "waitTime": 25}
    return {key: round((value / total) * 100) for key, value in raw.items()}


def route_variant(stops: list[dict[str, Any]]) -> str:
    if not stops:
        return "direct"
    if len(stops) == 1:
        return "one-stop"
    return "multi-stop"


def route_objectives(route: dict[str, Any], request: TripRequest) -> dict[str, float]:
    drive_energy_kwh = route.get("drivingEnergyKwh", route["totalDistanceKm"] / request.vehicle.efficiencyKmPerKwh)
    battery_usage_kwh = round(drive_energy_kwh, 2)
    battery_usage_percent = round(min(100, (battery_usage_kwh / request.vehicle.batteryCapacityKwh) * 100), 1)
    return {
        "timeMinutes": route["totalTravelMinutes"],
        "cost": route["totalChargingCost"],
        "batteryUsageKwh": battery_usage_kwh,
        "batteryUsagePercent": battery_usage_percent,
        "waitTimeMinutes": route["totalWaitMinutes"],
    }


def dominates(a: dict[str, float], b: dict[str, float]) -> bool:
    not_worse = (
        a["timeMinutes"] <= b["timeMinutes"]
        and a["cost"] <= b["cost"]
        and a["batteryUsageKwh"] <= b["batteryUsageKwh"]
        and a["waitTimeMinutes"] <= b["waitTimeMinutes"]
    )
    strictly_better = (
        a["timeMinutes"] < b["timeMinutes"]
        or a["cost"] < b["cost"]
        or a["batteryUsageKwh"] < b["batteryUsageKwh"]
        or a["waitTimeMinutes"] < b["waitTimeMinutes"]
    )
    return not_worse and strictly_better


def normalize_score(value: float, minimum: float, maximum: float) -> float:
    if maximum <= minimum:
        return 0
    return (value - minimum) / (maximum - minimum)


def tradeoff_chart(routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not routes:
        return []
    times = [route["objectives"]["timeMinutes"] for route in routes]
    costs = [route["objectives"]["cost"] for route in routes]
    battery = [route["objectives"]["batteryUsagePercent"] for route in routes]
    min_time, max_time = min(times), max(times)
    min_cost, max_cost = min(costs), max(costs)
    min_battery, max_battery = min(battery), max(battery)
    points = []
    for route in routes:
        objectives = route["objectives"]
        bubble_scale = normalize_score(objectives["batteryUsagePercent"], min_battery, max_battery)
        points.append(
            {
                "routeId": route["id"],
                "label": route["label"],
                "x": round(100 - normalize_score(objectives["timeMinutes"], min_time, max_time) * 100, 1),
                "y": round(100 - normalize_score(objectives["cost"], min_cost, max_cost) * 100, 1),
                "bubbleSize": round(18 + bubble_scale * 18),
                "bubbleLabel": f"{objectives['timeMinutes']} min, INR {round(objectives['cost'])}, {round(objectives['batteryUsagePercent'])}% battery",
            }
        )
    return points


def finalize_routes(routes: list[dict[str, Any]], request: TripRequest) -> list[dict[str, Any]]:
    if request.mode == "cheapest":
        routes.sort(key=lambda route: (route["totalChargingCost"], route["totalTravelMinutes"]))
    elif request.mode == "fastest":
        routes.sort(key=lambda route: (route["totalTravelMinutes"], route["totalChargingCost"]))
    else:
        prefs = optimization_preferences(request)
        metrics = [route_objectives(route, request) for route in routes]
        for route, values in zip(routes, metrics):
            penalty = 0.0
            for key, objective in (("time", "timeMinutes"), ("cost", "cost"), ("batteryUsage", "batteryUsageKwh"), ("waitTime", "waitTimeMinutes")):
                column = [item[objective] for item in metrics]
                penalty += prefs[key] * normalize_score(values[objective], min(column), max(column))
            route["score"] = round(100 - penalty, 2)
        routes.sort(key=lambda route: -route["score"])
    # Keep feasible routes ahead of previews while preserving the mode's ordering.
    routes.sort(key=lambda route: route.get("feasible", True), reverse=True)

    feasible_routes = [route for route in routes if route.get("feasible", True)]
    fastest = min(feasible_routes, key=lambda route: route["totalTravelMinutes"], default=None)
    cheapest = min(feasible_routes, key=lambda route: route["totalChargingCost"], default=None)
    for index, route in enumerate(routes):
        route["routeCategory"] = None
        if route.get("feasible", True):
            if index == 0:
                route["routeCategory"] = "recommended"
            elif route is fastest:
                route["routeCategory"] = "fastest"
            elif route is cheapest:
                route["routeCategory"] = "cheapest"
        route["routeVariant"] = route_variant(route["stops"])
        route["weightedScore"] = route["score"]
        route["objectives"] = route_objectives(route, request)
        route["availabilityProbability"] = round(
            sum(stop["forecast"]["availabilityRatio"] for stop in route["stops"]) / len(route["stops"]),
            2,
        ) if route["stops"] else None
        route["explanation"]["tradeoffSummary"] = (
            f"{route['label']} balances {route['totalTravelMinutes']} minutes of travel, "
            f"INR {round(route['totalChargingCost'])} charging cost, and {route['totalWaitMinutes']} minutes of queue exposure."
        )
        route["explanation"]["chosenBecause"] = [
            f"Travel time: {route['totalTravelMinutes']} min",
            f"Charging cost: INR {round(route['totalChargingCost'])}",
            f"Charging stops: {len(route['stops'])}",
        ]

    for route in routes:
        dominance_count = len([candidate for candidate in routes if candidate.get("feasible", True) and candidate["id"] != route["id"] and dominates(candidate["objectives"], route["objectives"])])
        route["dominanceCount"] = dominance_count
        route["isParetoOptimal"] = route.get("feasible", True) and dominance_count == 0
        route["paretoRank"] = dominance_count + 1
    return routes


def live_snapshot(routes: list[dict[str, Any]]) -> dict[str, Any]:
    stops = [stop for route in routes for stop in route["stops"]]
    if not stops:
        return {
            "isSimulated": True,
            "refreshedAt": datetime.now(UTC).isoformat(),
            "trafficLevel": None,
            "trafficMultiplier": None,
            "averageAvailabilityRatio": None,
            "averagePredictedPricePerKwh": None,
            "monitoredStations": 0,
        }
    average_availability = sum(stop["forecast"]["availabilityRatio"] for stop in stops) / len(stops)
    average_price = sum(stop["forecast"]["predictedPricePerKwh"] for stop in stops) / len(stops)
    return {
        "isSimulated": True,
        "refreshedAt": datetime.now(UTC).isoformat(),
        "trafficLevel": "heavy" if average_availability < 0.45 else "moderate" if average_availability < 0.7 else "light",
        "trafficMultiplier": round(1 + (1 - average_availability) * 0.5, 2),
        "averageAvailabilityRatio": round(average_availability, 2),
        "averagePredictedPricePerKwh": round(average_price, 2),
        "monitoredStations": len(stops),
    }


def station_matches_connector(station: dict[str, Any], connector_type: str | None) -> bool:
    if not connector_type:
        return True
    req = connector_type.strip().lower()
    primary = (station.get("connectorType") or "").strip().lower()
    if primary == req:
        return True
    all_types = [str(c).strip().lower() for c in (station.get("connectorTypes") or [])]
    return req in all_types


def build_stop(
    request: TripRequest,
    station: dict[str, Any],
    current_soc: float,
    segment_distance_km: float,
    next_leg_distance_km: float,
    forecast: dict[str, Any],
) -> dict[str, Any] | None:
    span = full_range_km(request)
    arrival = current_soc - segment_distance_km / span * 100
    stop = charge_for_leg(request, station, arrival, next_leg_distance_km / span * 100, forecast)
    if stop:
        stop.update(arrivalSoc=round(arrival, 2), departureSoc=round(stop["departureSoc"], 2))
    return stop


def eligible(station, connector):
    status = str(station.get("liveStatus") or "").lower()
    return (station_matches_connector(station, connector)
            and station.get("isOperational") is not False
            and station.get("liveStatusTypeId") not in {30, 100, 150, 200}
            and not any(word in status for word in ("closed", "planned", "unavailable", "not operational", "decommission", "offline"))
            and station.get("availablePorts") != 0
            and (station.get("totalPorts") or 0) > 0
            and (station.get("maxPowerKw") or 0) > 0)


def charge_for_leg(request, station, arrival_soc, required_soc, forecast):
    if (arrival_soc < request.reserveSoc - 1e-9 or required_soc + request.reserveSoc > 100 + 1e-9
            or not eligible(station, request.vehicle.connectorType)
            or not forecast or (forecast.get("availablePorts") or 0) <= 0):
        return None
    required_departure_soc = max(arrival_soc, min(100, request.reserveSoc + required_soc + 12))
    charged_energy = max(0, (required_departure_soc - arrival_soc) / 100 * request.vehicle.batteryCapacityKwh)
    charging_power = min(request.vehicle.maxChargingPowerKw, station["maxPowerKw"])
    charging_minutes = round((charged_energy / charging_power) * 60 * 1.12) if charged_energy > 0 else 0
    charging_cost = round(charged_energy * forecast["predictedPricePerKwh"], 2)

    return {
        "station": station,
        "arrivalSoc": arrival_soc,
        "departureSoc": required_departure_soc,
        "chargedEnergyKwh": round(charged_energy, 2),
        "chargingMinutes": charging_minutes,
        "chargingCost": charging_cost,
        "waitMinutes": forecast["predictedWaitMinutes"],
        "forecast": forecast,
    }


def _extract_leg_infos(overall_info: dict[str, Any], waypoints: list[dict[str, float]], departure_hour: int) -> list[dict[str, Any]]:
    """Extract per-leg distance and duration from a multi-waypoint route response.

    If the response includes leg data (Google Routes or OSRM multi-waypoint
    queries both do), use those distances directly instead of making separate
    per-leg calls.  Falls back to individual route_waypoints calls only when leg
    data is missing or mismatched.  Leg source attribution follows the overall
    route source so Google legs are not mislabelled as ``osrm``.
    """
    if len(waypoints) == 2:
        # Single leg — the overall info IS the leg info
        return [overall_info]

    # Legs are only present when a road provider supplied them; anything other
    # than Google is reported as OSRM to preserve the existing attribution.
    leg_source = "google" if overall_info.get("source") == "google" else "osrm"

    # Try to extract legs from the road-provider response
    if "legs" in overall_info and len(overall_info["legs"]) == len(waypoints) - 1:
        leg_infos = []
        for leg in overall_info["legs"]:
            leg_distance_km = round(leg["distance"] / 1000.0, 2)
            # Use traffic-adjusted duration consistent with average_speed
            speed = average_speed(departure_hour)
            leg_duration_minutes = round((leg_distance_km / speed) * 60, 2) if speed > 0 else round((leg_distance_km / 32) * 60, 2)
            leg_infos.append({
                "distanceKm": leg_distance_km,
                "durationMinutes": leg_duration_minutes,
                "source": leg_source,
            })
        return leg_infos

    # Fallback: legs not available in OSRM response — make individual calls
    # (these will be served from cache if already fetched)
    leg_infos = []
    for i in range(len(waypoints) - 1):
        leg_info = route_waypoints([waypoints[i], waypoints[i + 1]], fallback_hour=departure_hour)
        leg_infos.append(leg_info)
    return leg_infos


def build_success_response(
    request: TripRequest,
    final_candidates: list[dict[str, Any]],
    direct_distance_km: float,
    direct_segment_source: str,
    *,
    fallback: bool = False,
    reason: str | None = None,
) -> dict[str, Any]:
    pareto_routes = [route for route in final_candidates if route["isParetoOptimal"]]
    response: dict[str, Any] = {
        "bestRoute": final_candidates[0],
        "alternatives": final_candidates[1:4],
        "paretoRoutes": pareto_routes,
        "directDistanceKm": round(direct_distance_km, 2),
        "feasible": final_candidates[0].get("feasible", True),
        "generatedAt": datetime.now(UTC).isoformat(),
        "routeSource": final_candidates[0]["routeSource"],
        "simulationScenario": request.simulationScenario,
        "optimization": {
            "strategy": "pareto-dynamic-weighted",
            "preferences": optimization_preferences(request),
            "frontierSize": len(pareto_routes),
            "tradeoffChart": tradeoff_chart(pareto_routes or final_candidates),
        },
        "liveSnapshot": live_snapshot(final_candidates),
    }
    if fallback:
        response["fallback"] = True
        response["reason"] = reason or FALLBACK_EXPLANATION
    return _sanitize_for_json(response)


def route_option(
    request: TripRequest,
    label: str,
    geometry: list[dict[str, float]],
    stops: list[dict[str, Any]],
    direct_distance_km: float,
    total_distance_km: float,
    total_drive_minutes: float,
    route_source: str,
) -> dict[str, Any]:
    total_charging_minutes = sum(stop["chargingMinutes"] for stop in stops)
    total_wait_minutes = sum(stop["waitMinutes"] for stop in stops)
    total_travel_minutes = round(total_drive_minutes + total_charging_minutes + total_wait_minutes)
    total_cost = round(sum(stop["chargingCost"] for stop in stops), 2)
    detour = round(max(0, total_distance_km - direct_distance_km), 2)
    route_weights = weights(request.mode)
    avg_availability = 0.92 if not stops else sum(stop["forecast"]["availabilityRatio"] for stop in stops) / len(stops)
    raw_score = (
        100
        - total_distance_km * route_weights["distance"]
        - total_travel_minutes * route_weights["time"]
        - total_cost * route_weights["price"]
        - detour * route_weights["detour"]
        + avg_availability * 100 * route_weights["availability"]
    )
    score = round(clamp(raw_score, 1, 99), 1)
    return {
        "id": f"{label.lower().replace(' ', '-')}-{'-'.join(stop['station']['id'] for stop in stops) or 'direct'}",
        "label": label,
        "geometry": geometry,
        "routePolyline": "",
        "segments": [],
        "totalDistanceKm": round(total_distance_km, 2),
        "totalDriveMinutes": round(total_drive_minutes),
        "providerDriveMinutes": None,
        "providerEtaVersion": 1,
        "totalChargingMinutes": total_charging_minutes,
        "totalWaitMinutes": total_wait_minutes,
        "totalTravelMinutes": total_travel_minutes,
        "totalChargingCost": total_cost,
        "detourKm": detour,
        "finalSoc": round(stops[-1]["departureSoc"] if stops else request.startingSoc, 2),
        "minimumArrivalSoc": round(min([stop["arrivalSoc"] for stop in stops], default=request.startingSoc), 2),
        "safetyBufferSoc": request.safetyBufferSoc or request.reserveSoc,
        "trafficDelayMinutes": total_wait_minutes,
        "averageCongestion": round(1 - avg_availability, 2),
        "score": score,
        "routeSource": route_source,
        "explanation": {
            "distanceScore": round(max(0, 100 - total_distance_km * route_weights["distance"]), 1),
            "timeScore": round(max(0, 100 - total_travel_minutes * route_weights["time"]), 1),
            "priceScore": round(max(0, 100 - total_cost * route_weights["price"]), 1),
            "availabilityScore": round(min(100, (avg_availability * 20 * route_weights["availability"]) * 4), 1),
            "detourScore": round(max(0, 100 - detour * route_weights["detour"]), 1),
            "trafficScore": round(max(0, 100 - total_wait_minutes * 0.8), 1),
            "congestionScore": round(max(0, 100 - (1 - avg_availability) * 100), 1),
            "summary": "Direct route avoids charging uncertainty."
            if not stops
            else f"Route prioritizes available chargers and dynamic price efficiency under the {request.mode} profile.",
        },
        "stops": stops,
    }


def estimated_hops(stations, destination, range_km):
    """Reverse range graph guides the road search through sparse corridors."""
    remaining = list(stations)
    frontier = [destination]
    hops = {}
    for depth in range(1, MAX_STOPS + 1):
        next_frontier = []
        unseen = []
        for station in remaining:
            coords = station["coordinates"]
            if any(road_distance_km(coords, point) <= range_km for point in frontier):
                hops[station["id"]] = depth
                next_frontier.append(coords)
            else:
                unseen.append(station)
        if not next_frontier:
            break
        remaining, frontier = unseen, next_frontier
    return hops


def recommend_route(request: TripRequest, stations: list[dict], forecast_resolver: Callable):
    """Explore alternate charger chains depth-first, validating each directed road leg."""
    origin, destination = request.origin.model_dump(), request.destination.model_dump()
    deadline = monotonic() + 26  # Leave room for the final provider call inside the gateway timeout.
    departure = parse_datetime(request.departureTime)
    catalog = [s for s in stations if eligible(s, request.vehicle.connectorType)]
    candidates = []
    roads = {}
    expansions = 0
    limited = False
    nearest = math.inf
    gap = {}

    def road(a, b):
        key = (a["lat"], a["lng"], b["lat"], b["lng"])
        if key not in roads:
            roads[key] = route_segment(a, b, departure.hour)
        return roads[key]

    direct = road(origin, destination)
    hops = estimated_hops(catalog, destination, usable_range_km(request, 100 - request.reserveSoc))

    def record_gap(point, target, code, detail):
        nonlocal nearest, gap
        remaining = haversine_distance_km(point, destination)
        if remaining <= nearest:
            nearest = remaining
            gap = dict(code=code, detail=detail, **{"from": point, "to": target})

    def explore(point, station, arrival_soc, elapsed, forecast, stops, legs):
        nonlocal expansions, limited
        expansions += 1
        usable = usable_range_km(request, (100 if station else arrival_soc) - request.reserveSoc)
        visited = {s["station"]["id"] for s in stops}
        if station:
            visited.add(station["id"])
        choices = []
        for item in catalog:
            if item["id"] in visited or len(visited) >= MAX_STOPS:
                continue
            coords = item["coordinates"]
            distance = haversine_distance_km(point, coords)
            if distance <= usable:
                # Prefer progress along the corridor while leaving room for road detours.
                priority = haversine_distance_km(coords, destination) + 3 * max(0, distance - usable * .70)
                choices.append(((hops.get(item["id"], MAX_STOPS + 1), priority), item["id"], item))
        choices.sort(key=lambda entry: entry[:2])
        targets = [None] if not station or haversine_distance_km(point, destination) <= usable else []
        targets.extend(item for _, _, item in choices)
        record_gap(point, destination, "coverage_gap", "No reachable compatible charger chain was verified from this point.")
        for target in targets:
            if len(candidates) >= 4:
                return
            if len(roads) >= MAX_ROAD_CHECKS or expansions >= MAX_EXPANSIONS or monotonic() >= deadline:
                limited = True
                return
            end = target["coordinates"] if target else destination
            leg = road(point, end)
            if leg["source"] in {"fallback", "heuristic"}:
                record_gap(point, end, "provider_unavailable", "Road provider could not verify this leg.")
                if not station and not target:
                    return
                continue
            minutes = leg["durationMinutes"]
            energy = leg["distanceKm"] / request.vehicle.efficiencyKmPerKwh
            stop = None
            # At a charging stop select energy for the actual departure-hour AC load.
            # Test the three possible power bands and keep the smallest sufficient charge.
            options = []
            for power in ((.75, 1.25, 1.8) if request.simulateAcUsage else (0,)):
                needed = (energy + power * minutes / 60) * 100 / request.vehicle.batteryCapacityKwh
                stop = charge_for_leg(request, station, arrival_soc, needed, forecast) if station else None
                if station and stop is None:
                    continue
                leave = elapsed + (stop["waitMinutes"] + stop["chargingMinutes"] if stop else 0)
                hour = (departure + timedelta(minutes=leave)).hour
                actual_power = (1.8 if 11 <= hour <= 17 else 1.25 if 8 <= hour <= 21 else .75) if request.simulateAcUsage else 0
                consumption = energy + actual_power * minutes / 60
                soc = (stop["departureSoc"] if stop else arrival_soc) - consumption * 100 / request.vehicle.batteryCapacityKwh
                if soc >= request.reserveSoc - 1e-9:
                    options.append((leave, stop, consumption, soc))
            if not options:
                record_gap(point, end, "reserve_gap", f'The {leg["distanceKm"]:.1f} km road leg exceeds usable charge at the required reserve.')
                continue
            leave, stop, consumption, soc = min(options, key=lambda o: o[0])
            next_stops = stops + ([stop] if stop else [])
            next_legs = legs + [dict(leg, energyKwh=consumption, arrivalSoc=round(soc, 2))]
            eta = leave + minutes
            if target:
                prediction = forecast_resolver(target["id"], eta)
                if not prediction or any(prediction.get(k) is None for k in ("availablePorts", "availabilityRatio", "predictedWaitMinutes", "predictedPricePerKwh")):
                    record_gap(point, end, "unknown_forecast", f'Arrival forecast unavailable for {target["name"]}.')
                    continue
                if prediction["availablePorts"] <= 0:
                    record_gap(point, end, "no_ports", f'No ports predicted at {target["name"]} on arrival.')
                    continue
                explore(end, target, soc, eta, prediction, next_stops, next_legs)
            else:
                geometry = list(next_legs[0]["geometry"])
                for segment in next_legs[1:]:
                    geometry.extend(segment["geometry"][1:])
                sources = {seg["source"] for seg in next_legs}
                label = f"{len(next_stops)}-Stop Route" if next_stops else "Direct Route"
                candidate = route_option(request, label, geometry, next_stops, direct["distanceKm"],
                                         sum(segment["distanceKm"] for segment in next_legs), sum(segment["durationMinutes"] for segment in next_legs),
                                         next(iter(sources)) if len(sources) == 1 else "mixed")
                candidate.update(feasible=True, finalSoc=round(soc, 2), drivingEnergyKwh=sum(segment["energyKwh"] for segment in next_legs),
                                 minimumArrivalSoc=round(min([soc] + [s["arrivalSoc"] for s in next_stops]), 2))
                candidate["roadLegs"] = []
                for segment in next_legs:
                    road_leg = {k: segment[k] for k in ("distanceKm", "durationMinutes", "energyKwh", "arrivalSoc")}
                    raw = segment.get("providerDriveMinutes")
                    road_leg["routeSource"] = segment["source"]
                    road_leg["providerDriveMinutes"] = (
                        raw if segment["source"] in {"google", "osrm"}
                        and type(raw) in (int, float) and math.isfinite(raw) and raw >= 0 else None
                    )
                    candidate["roadLegs"].append(road_leg)
                raw_minutes = [leg["providerDriveMinutes"] for leg in candidate["roadLegs"]]
                if candidate["routeSource"] in {"google", "osrm"} and None not in raw_minutes:
                    candidate["providerDriveMinutes"] = sum(raw_minutes)
                candidates.append(candidate)
                if station:
                    return  # Extending this successful branch adds a redundant stop.

    explore(origin, None, request.startingSoc, 0, None, [], [])
    if not candidates:
        if limited:
            gap["searchLimitReached"] = True
            gap["detail"] += " The search limit was reached."
        preview = route_option(request, "Route preview", direct["geometry"], [], direct["distanceKm"],
                               direct["distanceKm"], direct["durationMinutes"], direct["source"])
        preview.update(feasible=False, finalSoc=None, minimumArrivalSoc=None)
        preview["explanation"]["summary"] = gap["detail"]
        candidates.append(preview)
    result = build_success_response(request, finalize_routes(candidates, request), direct["distanceKm"], direct["source"])
    if not result["feasible"]:
        result.update(reason=gap["detail"], blockingGap=gap)
    return result
