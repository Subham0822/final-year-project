"""Frozen public-road graph and explicitly synthetic outcome scenarios."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from random import Random
from urllib.parse import urlsplit

import numpy as np
import torch

from services.ai.simulation.dataset import References

ROOT = Path(__file__).resolve().parents[3]
SEED = 20261210
EDGE_FIELDS = ("distance_km", "provider_minutes", "hour_sin", "hour_cos", "weekend",
               "rain", "ambient_c", "wind_kmh", "payload_kg", "ports_at_destination", "power_kw_at_destination",
               "balugaon_detour", "direct_balugaon_bypass")
ROUTE_FIELDS = ("predicted_minutes", "predicted_kwh", "distance_km", "ports", "power_kw",
                "hour_sin", "hour_cos", "rain", "expected_wait", "expected_price",
                "stop_flag", "charge_kwh", "charge_minutes", "charge_target_soc")


@dataclass(frozen=True)
class Edge:
    start: str
    end: str
    distance_km: float
    provider_minutes: float


def graph():
    refs = References()
    edges = {}
    nodes = {}
    for route in refs.routes.values():
        coords = urlsplit(route["requestUrl"]).path.rsplit("/", 1)[-1].split(";")
        for waypoint, pair in zip(route["waypoints"], coords, strict=True):
            lng, lat = map(float, pair.split(","))
            nodes[waypoint["id"]] = (lat, lng)
        for leg in route["legs"]:
            key = (leg["from"], leg["to"])
            edges[key] = Edge(*key, leg["distanceMetres"] / 1000,
                              leg["rawDriveSeconds"] / 60)
    ordered = [edges[key] for key in sorted(edges)]
    adjacency = np.zeros((len(ordered), len(ordered)), dtype=np.float32)
    # A message flows from an incoming road leg to the next directed leg.
    for destination, current in enumerate(ordered):
        incoming = [index for index, previous in enumerate(ordered)
                    if previous.end == current.start and previous.start != current.end]
        if incoming:
            adjacency[destination, incoming] = 1 / len(incoming)
    corridor = json.loads((ROOT / "data/corridor.bengaluru-bhubaneswar.json").read_text())
    station_by_id = {item["id"]: item for item in corridor["stations"]}
    equipment = {}
    for node in nodes:
        ccs = [item for item in station_by_id.get(node, {}).get("equipment", [])
               if item["connectorType"] == "CCS2"]
        equipment[node] = (sum(item["sourceQuantity"] for item in ccs),
                           max((item["sourcePowerKw"] for item in ccs), default=0))
    return ordered, torch.from_numpy(adjacency), equipment, nodes


def paths(edges, start="bengaluru-centre", end="bhubaneswar-centre", max_paths=8):
    by_start = {}
    for index, edge in enumerate(edges):
        by_start.setdefault(edge.start, []).append(index)
    found = []

    def walk(node, visited, path):
        if node == end:
            found.append(tuple(path))
            return
        if len(found) >= max_paths or len(path) >= 20:
            return
        for index in by_start.get(node, []):
            following = edges[index].end
            if following not in visited:
                walk(following, visited | {following}, path + [index])

    walk(start, {start}, [])
    return sorted(found, key=lambda path: sum(edges[index].provider_minutes for index in path))


def weather_history():
    path = ROOT / "data/india-weather-openmeteo-2025.json"
    raw = json.loads(path.read_text())
    points = list(raw["points"].values())
    times = points[0]["hourly"]["time"]
    if any(point["hourly"]["time"] != times for point in points):
        raise ValueError("Weather time axes differ")
    records = []
    for index, timestamp in enumerate(times):
        readings = [(point["hourly"]["temperature_2m"][index],
                     point["hourly"]["rain"][index],
                     point["hourly"]["wind_speed_10m"][index]) for point in points]
        if any(value is None for triplet in readings for value in triplet):
            continue
        when = datetime.fromisoformat(timestamp)
        records.append({"timestamp": timestamp, "month": when.month, "hour": when.hour,
                        "weekend": when.weekday() >= 5,
                        "ambient_c": sum(item[0] for item in readings) / len(readings),
                        "rain": any(item[1] > 0.1 for item in readings),
                        "wind_kmh": sum(item[2] for item in readings) / len(readings)})
    return records


def sample_context(rng: Random, weather):
    observed = weather[rng.randrange(len(weather))]
    return {"hour": observed["hour"], "weekend": observed["weekend"],
            "rain": observed["rain"], "ambient_c": observed["ambient_c"],
            "wind_kmh": observed["wind_kmh"], "weather_timestamp": observed["timestamp"],
            "payload_kg": rng.uniform(70, 330), "traffic": rng.uniform(0.90, 1.16),
            "starting_soc": rng.uniform(65, 100),
            "preferences": np.asarray([rng.uniform(0.2, 1) for _ in range(3)], dtype=np.float32)}


def edge_features(edges, equipment, context):
    from math import cos, pi, sin
    hour = context["hour"]
    return np.asarray([[edge.distance_km / 200, edge.provider_minutes / 180,
                        sin(2 * pi * hour / 24), cos(2 * pi * hour / 24),
                        float(context["weekend"]), float(context["rain"]),
                        (context["ambient_c"] - 20) / 20, context["wind_kmh"] / 60,
                        context["payload_kg"] / 350,
                        equipment[edge.end][0] / 16, equipment[edge.end][1] / 250,
                        float("bee-bpcl-balugaon" in (edge.start, edge.end)),
                        float((edge.start, edge.end) in {("statiq-12217", "statiq-4164"),
                                                           ("statiq-4164", "statiq-12217")})]
                       for edge in edges], dtype=np.float32)


def edge_outcomes(edges, context, rng: Random):
    """Independent synthetic labels anchored to real OSRM distances/ETAs."""
    from math import sin, pi
    peak = max(0, sin(2 * pi * (context["hour"] - 7) / 24))
    result = []
    for edge in edges:
        minutes = edge.provider_minutes * context["traffic"] * (
            1 + 0.16 * peak + 0.11 * context["rain"] - 0.03 * context["weekend"])
        # These corridor-specific congestion effects are explicit synthetic
        # assumptions, never asserted as observed road conditions.
        if "bee-bpcl-balugaon" in (edge.start, edge.end):
            minutes *= 0.90 + 0.50 * peak
        elif (edge.start, edge.end) in {("statiq-12217", "statiq-4164"),
                                       ("statiq-4164", "statiq-12217")}:
            minutes *= 1.20 - 0.18 * peak
        minutes *= rng.uniform(0.94, 1.06)
        speed = edge.distance_km * 60 / max(minutes, 1)
        kwh = edge.distance_km * 0.15 * (
            0.78 + 0.22 * (speed / 76) ** 2 + 0.00022 * context["payload_kg"]
            + 0.07 * context["rain"] + 0.015 * context["wind_kmh"] / 20
        ) + max(0.2, 0.25 + 0.09 * (context["ambient_c"] - 22)) * minutes / 60
        kwh *= rng.uniform(0.94, 1.06)
        result.append((minutes, kwh))
    return np.asarray(result, dtype=np.float32)


def scenario(seed: int, edges, equipment, weather):
    rng = Random(seed)
    context = sample_context(rng, weather)
    return context, edge_features(edges, equipment, context), edge_outcomes(edges, context, rng)


def safe_path(path, edges, energy, equipment, starting_soc, capacity=75.0, reserve=0.15,
              target_soc=0.85):
    """Conservative greedy charging gate; output stop IDs or None."""
    remaining = capacity * starting_soc / 100
    stops = []
    for position, index in enumerate(path):
        need = max(float(energy[index]), edges[index].distance_km / 6.5) * 1.10
        if remaining - need < capacity * reserve:
            start = edges[index].start
            ports, power = equipment[start]
            if ports == 0 or power == 0:
                return None
            # Charge to the chosen planning target, then skip intermediate sites
            # while the reserve check remains satisfied.
            added = capacity * target_soc - remaining
            if added <= 0:
                return None
            remaining += added
            stops.append((start, added, power, ports, position))
        remaining -= need
        if remaining < capacity * reserve - 1e-6:
            return None
    return stops


def route_observation(path, edges, equipment, context, predicted, actual, scenario_seed,
                      target_soc=0.85, vehicle_charge_kw=60):
    """Point-in-time features and a separate synthetic realized utility target."""
    from math import cos, pi, sin
    stops = safe_path(path, edges, predicted[:, 1], equipment, context["starting_soc"],
                      target_soc=target_soc)
    if stops is None:
        return None
    stop_at = {position: (node, added, power, ports) for node, added, power, ports, position in stops}
    steps, actual_drive, actual_wait, actual_cost, charge_minutes = [], 0.0, 0.0, 0.0, 0.0
    for position, index in enumerate(path):
        edge = edges[index]
        station = stop_at.get(position)
        ports, power = equipment[edge.start] if station else equipment[edge.end]
        expected_wait = (12 + 18 * max(0, sin(2 * pi * (context["hour"] - 7) / 24))) / max(1, ports) if station else 0
        expected_price = 16 + 3 * max(0, sin(2 * pi * (context["hour"] - 7) / 24)) if station else 0
        steps.append([predicted[index, 0] / 180, predicted[index, 1] / 35,
                      edge.distance_km / 200, ports / 16, power / 250,
                      sin(2 * pi * context["hour"] / 24), cos(2 * pi * context["hour"] / 24),
                      float(context["rain"]), expected_wait / 90, expected_price / 30,
                      float(station is not None), station[1] / 75 if station else 0,
                      (station[1] / min(vehicle_charge_kw, station[2]) * 60 * 1.15) / 120 if station else 0,
                      target_soc])
        actual_drive += float(actual[index, 0])
        if station:
            _, added, station_power, _ = station
            # The same site in the same scenario receives the same unobserved
            # queue/tariff shock across competing candidate plans.
            site_seed = sum((i + 1) * ord(char) for i, char in enumerate(edge.start))
            site_rng = Random(scenario_seed + site_seed)
            charge_minutes += added / min(vehicle_charge_kw, station_power) * 60 * 1.15
            actual_wait += max(0, expected_wait * site_rng.uniform(0.35, 2.5) + site_rng.gauss(0, 7))
            actual_cost += added * (expected_price + site_rng.uniform(-4, 4))
    weight = context["preferences"] / context["preferences"].sum()
    utility = (weight[0] * (actual_drive + charge_minutes) / 300
               + weight[1] * actual_wait / 100
               + weight[2] * actual_cost / 500)
    return np.asarray(steps, dtype=np.float32), float(utility), stops
