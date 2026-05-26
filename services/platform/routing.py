from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Callable

from .domain import average_speed, clamp, heuristic_segment, parse_datetime, road_distance_km, route_segment
from .models import TripRequest

FALLBACK_EXPLANATION = (
    "Generated using fallback routing because complete charging coverage was unavailable."
)
MAX_FALLBACK_STOPS = 18
MAX_FIRST_LEG_CANDIDATES = 10
MAX_SECOND_LEG_CANDIDATES = 8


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
    drive_energy_kwh = route["totalDistanceKm"] / request.vehicle.efficiencyKmPerKwh
    charge_energy_kwh = sum(stop["chargedEnergyKwh"] for stop in route["stops"])
    battery_usage_kwh = round(max(drive_energy_kwh, charge_energy_kwh or drive_energy_kwh), 2)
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
    for index, route in enumerate(routes):
        route["routeCategory"] = "recommended" if index == 0 else "fastest" if index == 1 else "cheapest" if index == 2 else None
        route["routeVariant"] = route_variant(route["stops"])
        route["weightedScore"] = route["score"]
        route["objectives"] = route_objectives(route, request)
        route["availabilityProbability"] = round(
            sum(stop["forecast"]["availabilityRatio"] for stop in route["stops"]) / len(route["stops"]),
            2,
        ) if route["stops"] else 0.92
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
        dominance_count = len([candidate for candidate in routes if candidate["id"] != route["id"] and dominates(candidate["objectives"], route["objectives"])])
        route["dominanceCount"] = dominance_count
        route["isParetoOptimal"] = dominance_count == 0
        route["paretoRank"] = dominance_count + 1
    return routes


def live_snapshot(routes: list[dict[str, Any]]) -> dict[str, Any]:
    stops = [stop for route in routes for stop in route["stops"]]
    if not stops:
        return {
            "refreshedAt": datetime.now(UTC).isoformat(),
            "trafficLevel": "light",
            "trafficMultiplier": 1,
            "averageAvailabilityRatio": 0.92,
            "averagePredictedPricePerKwh": 0,
            "monitoredStations": 0,
        }
    average_availability = sum(stop["forecast"]["availabilityRatio"] for stop in stops) / len(stops)
    average_price = sum(stop["forecast"]["predictedPricePerKwh"] for stop in stops) / len(stops)
    return {
        "refreshedAt": datetime.now(UTC).isoformat(),
        "trafficLevel": "heavy" if average_availability < 0.45 else "moderate" if average_availability < 0.7 else "light",
        "trafficMultiplier": round(1 + (1 - average_availability) * 0.5, 2),
        "averageAvailabilityRatio": round(average_availability, 2),
        "averagePredictedPricePerKwh": round(average_price, 2),
        "monitoredStations": len(stops),
    }


def build_stop(
    request: TripRequest,
    station: dict[str, Any],
    current_soc: float,
    segment_distance_km: float,
    next_leg_distance_km: float,
    forecast: dict[str, Any],
) -> dict[str, Any] | None:
    full_range = full_range_km(request)
    arrival_soc = round(current_soc - (segment_distance_km / full_range) * 100, 2)
    if arrival_soc <= request.reserveSoc:
        return None

    if station["connectorType"] != request.vehicle.connectorType or forecast["availablePorts"] <= 0:
        return None

    required_departure_soc = clamp(
        request.reserveSoc + (next_leg_distance_km / full_range) * 100 + 12,
        request.reserveSoc + 8,
        92,
    )
    charged_energy = max(0, (required_departure_soc - arrival_soc) / 100 * request.vehicle.batteryCapacityKwh)
    charging_power = min(request.vehicle.maxChargingPowerKw, station["maxPowerKw"])
    charging_minutes = round((charged_energy / charging_power) * 60 * 1.12) if charged_energy > 0 else 0
    charging_cost = round(charged_energy * forecast["predictedPricePerKwh"], 2)

    return {
        "station": station,
        "arrivalSoc": arrival_soc,
        "departureSoc": round(required_departure_soc, 2),
        "chargedEnergyKwh": round(charged_energy, 2),
        "chargingMinutes": charging_minutes,
        "chargingCost": charging_cost,
        "waitMinutes": forecast["predictedWaitMinutes"],
        "forecast": forecast,
    }


def default_forecast(station: dict[str, Any]) -> dict[str, Any]:
    ports = int(station.get("totalPorts", 4) or 4)
    reliability = float(station.get("reliabilityScore", 0.8))
    base_price = float(station.get("basePricePerKwh", 20))
    return {
        "stationId": station["id"],
        "availablePorts": max(1, ports // 2),
        "availabilityRatio": round(clamp(reliability, 0.55, 0.95), 2),
        "predictedWaitMinutes": 12,
        "currentPricePerKwh": base_price,
        "predictedPricePerKwh": round(base_price * float(station.get("priceSensitivity", 1)), 2),
        "trafficMultiplier": 1.0,
        "timestamp": datetime.now(UTC).isoformat(),
        "confidence": 0.7,
        "demandIndex": 0.5,
    }


def resolve_stop_forecast(
    station: dict[str, Any],
    offset_minutes: float,
    forecast_resolver: Callable[[str, float], dict[str, Any] | None],
) -> dict[str, Any]:
    forecast = forecast_resolver(station["id"], offset_minutes)
    if forecast and forecast.get("availablePorts", 0) > 0:
        return forecast
    return default_forecast(station)


def limit_corridor_stations(
    origin: dict[str, float],
    destination: dict[str, float],
    stations: list[dict[str, Any]],
    *,
    connector_type: str,
    max_range_km: float,
    limit: int,
    min_progress: float = 0.0,
) -> list[dict[str, Any]]:
    eligible = [
        station
        for station in stations
        if station.get("connectorType") == connector_type
        and road_distance_km(origin, station["coordinates"]) <= max_range_km
        and path_progress(origin, destination, station["coordinates"]) >= min_progress
    ]
    eligible.sort(
        key=lambda station: (
            path_progress(origin, destination, station["coordinates"]),
            road_distance_km(origin, station["coordinates"]),
        )
    )
    return eligible[:limit]


def path_progress(origin: dict[str, float], destination: dict[str, float], point: dict[str, float]) -> float:
    """Fraction of straight-line origin→destination at which point lies (0–1)."""
    dlat = destination["lat"] - origin["lat"]
    dlng = destination["lng"] - origin["lng"]
    length_sq = dlat * dlat + dlng * dlng
    if length_sq < 1e-12:
        return 1.0
    return clamp(
        ((point["lat"] - origin["lat"]) * dlat + (point["lng"] - origin["lng"]) * dlng) / length_sq,
        0.0,
        1.0,
    )


def straight_line_geometry(waypoints: list[dict[str, float]], segments_per_leg: int = 10) -> list[dict[str, float]]:
    if not waypoints:
        return []
    if len(waypoints) == 1:
        return [waypoints[0]]

    geometry: list[dict[str, float]] = []
    for start, end in zip(waypoints, waypoints[1:]):
        for step in range(segments_per_leg):
            if step == 0 and geometry:
                continue
            ratio = step / segments_per_leg
            geometry.append(
                {
                    "lat": round(start["lat"] + (end["lat"] - start["lat"]) * ratio, 6),
                    "lng": round(start["lng"] + (end["lng"] - start["lng"]) * ratio, 6),
                }
            )
    geometry.append(waypoints[-1])
    return geometry


def pick_fallback_station(
    origin: dict[str, float],
    current: dict[str, float],
    destination: dict[str, float],
    stations: list[dict[str, Any]],
    used_ids: set[str],
    usable_km: float,
    connector_type: str,
    min_progress: float,
) -> dict[str, Any] | None:
    compatible = [
        station
        for station in stations
        if station["id"] not in used_ids
        and station.get("connectorType") == connector_type
    ]
    if not compatible:
        return None

    def within_range(limit_km: float) -> list[dict[str, Any]]:
        return [
            station
            for station in compatible
            if road_distance_km(current, station["coordinates"]) <= limit_km
        ]

    reachable = within_range(usable_km) or within_range(usable_km * 1.08)
    if not reachable:
        return None

    current_to_dest = road_distance_km(current, destination)
    closer = [
        station
        for station in reachable
        if road_distance_km(station["coordinates"], destination) < current_to_dest - 1
    ]
    if closer:
        return min(closer, key=lambda station: road_distance_km(station["coordinates"], destination))

    # No strictly closer hop within range — pick best reachable bridge toward destination.
    return min(reachable, key=lambda station: road_distance_km(station["coordinates"], destination))


def generate_fallback_route(
    request: TripRequest,
    origin: dict[str, float],
    destination: dict[str, float],
    stations: list[dict[str, Any]],
    direct_distance_km: float,
    direct_drive_minutes: float,
    departure_hour: int,
    forecast_resolver: Callable[[str, float], dict[str, Any] | None],
) -> dict[str, Any]:
    connector_type = request.vehicle.connectorType
    current = origin
    current_soc = request.startingSoc
    used_ids: set[str] = set()
    stops: list[dict[str, Any]] = []
    waypoints: list[dict[str, float]] = [origin]
    elapsed_minutes = 0.0
    total_drive_minutes = 0.0
    total_distance_km = 0.0
    current_progress = 0.0

    while road_distance_km(current, destination) > usable_range_km(request, current_soc - request.reserveSoc):
        if len(stops) >= MAX_FALLBACK_STOPS:
            break

        usable_km = usable_range_km(request, current_soc - request.reserveSoc)
        station = pick_fallback_station(
            origin,
            current,
            destination,
            stations,
            used_ids,
            usable_km,
            connector_type,
            current_progress,
        )
        if not station:
            break

        leg_km = road_distance_km(current, station["coordinates"])
        remaining_km = road_distance_km(station["coordinates"], destination)
        leg_minutes = round((leg_km / average_speed(departure_hour)) * 60, 2)
        forecast = resolve_stop_forecast(station, elapsed_minutes + leg_minutes, forecast_resolver)
        stop = build_stop(request, station, current_soc, leg_km, remaining_km, forecast)
        if not stop:
            used_ids.add(station["id"])
            continue

        stops.append(stop)
        used_ids.add(station["id"])
        current = station["coordinates"]
        current_soc = stop["departureSoc"]
        waypoints.append(current)
        current_progress = path_progress(origin, destination, current)
        elapsed_minutes += leg_minutes + stop["chargingMinutes"] + stop["waitMinutes"]
        total_drive_minutes += leg_minutes
        total_distance_km += leg_km

    final_leg_km = road_distance_km(current, destination)
    final_leg_minutes = round((final_leg_km / average_speed(departure_hour)) * 60, 2)
    total_drive_minutes += final_leg_minutes
    total_distance_km += final_leg_km
    waypoints.append(destination)

    geometry = straight_line_geometry(waypoints)
    label = "Fallback Direct Route" if not stops else "Fallback Multi-Stop Route"
    route = route_option(
        request,
        label,
        geometry,
        stops,
        direct_distance_km,
        total_distance_km,
        total_drive_minutes,
        "heuristic",
    )
    route["fallback"] = True
    route["explanation"]["summary"] = FALLBACK_EXPLANATION
    return route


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
        "feasible": True,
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
    return response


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


def recommend_route(
    request: TripRequest,
    stations: list[dict[str, Any]],
    forecast_resolver: Callable[[str, float], dict[str, Any] | None],
) -> dict[str, Any]:
    departure_time = parse_datetime(request.departureTime)
    departure_hour = departure_time.hour
    origin = request.origin.model_dump()
    destination = request.destination.model_dump()
    direct_segment = route_segment(origin, destination, departure_hour)
    direct_distance_km = direct_segment["distanceKm"]
    direct_drive_minutes = direct_segment["durationMinutes"]
    initial_usable_range = usable_range_km(request, request.startingSoc - request.reserveSoc)
    candidates: list[dict[str, Any]] = []

    if initial_usable_range >= direct_distance_km:
        candidates.append(
            route_option(
                request,
                "Direct Route",
                direct_segment["geometry"],
                [],
                direct_distance_km,
                direct_distance_km,
                direct_drive_minutes,
                direct_segment["source"],
            )
        )

    first_leg_stations = limit_corridor_stations(
        origin,
        destination,
        stations,
        connector_type=request.vehicle.connectorType,
        max_range_km=initial_usable_range,
        limit=MAX_FIRST_LEG_CANDIDATES,
    )

    for station in first_leg_stations:
        first_segment = heuristic_segment(origin, station["coordinates"], departure_hour)
        destination_segment = heuristic_segment(station["coordinates"], destination, departure_hour)
        first_leg_km = first_segment["distanceKm"]
        remaining_to_destination_km = destination_segment["distanceKm"]
        first_leg_minutes = first_segment["durationMinutes"]
        first_forecast = forecast_resolver(station["id"], first_leg_minutes)
        if not first_forecast:
            continue
        first_stop = build_stop(
            request,
            station,
            request.startingSoc,
            first_leg_km,
            remaining_to_destination_km,
            first_forecast,
        )
        if not first_stop:
            continue

        range_after_charge = usable_range_km(request, first_stop["departureSoc"] - request.reserveSoc)
        if range_after_charge >= remaining_to_destination_km:
            candidates.append(
                route_option(
                    request,
                    "One-Stop Smart Route",
                    [*first_segment["geometry"][:-1], *destination_segment["geometry"]],
                    [first_stop],
                    direct_distance_km,
                    first_leg_km + remaining_to_destination_km,
                    first_leg_minutes + destination_segment["durationMinutes"],
                    "osrm" if first_segment["source"] == "osrm" or destination_segment["source"] == "osrm" else "heuristic",
                )
            )

        station_progress = path_progress(origin, destination, station["coordinates"])
        second_leg_stations = limit_corridor_stations(
            station["coordinates"],
            destination,
            [next_station for next_station in stations if next_station["id"] != station["id"]],
            connector_type=request.vehicle.connectorType,
            max_range_km=range_after_charge,
            limit=MAX_SECOND_LEG_CANDIDATES,
            min_progress=station_progress,
        )

        for second_station in second_leg_stations:
            middle_segment = heuristic_segment(station["coordinates"], second_station["coordinates"], departure_hour)
            final_segment = heuristic_segment(second_station["coordinates"], destination, departure_hour)
            to_second_km = middle_segment["distanceKm"]
            second_arrival_offset = first_leg_minutes + first_stop["waitMinutes"] + first_stop["chargingMinutes"] + middle_segment["durationMinutes"]
            second_forecast = forecast_resolver(second_station["id"], second_arrival_offset)
            if not second_forecast:
                continue
            second_stop = build_stop(
                request,
                second_station,
                first_stop["departureSoc"],
                to_second_km,
                final_segment["distanceKm"],
                second_forecast,
            )
            if not second_stop:
                continue

            final_leg_km = final_segment["distanceKm"]
            if usable_range_km(request, second_stop["departureSoc"] - request.reserveSoc) < final_leg_km:
                continue

            candidates.append(
                route_option(
                    request,
                    "Two-Stop Resilient Route",
                    [*first_segment["geometry"][:-1], *middle_segment["geometry"][:-1], *final_segment["geometry"]],
                    [first_stop, second_stop],
                    direct_distance_km,
                    first_leg_km + to_second_km + final_leg_km,
                    first_leg_minutes + middle_segment["durationMinutes"] + final_segment["durationMinutes"],
                    "osrm"
                    if first_segment["source"] == "osrm" or middle_segment["source"] == "osrm" or final_segment["source"] == "osrm"
                    else "heuristic",
                )
            )

    unique_candidates = sorted({candidate["id"]: candidate for candidate in candidates}.values(), key=lambda item: item["score"], reverse=True)
    if not unique_candidates:
        fallback_route = generate_fallback_route(
            request,
            origin,
            destination,
            stations,
            direct_distance_km,
            direct_drive_minutes,
            departure_hour,
            forecast_resolver,
        )
        final_candidates = finalize_routes([fallback_route], request)
        final_candidates[0]["fallback"] = True
        final_candidates[0]["explanation"]["summary"] = FALLBACK_EXPLANATION
        return build_success_response(
            request,
            final_candidates,
            direct_distance_km,
            direct_segment["source"],
            fallback=True,
            reason=FALLBACK_EXPLANATION,
        )

    final_candidates = finalize_routes(unique_candidates, request)
    return build_success_response(
        request,
        final_candidates,
        direct_distance_km,
        direct_segment["source"],
    )
