"""Variable road graphs with public inputs and explicitly synthetic outcomes."""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from random import Random
from math import cos, pi, sin

import numpy as np
import torch

from .data import Edge, ROUTE_FIELDS, route_observation

ROOT = Path(__file__).resolve().parents[3]
ROAD_FILE = ROOT / "data/multi-corridors-osrm-v1.json"
WEATHER_FILE = ROOT / "data/multi-corridors-weather-2025-v1.json.gz"
SEED = 20261211
EDGE_FIELDS = ("distance", "provider_minutes", "hour_sin", "hour_cos", "weekend",
               "rain", "temperature", "wind", "payload", "ports", "power", "provider_speed")
SPLITS = {
    "train": ("bengaluru-chennai", "bengaluru-coimbatore", "chennai-madurai",
              "kochi-bengaluru", "thiruvananthapuram-coimbatore"),
    "validation": ("bengaluru-mangaluru",),
    "test": ("chennai-coimbatore",),
}


@dataclass
class Corridor:
    id: str
    edges: list[Edge]
    adjacency: torch.Tensor
    equipment: dict[str, tuple[int, float]]
    paths: list[tuple[int, ...]]
    stops: dict[str, dict]
    origin: dict
    destination: dict
    weather: list[dict]


def load_corridors():
    roads = json.loads(ROAD_FILE.read_text())["corridors"]
    with gzip.open(WEATHER_FILE, "rt") as stream:
        weather = json.load(stream)["corridors"]
    result = {}
    for name, row in roads.items():
        if name not in weather or len(row["variants"]) != 2:
            raise ValueError(f"Incomplete inputs for {name}")
        edge_by_pair = {}
        for variant in row["variants"]:
            for leg in variant["legs"]:
                edge_by_pair[(leg["from"], leg["to"])] = Edge(
                    leg["from"], leg["to"], leg["distanceKm"], leg["providerMinutes"])
        edges = [edge_by_pair[key] for key in sorted(edge_by_pair)]
        indexes = {(edge.start, edge.end): index for index, edge in enumerate(edges)}
        paths = [tuple(indexes[(leg["from"], leg["to"])] for leg in variant["legs"])
                 for variant in row["variants"]]
        adjacency = np.zeros((len(edges), len(edges)), dtype=np.float32)
        for destination, edge in enumerate(edges):
            incoming = [index for index, previous in enumerate(edges)
                        if previous.end == edge.start and previous.start != edge.end]
            if incoming:
                adjacency[destination, incoming] = 1 / len(incoming)
        stops = {stop["id"]: stop for stop in row["stations"]}
        equipment = {"origin": (0, 0), "destination": (0, 0)}
        equipment.update({node: (item["ports"], item["powerKw"]) for node, item in stops.items()})
        points = weather[name]
        times = points[0]["hourly"]["time"]
        if any(point["hourly"]["time"] != times for point in points):
            raise ValueError(f"Weather times differ for {name}")
        records = []
        for index, timestamp in enumerate(times):
            values = [tuple(point["hourly"][field][index] for field in
                            ("temperature_2m", "rain", "wind_speed_10m")) for point in points]
            if any(value is None for group in values for value in group):
                continue
            when = datetime.fromisoformat(timestamp)
            records.append({"timestamp": timestamp, "month": when.month, "hour": when.hour,
                            "weekend": when.weekday() >= 5,
                            "ambient_c": sum(value[0] for value in values) / len(values),
                            "rain": any(value[1] > 0.1 for value in values),
                            "wind_kmh": sum(value[2] for value in values) / len(values)})
        result[name] = Corridor(name, edges, torch.from_numpy(adjacency), equipment, paths,
                                stops, row["origin"], row["destination"], records)
    if set().union(*map(set, SPLITS.values())) != set(result):
        raise ValueError("The train/validation/test split does not match frozen corridors")
    return result


def context_for(corridor: Corridor, seed: int, split: str):
    rng = Random(seed)
    months = range(1, 9) if split == "train" else range(9, 11) if split == "validation" else range(11, 13)
    weather = [item for item in corridor.weather if item["month"] in months]
    if len(weather) < 1000:
        raise ValueError(f"Insufficient weather in {split} for {corridor.id}")
    observed = weather[rng.randrange(len(weather))]
    preferences = np.asarray([rng.uniform(0.2, 1) for _ in range(3)], dtype=np.float32)
    return {"hour": observed["hour"], "weekend": observed["weekend"], "rain": observed["rain"],
            "ambient_c": observed["ambient_c"], "wind_kmh": observed["wind_kmh"],
            "weather_timestamp": observed["timestamp"], "payload_kg": rng.uniform(70, 330),
            "traffic": rng.uniform(0.90, 1.16), "starting_soc": rng.uniform(65, 100),
            "preferences": preferences}, rng


def edge_features(corridor: Corridor, context):
    hour = context["hour"]
    return np.asarray([[
        edge.distance_km / 200, edge.provider_minutes / 180,
        sin(2 * pi * hour / 24), cos(2 * pi * hour / 24),
        float(context["weekend"]), float(context["rain"]),
        (context["ambient_c"] - 20) / 20, context["wind_kmh"] / 60,
        context["payload_kg"] / 350, corridor.equipment[edge.end][0] / 16,
        corridor.equipment[edge.end][1] / 250,
        min(130, edge.distance_km * 60 / max(edge.provider_minutes, 1)) / 130,
    ] for edge in corridor.edges], dtype=np.float32)


def synthetic_outcomes(corridor: Corridor, context, rng: Random):
    """Simulation labels, never interpreted as recorded trip outcomes."""
    peak = max(0, sin(2 * pi * (context["hour"] - 7) / 24))
    result = []
    for edge in corridor.edges:
        provider_speed = edge.distance_km * 60 / max(edge.provider_minutes, 1)
        congestion = 0.08 + 0.12 * max(0, 1 - provider_speed / 90)
        minutes = edge.provider_minutes * context["traffic"] * (
            1 + congestion * peak + 0.09 * context["rain"] - 0.025 * context["weekend"])
        minutes *= rng.uniform(0.94, 1.06)
        speed = edge.distance_km * 60 / max(minutes, 1)
        kwh = edge.distance_km * 0.15 * (
            0.78 + 0.22 * (speed / 76) ** 2 + 0.00022 * context["payload_kg"]
            + 0.07 * context["rain"] + 0.015 * context["wind_kmh"] / 20
        ) + max(0.2, 0.25 + 0.09 * (context["ambient_c"] - 22)) * minutes / 60
        result.append((minutes, kwh * rng.uniform(0.94, 1.06)))
    return np.asarray(result, dtype=np.float32)


def sample(corridor: Corridor, seed: int, split: str):
    context, rng = context_for(corridor, seed, split)
    return context, edge_features(corridor, context), synthetic_outcomes(corridor, context, rng)


def candidate_rows(corridor: Corridor, context, predicted, actual, seed):
    specs = [(path, target) for path in corridor.paths for target in (0.65, 0.80, 0.95)]
    observations = [route_observation(path, corridor.edges, corridor.equipment,
                                      context, predicted, actual, seed, target, vehicle_charge_kw=200)
                    for path, target in specs]
    if any(item is None for item in observations):
        return None
    length = max(len(item[0]) for item in observations)
    sequences = np.zeros((len(specs), length, len(ROUTE_FIELDS)), dtype=np.float32)
    lengths = []
    for index, (features, _, _) in enumerate(observations):
        sequences[index, :len(features)] = features
        lengths.append(len(features))
    utilities = np.asarray([item[1] for item in observations], dtype=np.float32)
    return sequences, np.asarray(lengths, dtype=np.int64), context["preferences"] / context["preferences"].sum(), int(utilities.argmin()), utilities
