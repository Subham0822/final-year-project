from __future__ import annotations

import math
from collections import deque
from time import monotonic
from datetime import UTC, datetime, timedelta
from typing import Any, Callable

from .domain import (FROZEN_OSRM, ROAD_PROVIDERS, clamp, haversine_distance_km, heuristic_segment, parse_datetime,
                     road_distance_km, route_segment, route_waypoints, routing_provenance, traffic_multiplier)
from .energy import SOC_EPSILON, energy_estimate, physics_energy, required_soc
from .models import Estimate, TripRequest
from .posted_tariffs import BILLING_EFFICIENCY, posted_tariff
from .repository import station_listing

FALLBACK_EXPLANATION = (
    "Generated using fallback routing because complete charging coverage was unavailable."
)
MAX_ROAD_CHECKS = 36
MAX_STOPS = 18
MAX_EXPANSIONS = 128
# Match the selector's input bound; stop search before evaluating further routes,
# never truncate or pre-rank feasible candidates handed to the LSTM.
MAX_MODEL_CANDIDATES = 64
MAX_GRAPH_STATIONS = 8
MAX_GRAPH_NEIGHBORS = 3
CHARGING_TIME_FACTOR = 1.12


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
    return full_range_km(request) * (soc / 100) / (request.vehicle.k_energy * (1 + max(0.10, request.energySpread)))


def weights(mode: str) -> dict[str, float]:
    if mode == "fastest":
        return {"distance": 0.18, "time": 0.34, "price": 0.12, "detour": 0.16}
    if mode == "cheapest":
        return {"distance": 0.16, "time": 0.16, "price": 0.34, "detour": 0.16}
    return {"distance": 0.2, "time": 0.26, "price": 0.2, "detour": 0.16}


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


def route_objectives(route: dict[str, Any], request: TripRequest) -> dict[str, float | None]:
    drive_energy_kwh = route["drivingEnergyKwh"] if "drivingEnergyKwh" in route else physics_energy(request, route["totalDistanceKm"])
    battery_usage_kwh = round(drive_energy_kwh, 2)
    battery_usage_percent = round(min(100, (battery_usage_kwh / request.vehicle.batteryCapacityKwh) * 100), 1)
    return {
        "timeMinutes": route["plannedMinutes"],
        "cost": route["totalChargingCost"],
        "batteryUsageKwh": battery_usage_kwh,
        "batteryUsagePercent": battery_usage_percent,
        "waitTimeMinutes": route["totalWaitMinutes"],
    }


def dominates(a: dict[str, float | None], b: dict[str, float | None], dimensions: list[str]) -> bool:
    return (all(a[key] <= b[key] for key in dimensions)
            and any(a[key] < b[key] for key in dimensions))


def normalize_score(value: float, minimum: float, maximum: float) -> float:
    if maximum <= minimum:
        return 0
    return (value - minimum) / (maximum - minimum)


def tradeoff_chart(routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not routes or any(route["objectives"]["cost"] is None for route in routes):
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


def finalize_routes(routes: list[dict[str, Any]], request: TripRequest, *, model_order: bool = False) -> list[dict[str, Any]]:
    feasible_routes = [route for route in routes if route.get("feasible", True)]
    comparison_pool = feasible_routes or routes
    for route in routes:
        route["objectives"] = route_objectives(route, request)
        legs = route.get("roadLegs", [])
        energy = Estimate.unknown()
        if legs:
            estimates = [leg["energyEstimateKwh"] for leg in legs]
            energy = Estimate.known(
                sum(item["value"] for item in estimates), estimates[0]["source"],
                low=sum(item["low"] for item in estimates), high=sum(item["high"] for item in estimates),
            )
        route["energyEstimateKwh"] = energy.model_dump(mode="json")
        for field, estimate_field, basis in (
            ("totalChargingCost", "chargingCostEstimateInr", "costBasis"),
            ("totalWaitMinutes", "waitEstimateMinutes", "waitBasis"),
        ):
            value = route[field]
            estimate = Estimate.unknown()
            if value is not None:
                sources = {stop[basis] for stop in route["stops"]} - {"no_charging"}
                source = next(iter(sources)) if len(sources) == 1 else "mixed" if sources else "no_charging"
                estimate = Estimate.known(value, source)
            route[estimate_field] = estimate.model_dump(mode="json")
    columns = {
        key: [route["objectives"][key] for route in comparison_pool]
        for key in ("timeMinutes", "cost", "batteryUsageKwh", "waitTimeMinutes")
    }
    comparable = {key: values for key, values in columns.items() if None not in values}
    if model_order:
        pass  # Preserve the LSTM ordering; objective summaries do not rank routes.
    elif request.mode == "cheapest":
        routes.sort(key=lambda route: (route["totalChargingCost"] is None,
                                       route["totalChargingCost"] or 0, route["plannedMinutes"]))
    elif request.mode == "fastest":
        routes.sort(key=lambda route: route["plannedMinutes"])
    else:
        prefs = optimization_preferences(request)
        objective_weights = {"timeMinutes": prefs["time"], "cost": prefs["cost"],
                             "batteryUsageKwh": prefs["batteryUsage"], "waitTimeMinutes": prefs["waitTime"]}
        weight_sum = sum(objective_weights[key] for key in comparable)
        for route in comparison_pool:
            penalty = sum(objective_weights[key] * normalize_score(route["objectives"][key], min(values), max(values))
                          for key, values in comparable.items())
            route["score"] = round(100 * (1 - penalty / weight_sum), 2) if weight_sum else 100
        routes.sort(key=lambda route: -route["score"])
    routes.sort(key=lambda route: route.get("feasible", True), reverse=True)

    fastest = min(feasible_routes, key=lambda route: route["plannedMinutes"], default=None)
    known_costs = [route for route in feasible_routes if route["totalChargingCost"] is not None]
    cheapest = min(known_costs, key=lambda route: route["totalChargingCost"], default=None)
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
        route["weightedScore"] = None if model_order else route["score"]
        cost = route["totalChargingCost"]
        wait = route["totalWaitMinutes"]
        time_basis = "drive and charge" if wait is None else "planned travel"
        route["explanation"]["tradeoffSummary"] = (
            f"{route['plannedMinutes']} min {time_basis}, "
            f"{'charging cost unknown' if cost is None else f'INR {round(cost)} estimated charging cost'}."
        )
        if not model_order and request.mode == "cheapest" and route.get("feasible", True) and cost is None:
            route["costRankingNote"] = (
                "Charging cost is unknown. Routes with a known cost rank first."
                if known_costs else
                "Charging costs are unknown. Routes are ordered by planned time."
            )
        route["explanation"]["chosenBecause"] = [
            f"Route distance: {route['totalDistanceKm']} km",
            f"Charging stops: {len(route['stops'])}",
        ]

    for route in routes:
        dominance_count = 0
        if route.get("feasible", True):
            dominance_count = sum(candidate is not route and
                                  dominates(candidate["objectives"], route["objectives"], list(comparable))
                                  for candidate in feasible_routes)
        route["dominanceCount"] = dominance_count
        route["isParetoOptimal"] = route.get("feasible", True) and dominance_count == 0
        route["paretoRank"] = dominance_count + 1
    return routes


def live_snapshot(routes: list[dict[str, Any]], demo: bool) -> dict[str, Any]:
    forecasts = [stop["forecast"] for route in routes for stop in route["stops"] if stop["forecast"]]
    prices = [f["predictedPricePerKwh"] for f in forecasts if f["predictedPricePerKwh"] is not None]
    return {
        "isSimulated": demo,
        "isRealtime": False,
        "availabilityState": "simulated" if forecasts else "unknown",
        "refreshedAt": datetime.now(UTC).isoformat(),
        "trafficLevel": None,
        "trafficMultiplier": None,
        "averageAvailabilityRatio": round(sum(f["availabilityRatio"] for f in forecasts) / len(forecasts), 2)
        if forecasts else None,
        "averagePredictedPricePerKwh": round(sum(prices) / len(prices), 2) if prices else None,
        "monitoredStations": 0,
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
    incoming = energy_estimate(request, physics_energy(request, segment_distance_km))
    outgoing = energy_estimate(request, physics_energy(request, next_leg_distance_km))
    arrival = current_soc - required_soc(request, incoming)
    stop = charge_for_leg(request, station, arrival, required_soc(request, outgoing), forecast)
    if stop:
        stop.update(arrivalSoc=round(arrival, 2), departureSoc=round(stop["departureSoc"], 2))
    return stop


def connector_power(station, connector):
    equipment = station.get("equipment")
    if not equipment:
        if station.get("dataSource") in {"openchargemap", "public_station_listing"}:
            return (station.get("sourcePowerKw") or 0) if len(station.get("connectorTypes") or []) == 1 else 0
        return station.get("maxPowerKw") or 0
    return max((item.get("sourcePowerKw") or 0 for item in equipment
                if station_matches_connector(item, connector)), default=0)


def eligible(station, connector, demo=False):
    if not station_matches_connector(station, connector):
        return False
    if not demo:
        return (station.get("dataSource") != "synthetic"
                and station.get("stationType") != "mobile"
                and station.get("sourceAccessTypeId") != 2  # OCM private access
                and station.get("catalogStatus") not in {"planned", "decommissioned", "removed"}
                and connector_power(station, connector) > 0)
    status = str(station.get("liveStatus") or "").lower()
    return (station.get("isOperational") is not False
            and station.get("liveStatusTypeId") not in {30, 100, 150, 200}
            and not any(word in status for word in ("closed", "planned", "unavailable", "not operational", "decommission", "offline"))
            and station.get("availablePorts") != 0
            and (station.get("totalPorts") or 0) > 0
            and (station.get("maxPowerKw") or 0) > 0)


def charge_for_leg(request, station, arrival_soc, required_soc, forecast, arrival_time=None):
    demo = request.planningMode == "demo"
    connector = request.vehicle.connectorType
    if (arrival_soc < request.reserveSoc - SOC_EPSILON or required_soc + request.reserveSoc > 100 + SOC_EPSILON
            or not eligible(station, connector, demo)
            or (demo and (not forecast or (forecast.get("availablePorts") or 0) <= 0))):
        return None
    required_departure_soc = max(arrival_soc, min(100, request.reserveSoc + required_soc + 12))
    charged_energy = max(0, (required_departure_soc - arrival_soc) / 100 * request.vehicle.batteryCapacityKwh)
    listed_power = station["maxPowerKw"] if demo else connector_power(station, connector)
    charging_power = min(request.vehicle.maxChargingPowerKw, listed_power)
    charging_minutes = math.ceil((charged_energy / charging_power) * 60 * CHARGING_TIME_FACTOR) if charged_energy > 0 else 0
    billed_energy = charged_energy / BILLING_EFFICIENCY
    quote = None
    price_per_kwh = None
    if charged_energy == 0:
        cost, cost_basis, wait, wait_basis = 0, "no_charging", 0, "no_charging"
    elif demo:
        price_per_kwh = forecast["predictedPricePerKwh"]
        cost, cost_basis = charged_energy * price_per_kwh, "simulated"
        wait, wait_basis = forecast["predictedWaitMinutes"], "simulated"
    else:
        wait = request.assumedWaitMinutesPerStop
        wait_basis = "user_assumption" if wait is not None else "unknown"
        if wait is None and request.syntheticWaitPrice:
            # A reproducible scenario, not an observed queue or a live forecast.
            hour = (arrival_time or parse_datetime(request.departureTime)).hour
            peak = 1 if 8 <= hour <= 10 or 17 <= hour <= 21 else 0
            ports = max(1, station.get("totalPorts") or 1)
            station_variation = sum(ord(char) for char in str(station["id"])) % 7
            wait = min(45, max(0, 5 + 12 * peak + station_variation * 2 - min(ports, 6) * 2))
            wait_basis = "simulated"
        # The catalog quote must cover the entire modeled charging window.
        start = (arrival_time or parse_datetime(request.departureTime)) + timedelta(minutes=wait or 0)
        quote = posted_tariff(station, connector, start, charging_minutes)
        if quote:
            price_per_kwh = quote.inrPerKwh
            cost = billed_energy * price_per_kwh + quote.sessionFeeInr + quote.parkingFeeInr
            cost_basis = "posted_quote"
        elif request.assumedPriceInrPerKwh is not None:
            price_per_kwh = request.assumedPriceInrPerKwh
            cost, cost_basis = billed_energy * price_per_kwh, "user_assumption"
        elif request.syntheticWaitPrice:
            # Use a transparent scenario rate only when no valid posted quote exists.
            price_per_kwh = 16 + min(6, listed_power / 50) + (2 if 17 <= start.hour <= 21 else 0)
            cost, cost_basis = billed_energy * price_per_kwh, "simulated"
        else:
            cost, cost_basis = None, "unknown"

    return {
        "station": station_listing(station),
        "arrivalSoc": arrival_soc,
        "departureSoc": required_departure_soc,
        "chargedEnergyKwh": round(charged_energy, 2),
        "estimatedBilledEnergyKwh": round(billed_energy, 2) if not demo else None,
        "chargingPowerKw": charging_power,
        "listedConnectorPowerKw": listed_power,
        "chargingMinutes": charging_minutes,
        "chargingCost": round(cost, 2) if cost is not None else None,
        "costBasis": cost_basis,
        "pricePerKwh": price_per_kwh,
        "postedQuote": quote.model_dump(mode="json") if quote else None,
        "waitMinutes": wait,
        "waitBasis": wait_basis,
        "availabilityState": "simulated" if demo else "unknown",
        "forecast": forecast if demo else None,
    }


def _extract_leg_infos(overall_info: dict[str, Any], waypoints: list[dict[str, float]], departure_hour: int) -> list[dict[str, Any]]:
    """Reuse supplied leg distances and retain each provider's original duration."""
    if len(waypoints) == 2:
        return [overall_info]
    source = overall_info["source"]
    if source in ROAD_PROVIDERS and len(overall_info.get("legs", [])) == len(waypoints) - 1:
        multiplier = traffic_multiplier(departure_hour) if source == "osrm" else 1
        return [
            {"distanceKm": round(leg["distance"] / 1000, 2),
             "durationMinutes": round(leg["duration"] / 60 * multiplier, 2),
             "providerDriveMinutes": leg["duration"] / 60,
             "source": source}
            for leg in overall_info["legs"]
        ]
    return [route_waypoints([a, b], fallback_hour=departure_hour) for a, b in zip(waypoints, waypoints[1:])]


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
        "alternatives": final_candidates[1:],
        "routes": final_candidates,
        "paretoRoutes": pareto_routes,
        "directDistanceKm": round(direct_distance_km, 2),
        "feasible": final_candidates[0].get("feasible", True),
        "generatedAt": datetime.now(UTC).isoformat(),
        "routeSource": final_candidates[0]["routeSource"],
        "simulationScenario": request.simulationScenario,
        "planningMode": request.planningMode,
        "assumptions": {
            "version": "india-planning-v3",
            "energySpread": max(0.10, request.energySpread),
            "vehicleBasis": "user_assumption",
            "vehicle": request.vehicle.model_dump(),
            "waitMinutesPerStop": request.assumedWaitMinutesPerStop,
            "priceInrPerKwh": request.assumedPriceInrPerKwh,
            "chargingTimeFactor": CHARGING_TIME_FACTOR,
            "billingEfficiency": BILLING_EFFICIENCY,
        },
        "optimization": {
            "strategy": "pareto-dynamic-weighted",
            "preferences": optimization_preferences(request),
            "frontierSize": len(pareto_routes),
            "tradeoffChart": tradeoff_chart(final_candidates),
        },
        "liveSnapshot": live_snapshot(final_candidates, request.planningMode == "demo"),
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
    *, neural: bool = False,
) -> dict[str, Any]:
    total_charging_minutes = sum(stop["chargingMinutes"] for stop in stops)
    waits = [stop["waitMinutes"] for stop in stops]
    costs = [stop["chargingCost"] for stop in stops]
    total_wait_minutes = sum(waits) if None not in waits else None
    planned_minutes = round(total_drive_minutes + total_charging_minutes + (total_wait_minutes or 0))
    total_cost = round(sum(costs), 2) if None not in costs else None
    detour = round(max(0, total_distance_km - direct_distance_km), 2)
    route_weights = weights(request.mode)
    score = None if neural else round(clamp(100 - total_distance_km * route_weights["distance"]
                        - planned_minutes * route_weights["time"] - detour * route_weights["detour"], 1, 99), 1)
    ratios = [stop["forecast"]["availabilityRatio"] for stop in stops if stop["forecast"]]
    avg_availability = round(sum(ratios) / len(ratios), 2) if ratios else None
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
        "totalTravelMinutes": planned_minutes if total_wait_minutes is not None else None,
        "plannedMinutes": planned_minutes,
        "timeBasis": "drive_and_charge_excludes_unknown_wait" if total_wait_minutes is None else "planned_with_wait",
        "planningMode": request.planningMode,
        "roadProvenance": routing_provenance(route_source),
        "totalChargingCost": total_cost,
        "detourKm": detour,
        "finalSoc": round(stops[-1]["departureSoc"] if stops else request.startingSoc, 2),
        "minimumArrivalSoc": round(min([stop["arrivalSoc"] for stop in stops], default=request.startingSoc), 2),
        "safetyBufferSoc": request.safetyBufferSoc or request.reserveSoc,
        "availabilityProbability": avg_availability,
        "score": score,
        "routeSource": route_source,
        "explanation": {
            "distanceScore": None if neural else round(max(0, 100 - total_distance_km * route_weights["distance"]), 1),
            "timeScore": None if neural else round(max(0, 100 - planned_minutes * route_weights["time"]), 1),
            "priceScore": None if neural else round(max(0, 100 - total_cost * route_weights["price"]), 1) if total_cost is not None else None,
            "availabilityScore": avg_availability,
            "detourScore": None if neural else round(max(0, 100 - detour * route_weights["detour"]), 1),
            "summary": "Direct route within modeled reserve."
            if not stops else "Compatible charging stops within modeled reserve.",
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


def candidate_road_graph(origin, destination, catalog, resolve_road, hour, deadline):
    """Discover a bounded directed provider graph without energy/SOC predictions.

    Breadth-first discovery leaves road-check budget for downstream chargers.
    Geographic neighbor pruning is a search bound, never a feasibility test.
    """
    def node(point):
        return (point["lat"], point["lng"])

    def geographic_bridge_chain():
        """Find a bounded charger detour when the direct corridor has a gap.

        Air distance only proposes a provider road chain; GNN energy and the
        existing reserve/connector checks still decide whether it is usable.
        """
        points = [origin, *[station["coordinates"] for station in catalog], destination]
        goal = len(points) - 1
        parents = {0: None}
        queue = deque([0])
        while queue and len(parents) < len(points):
            current = queue.popleft()
            if current == goal:
                break
            for index in range(1, len(points)):
                if index not in parents and haversine_distance_km(points[current], points[index]) <= 250:
                    parents[index] = current
                    queue.append(index)
        if goal not in parents:
            return None
        chain = []
        current = parents[goal]
        while current not in (None, 0):
            chain.append(catalog[current - 1])
            current = parents[current]
        chain.reverse()
        return chain if len(chain) <= MAX_GRAPH_STATIONS else None

    roads, adjacency = {}, {}
    frontier = [origin]
    discovered = {node(origin)}
    limited = False
    # Spread a large catalog across the whole corridor; nearest-only discovery
    # otherwise spends the entire provider budget in the departure city.
    pool = catalog
    if len(catalog) > MAX_GRAPH_STATIONS:
        # The direct provider geometry describes the road corridor. A straight
        # line can cross a charger desert while the actual road bends through
        # cities with usable stations.
        direct_key = (*node(origin), *node(destination))
        direct = resolve_road(origin, destination, hour)
        roads[direct_key] = direct
        if direct is not None and direct["source"] in ROAD_PROVIDERS:
            adjacency.setdefault(node(origin), []).append(None)
        geometry = (direct or {}).get("geometry") or [origin, destination]
        if len(geometry) < 2:
            geometry = [origin, destination]
        distances = [0.0]
        for start, end in zip(geometry, geometry[1:]):
            distances.append(distances[-1] + haversine_distance_km(start, end))

        def corridor_anchor(fraction):
            target_distance = distances[-1] * fraction
            index = next((i for i, distance in enumerate(distances)
                          if distance >= target_distance), len(geometry) - 1)
            if index == 0:
                return geometry[0]
            span = distances[index] - distances[index - 1]
            portion = (target_distance - distances[index - 1]) / span if span else 0
            return {key: geometry[index - 1][key] + portion *
                    (geometry[index][key] - geometry[index - 1][key])
                    for key in ("lat", "lng")}

        selected = {}
        for index in range(MAX_GRAPH_STATIONS):
            fraction = index / MAX_GRAPH_STATIONS
            anchor = corridor_anchor(fraction)
            station = min(catalog, key=lambda s: (
                haversine_distance_km(anchor, s["coordinates"]), s["id"]))
            selected[station["id"]] = station
        pool = list(selected.values())
        corridor_points = [origin, *[station["coordinates"] for station in pool], destination]
        if any(haversine_distance_km(start, end) > 300
               for start, end in zip(corridor_points, corridor_points[1:])):
            bridge = geographic_bridge_chain()
            if bridge:
                pool = bridge
        limited = True
        # Verify one forward corridor before spending provider time on detours.
        # A long trip otherwise exhausts the deadline at its first few nodes.
        spine = [station for station in pool if
                 haversine_distance_km(station["coordinates"], origin) > 5 and
                 haversine_distance_km(station["coordinates"], destination) > 5]
        point = origin
        connected = True
        for target in [*spine, None]:
            key = (*node(point), *node(target["coordinates"] if target else destination))
            if key in roads:
                continue
            if len(roads) >= MAX_ROAD_CHECKS or monotonic() >= deadline:
                return roads, adjacency, True
            end = target["coordinates"] if target else destination
            roads[key] = resolve_road(point, end, hour)
            leg = roads[key]
            if leg is not None and leg["source"] in ROAD_PROVIDERS:
                adjacency.setdefault(node(point), []).append(target)
                if connected and target and node(end) not in discovered:
                    discovered.add(node(end))
                    frontier.append(end)
            else:
                connected = False
            point = end
    neighbor_limit = MAX_GRAPH_NEIGHBORS if len(pool) > MAX_GRAPH_NEIGHBORS + 1 else MAX_GRAPH_NEIGHBORS + 1
    for point in frontier:
        remaining = haversine_distance_km(point, destination)
        neighbors = [s for s in pool if node(s["coordinates"]) not in {node(point), node(destination), node(origin)}]
        neighbors.sort(key=lambda s: (
            haversine_distance_km(point, s["coordinates"]) + 3 * max(
                0, haversine_distance_km(s["coordinates"], destination) - remaining), s["id"]))
        limited |= len(neighbors) > neighbor_limit
        targets = [None, *neighbors[:neighbor_limit]]
        adjacency.setdefault(node(point), [])
        for target in targets:
            if len(roads) >= MAX_ROAD_CHECKS or monotonic() >= deadline:
                return roads, adjacency, True
            end = target["coordinates"] if target else destination
            if node(point) == node(end):
                continue
            key = (*node(point), *node(end))
            if key not in roads:
                roads[key] = resolve_road(point, end, hour)
            leg = roads[key]
            if leg is None or leg["source"] not in ROAD_PROVIDERS:
                continue
            if target not in adjacency[node(point)]:
                adjacency[node(point)].append(target)
            if target and node(end) not in discovered:
                discovered.add(node(end))
                frontier.append(end)
    return roads, adjacency, limited


def recommend_route(
    request: TripRequest, stations: list[dict], forecast_resolver: Callable | None = None,
    *, evaluate_simulation: Callable | None = None, road_resolver: Callable | None = None,
    reference_preview: dict | None = None, models: Any = None,
):
    """Explore alternate charger chains depth-first, validating each directed road leg."""
    origin, destination = request.origin.model_dump(), request.destination.model_dump()
    deadline = monotonic() + 26  # Leave room for the final provider call inside the gateway timeout.
    departure = parse_datetime(request.departureTime)
    demo = request.planningMode == "demo"
    include_timeline = request.simulationInference is not None or models is not None
    catalog = [s for s in stations if eligible(s, request.vehicle.connectorType, demo)]
    candidates = []
    roads = {}
    expansions = 0
    limited = False
    nearest = math.inf
    gap = {}
    resolve_road = road_resolver or route_segment
    adjacency = {}

    def road(a, b):
        key = (a["lat"], a["lng"], b["lat"], b["lng"])
        if models is not None:
            return roads.get(key)
        if key not in roads:
            roads[key] = resolve_road(a, b, departure.hour)
        return roads[key]

    if models is not None:
        roads, adjacency, limited = candidate_road_graph(
            origin, destination, catalog, resolve_road, departure.hour, deadline)
        # Provider routes may exceed the trained model's per-edge input bounds.
        # Such edges are unusable; they must not invalidate the entire graph.
        for key, leg in roads.items():
            if leg is None or leg["source"] not in ROAD_PROVIDERS:
                continue
            distance = leg.get("distanceKm")
            minutes = leg.get("providerDriveMinutes")
            if any(type(value) not in (int, float) or not math.isfinite(value)
                   for value in (distance, minutes)) or not (0.001 <= distance <= 2000
                   and 0.001 <= minutes <= 3000):
                roads[key] = None
        keys = [key for key, leg in roads.items() if leg is not None and leg["source"] in ROAD_PROVIDERS]
        if keys:
            predictions = models.predict_roads([
                ({"lat": key[0], "lng": key[1]}, {"lat": key[2], "lng": key[3]}, roads[key])
                for key in keys])
            if not isinstance(predictions, list) or len(predictions) != len(keys):
                raise ValueError("GNN returned invalid road graph outcomes")
            for key, prediction in zip(keys, predictions, strict=True):
                leg = roads[key]
                if not isinstance(prediction, dict):
                    raise ValueError("GNN returned invalid road outcomes")
                minutes, energy = prediction["durationMinutes"], prediction["energyKwh"]
                if prediction.get("source") != "gnn_synthetic" or any(
                    type(value) not in (int, float) or not math.isfinite(value) or value <= 0
                    for value in (minutes, energy)
                ):
                    raise ValueError("GNN returned invalid road outcomes")
                roads[key] = dict(leg, durationMinutes=minutes, modelEnergyKwh=energy,
                           energySource=prediction["source"], modelPrediction=prediction)

    # A frozen preview can contain several legs. Only resolved edges may enter the search.
    if models is not None:
        direct = road(origin, destination)
        if direct is None or direct["source"] not in ROAD_PROVIDERS:
            direct = dict(distanceKm=haversine_distance_km(origin, destination), source="unavailable")
        hops = {}
    else:
        direct = reference_preview or road(origin, destination) or heuristic_segment(origin, destination, departure.hour)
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
        usable = usable_range_km(request, (100 if station else arrival_soc) - request.reserveSoc) if models is None else 0
        visited = {s["station"]["id"] for s in stops}
        if station:
            visited.add(station["id"])
        choices = []
        for item in (catalog if models is None else []):
            if item["id"] in visited or len(visited) >= MAX_STOPS:
                continue
            coords = item["coordinates"]
            distance = haversine_distance_km(point, coords)
            if road_resolver is not None or distance <= usable:
                # Prefer progress along the corridor while leaving room for road detours.
                priority = haversine_distance_km(coords, destination) + 3 * max(0, distance - usable * .70)
                choices.append(((hops.get(item["id"], MAX_STOPS + 1), priority), item["id"], item))
        choices.sort(key=lambda entry: entry[:2])
        targets = [None] if (road_resolver is not None or not station
                             or haversine_distance_km(point, destination) <= usable) else []
        targets.extend(item for _, _, item in choices)
        if models is not None:
            targets = [target for target in adjacency.get((point["lat"], point["lng"]), [])
                       if target is None or (target["id"] not in visited and len(visited) < MAX_STOPS)]
        record_gap(point, destination, "coverage_gap", "No reachable compatible charger chain was verified from this point.")
        if models is not None and not adjacency.get((point["lat"], point["lng"])):
            record_gap(point, destination, "provider_unavailable", "Road provider could not verify outgoing candidate roads.")
        for target in targets:
            if models is None and len(candidates) >= 4:
                return
            if models is not None and len(candidates) >= MAX_MODEL_CANDIDATES:
                limited = True
                return
            # Neural planning resolves every provider road before exploration.
            # Once the graph is frozen, this search makes no network calls, so
            # a slow provider must not discard already verified routes.
            if (models is None and len(roads) >= MAX_ROAD_CHECKS) or expansions >= MAX_EXPANSIONS or (models is None and monotonic() >= deadline):
                limited = True
                return
            end = target["coordinates"] if target else destination
            leg = road(point, end)
            if leg is None:
                if models is not None:
                    record_gap(point, end, "provider_road_unavailable",
                               "No model-supported verified road leg connects these waypoints.")
                else:
                    record_gap(point, end, "frozen_road_unavailable",
                               "No verified frozen road leg connects these waypoints.")
                continue
            if leg["source"] in {"fallback", "heuristic"}:
                record_gap(point, end, "provider_unavailable", "Road provider could not verify this leg.")
                if not station and not target:
                    return
                continue
            minutes = leg["durationMinutes"]
            hvac_kw = request.simulationInference.hvacKw if leg["source"] == FROZEN_OSRM else 0
            stop = None
            # At a charging stop select energy for the actual departure-hour AC load.
            # Test the three possible power bands and keep the smallest sufficient charge.
            options = []
            for power in ((0,) if models is not None else (.75, 1.25, 1.8) if request.simulateAcUsage else (0,)):
                if models is not None:
                    trial_estimate = energy_estimate(request, leg["modelEnergyKwh"], source="gnn_synthetic")
                else:
                    trial_energy = physics_energy(request, leg["distanceKm"], (hvac_kw + power) * minutes / 60)
                    trial_estimate = energy_estimate(request, trial_energy)
                needed = required_soc(request, trial_estimate)
                stop = charge_for_leg(request, station, arrival_soc, needed, forecast,
                                      departure + timedelta(minutes=elapsed)) if station else None
                if station and stop is None:
                    continue
                leave = elapsed + ((stop["waitMinutes"] or 0) + stop["chargingMinutes"] if stop else 0)
                hour = (departure + timedelta(minutes=leave)).hour
                actual_power = (1.8 if 11 <= hour <= 17 else 1.25 if 8 <= hour <= 21 else .75) if request.simulateAcUsage else 0
                if models is not None:
                    estimate = trial_estimate
                else:
                    consumption = physics_energy(request, leg["distanceKm"], (hvac_kw + actual_power) * minutes / 60)
                    estimate = energy_estimate(request, consumption)
                soc = (stop["departureSoc"] if stop else arrival_soc) - required_soc(request, estimate)
                if soc >= request.reserveSoc - SOC_EPSILON:
                    options.append((leave, stop, estimate, soc))
            if not options:
                record_gap(point, end, "reserve_gap", f'The {leg["distanceKm"]:.1f} km road leg exceeds usable charge at the upper energy estimate and required reserve.')
                continue
            leave, stop, estimate, soc = min(options, key=lambda o: o[0])
            eta = leave + minutes
            next_leg = dict(leg, energyKwh=estimate.value, energyEstimateKwh=estimate.model_dump(mode="json"),
                            arrivalSoc=round(soc, 2))
            if include_timeline:
                next_leg.update(
                    expectedDepartureAt=(departure + timedelta(minutes=leave)).isoformat(),
                    expectedArrivalAt=(departure + timedelta(minutes=eta)).isoformat(),
                )
                if stop:
                    stop.update(expectedArrivalAt=(departure + timedelta(minutes=elapsed)).isoformat(),
                                expectedDepartureAt=next_leg["expectedDepartureAt"])
            next_stops = stops + ([stop] if stop else [])
            next_legs = legs + [next_leg]
            if target:
                prediction = None
                if demo:
                    prediction = forecast_resolver(target["id"], eta) if forecast_resolver else None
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
                                         next(iter(sources)) if len(sources) == 1 else "mixed", neural=models is not None)
                if models is not None:
                    candidate["roadProvenance"]["etaBasis"] = "gnn_synthetic"
                    candidate["id"] += f"-candidate-{len(candidates) + 1}"
                candidate.update(feasible=True, finalSoc=round(soc, 2), drivingEnergyKwh=sum(segment["energyKwh"] for segment in next_legs),
                                 minimumArrivalSoc=round(min([soc] + [s["arrivalSoc"] for s in next_stops]), 2))
                candidate["roadLegs"] = []
                if include_timeline:
                    candidate["expectedArrivalAt"] = next_legs[-1]["expectedArrivalAt"]
                for segment in next_legs:
                    road_leg = {k: segment[k] for k in ("distanceKm", "durationMinutes", "energyKwh", "energyEstimateKwh", "arrivalSoc")}
                    if include_timeline:
                        road_leg.update(expectedDepartureAt=segment["expectedDepartureAt"],
                                        expectedArrivalAt=segment["expectedArrivalAt"])
                    if models is not None:
                        road_leg.update(start=segment["geometry"][0], end=segment["geometry"][-1],
                                        modelPrediction=segment.get("modelPrediction"))
                    raw = segment.get("providerDriveMinutes")
                    road_leg["routeSource"] = segment["source"]
                    road_leg["provenance"] = {
                        **routing_provenance(segment["source"]), **segment.get("provenance", {}),
                    }
                    road_leg["providerDriveMinutes"] = (
                        raw if (segment["source"] in ROAD_PROVIDERS or segment["source"] == FROZEN_OSRM)
                        and type(raw) in (int, float) and math.isfinite(raw) and raw >= 0 else None
                    )
                    if models is not None:
                        road_leg["provenance"]["etaBasis"] = "gnn_synthetic"
                    candidate["roadLegs"].append(road_leg)
                raw_minutes = [leg["providerDriveMinutes"] for leg in candidate["roadLegs"]]
                if None not in raw_minutes:
                    candidate["providerDriveMinutes"] = sum(raw_minutes)
                candidates.append(candidate)
                if station and models is None:
                    return  # Extending this successful branch adds a redundant stop.

    explore(origin, None, request.startingSoc, 0, None, [], [])
    if not candidates and models is not None:
        # No deterministic preview can masquerade as a model recommendation.
        return {
            "bestRoute": None, "alternatives": [], "routes": [], "paretoRoutes": [],
            "feasible": False, "reason": gap.get("detail", "No feasible model candidates"),
            "blockingGap": dict(gap, searchLimitReached=limited),
            "planningMode": request.planningMode, "routeSource": direct["source"],
            "prediction": {"basis": "gnn_lstm", "status": "no_feasible_candidates",
                           "syntheticLabels": True},
            "candidateSearch": {"limitReached": limited, "roadChecks": len(roads),
                                "expansions": expansions, "returned": 0,
                                "candidateLimit": MAX_MODEL_CANDIDATES,
                                "stationPoolLimit": MAX_GRAPH_STATIONS},
        }
    if not candidates:
        if limited:
            gap["searchLimitReached"] = True
            gap["detail"] += " The search limit was reached."
        preview = route_option(request, "Route preview", direct["geometry"], [], direct["distanceKm"],
                               direct["distanceKm"], direct["durationMinutes"], direct["source"])
        preview.update(feasible=False, finalSoc=None, minimumArrivalSoc=None,
                       totalChargingCost=None, totalWaitMinutes=None, totalTravelMinutes=None,
                       timeBasis="preview_drive_only", providerDriveMinutes=direct.get("providerDriveMinutes"))
        preview["explanation"]["summary"] = gap["detail"]
        candidates.append(preview)
    prediction = None
    if request.simulationInference is not None and evaluate_simulation is not None:
        candidates, prediction = evaluate_simulation(
            request, candidates, route_deadline=deadline, route_option=route_option,
            direct_distance=direct["distanceKm"],
        )
    if models is not None:
        before = {route["id"] for route in candidates}
        candidates, prediction = models.select_routes(candidates)
        prediction = dict(prediction, basis="gnn_lstm", outcomeModel="GNN", selectorModel="LSTM",
                          syntheticLabels=True)
        for route in candidates:
            route["prediction"] = prediction
        if len(candidates) != len(before) or {route["id"] for route in candidates} != before:
            raise ValueError("LSTM must return every feasible candidate exactly once")
    result = build_success_response(request, finalize_routes(candidates, request, model_order=models is not None), direct["distanceKm"], direct["source"])
    if models is not None:
        result["optimization"]["strategy"] = "gnn-lstm"
        result["candidateSearch"] = {"limitReached": limited, "roadChecks": len(roads),
                                     "expansions": expansions, "returned": len(candidates),
                                     "candidateLimit": MAX_MODEL_CANDIDATES,
                                     "stationPoolLimit": MAX_GRAPH_STATIONS}
    if prediction is not None:
        result["prediction"] = prediction
    if not result["feasible"]:
        result.update(reason=gap["detail"], blockingGap=gap)
    return result
