"""Model-only predictions for supplied road graphs and planner-approved candidates.

No corridor lookup, synthetic outcome generator, safety planner, or ranking
fallback runs here. Distances and raw provider ETAs are model input features.
"""
from __future__ import annotations

import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch

from .data import Edge, ROUTE_FIELDS
from .models import ResidualEdgeGNN, RouteLSTMv2
from .multi_data import EDGE_FIELDS, ROOT, edge_features

ARTIFACTS = ROOT / "reports/deep-routes-multi-v1"
MAX_SEGMENTS = 512
MAX_CANDIDATES = 64
MAX_STEPS = 64


class ModelUnavailableError(RuntimeError):
    """Required trained GNN/LSTM cannot be used; caller must fail explicitly."""


class ModelInputError(ValueError):
    """Missing or invalid input; caller must not substitute a legacy prediction."""


def _number(row, field, low=0, high=None):
    value = row.get(field)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ModelInputError(f"{field} must be a finite number")
    value = float(value)
    if not math.isfinite(value) or value < low or (high is not None and value > high):
        raise ModelInputError(f"{field} outside [{low}, {high if high is not None else 'infinity'}]")
    return value


def _weather(hour, weekend, rain, ambient_c, wind_kmh, payload_kg):
    if isinstance(hour, bool) or not isinstance(hour, int) or not 0 <= hour <= 23:
        raise ModelInputError("hour must be an integer from 0 to 23 (departure local hour)")
    if not isinstance(weekend, bool) or not isinstance(rain, bool):
        raise ModelInputError("weekend and rain must be booleans")
    values = dict(ambient_c=ambient_c, wind_kmh=wind_kmh, payload_kg=payload_kg)
    _number(values, "ambient_c", -60, 65)
    _number(values, "wind_kmh", 0, 300)
    _number(values, "payload_kg", 0, 2000)
    return dict(hour=hour, weekend=weekend, rain=rain, **values)


@lru_cache(maxsize=2)
def load_models(directory: Path = ARTIFACTS):
    """Load pinned trained LSTM, never a GRU or an untrained default model."""
    try:
        directory = Path(directory)
        manifest = json.loads((directory / "runtime-manifest.json").read_text())
        if manifest["selector"] != "lstm" or manifest["labelSource"] != "synthetic_simulation":
            raise ValueError("Unsupported model release")
        for name in ("candidate-gnn.pt", "selector-lstm.pt"):
            if hashlib.sha256((directory / name).read_bytes()).hexdigest() != manifest["sha256"][name]:
                raise ValueError(f"Artifact checksum mismatch: {name}")
        edge = torch.load(directory / "candidate-gnn.pt", map_location="cpu", weights_only=True)
        route = torch.load(directory / "selector-lstm.pt", map_location="cpu", weights_only=True)
        if (tuple(edge["edge_fields"]) != EDGE_FIELDS or tuple(route["route_fields"]) != ROUTE_FIELDS
                or edge.get("synthetic_labels") is not True or route.get("synthetic_labels") is not True):
            raise ValueError("Model feature schema mismatch")
        gnn, lstm = ResidualEdgeGNN(len(EDGE_FIELDS)), RouteLSTMv2(len(ROUTE_FIELDS))
        gnn.load_state_dict(edge["state_dict"], strict=True)
        lstm.load_state_dict(route["state_dict"], strict=True)
        gnn.eval()
        lstm.eval()
        return gnn, lstm
    except Exception as error:
        raise ModelUnavailableError(f"Trained GNN+LSTM release unavailable: {error}") from error


def predict_segments(segments: list[dict], *, hour: int, weekend: bool, rain: bool,
                     ambient_c: float, wind_kmh: float, payload_kg: float = 150,
                     artifact_dir: Path = ARTIFACTS) -> list[dict]:
    """Predict one minutes/kWh pair per directed edge in an arbitrary road graph.

    Every segment: id, start, end, distanceKm, providerMinutes, ports, powerKw.
    start/end are caller-owned stable node IDs, NOT coordinates or corridor IDs.
    Ports/power describe the end node (zero explicitly means no equipment).
    """
    context = _weather(hour, weekend, rain, ambient_c, wind_kmh, payload_kg)
    if not isinstance(segments, list) or not 1 <= len(segments) <= MAX_SEGMENTS:
        raise ModelInputError(f"Supply 1..{MAX_SEGMENTS} road segments")
    edges, equipment, ids = [], {}, set()
    for segment in segments:
        for field in ("id", "start", "end"):
            if not isinstance(segment.get(field), str) or not segment[field]:
                raise ModelInputError(f"Segment {field} must be a nonempty string")
        if segment["id"] in ids:
            raise ModelInputError("Segment IDs must be unique")
        ids.add(segment["id"])
        distance = _number(segment, "distanceKm", 0.001, 2000)
        duration = _number(segment, "providerMinutes", 0.001, 3000)
        ports = _number(segment, "ports", 0, 1000)
        power = _number(segment, "powerKw", 0, 2000)
        if ports != int(ports):
            raise ModelInputError("ports must be an integer")
        previous = equipment.get(segment["end"])
        if previous is not None and previous != (ports, power):
            raise ModelInputError("Conflicting equipment for the same end node")
        equipment[segment["end"]] = (ports, power)
        edges.append(Edge(segment["start"], segment["end"], distance, duration))
    adjacency = np.zeros((len(edges), len(edges)), dtype=np.float32)
    for index, edge in enumerate(edges):
        incoming = [i for i, previous in enumerate(edges)
                    if previous.end == edge.start and previous.start != edge.end]
        if incoming:
            adjacency[index, incoming] = 1 / len(incoming)
    features = edge_features(SimpleNamespace(edges=edges, equipment=equipment), context)
    gnn, _ = load_models(artifact_dir)
    with torch.inference_mode():
        values = (gnn(torch.from_numpy(features)[None], torch.from_numpy(adjacency))[0]
                  * torch.tensor([180., 35.])).numpy()
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ModelUnavailableError("GNN returned invalid road predictions")
    return [dict(id=segment["id"], predictedDriveMinutes=float(value[0]),
                 predictedEnergyKwh=float(value[1]), predictionSource="trained_gnn",
                 evidence="synthetic_training_only")
            for segment, value in zip(segments, values, strict=True)]


def rank_candidates(candidates: list[dict], *, hour: int, rain: bool,
                    time_weight: float, wait_weight: float, cost_weight: float,
                    artifact_dir: Path = ARTIFACTS) -> dict:
    """LSTM-only ascending scores. Planner retains all safety responsibility.

    Candidate: id, feasible (strict bool), segments. Each ordered segment has
    predictedDriveMinutes, predictedEnergyKwh, distanceKm, ports, powerKw,
    waitMinutes, pricePerKwh, chargeKwh, chargeMinutes, chargeTargetSoc (0..1).
    Charge/queue/tariff features are supplied by planner, never fabricated here.
    Feasible=False candidates are excluded; no candidate => explicit no-winner.
    """
    _weather(hour, False, rain, 20, 0, 150)
    preferences = dict(time=time_weight, wait=wait_weight, cost=cost_weight)
    weights = np.asarray([_number(preferences, key) for key in ("time", "wait", "cost")], dtype=np.float64)
    if not math.isfinite(float(weights.sum())) or weights.sum() <= 0:
        raise ModelInputError("Preference weights must have a positive finite sum")
    weights = (weights / weights.sum()).astype(np.float32)
    if not isinstance(candidates, list) or len(candidates) > MAX_CANDIDATES:
        raise ModelInputError(f"Supply at most {MAX_CANDIDATES} candidates")
    ids, rows, lengths, accepted = set(), [], [], []
    angle = 2 * math.pi * hour / 24
    for candidate in candidates:
        identifier = candidate.get("id")
        if not isinstance(identifier, str) or not identifier or identifier in ids:
            raise ModelInputError("Candidate IDs must be nonempty and unique")
        ids.add(identifier)
        if type(candidate.get("feasible")) is not bool:
            raise ModelInputError("Planner must explicitly supply candidate feasible boolean")
        if not candidate["feasible"]:
            continue
        segments = candidate.get("segments")
        if not isinstance(segments, list) or not 1 <= len(segments) <= MAX_STEPS:
            raise ModelInputError(f"Candidate needs 1..{MAX_STEPS} ordered segments")
        steps = []
        for segment in segments:
            minutes = _number(segment, "predictedDriveMinutes", 0.000001)
            energy = _number(segment, "predictedEnergyKwh", 0.000001)
            distance = _number(segment, "distanceKm", 0.001, 2000)
            ports, power = _number(segment, "ports", 0, 1000), _number(segment, "powerKw", 0, 2000)
            wait, price = _number(segment, "waitMinutes"), _number(segment, "pricePerKwh")
            charge, charging = _number(segment, "chargeKwh"), _number(segment, "chargeMinutes")
            target = _number(segment, "chargeTargetSoc", 0, 1)
            if charge > 0 and (ports <= 0 or power <= 0 or charging <= 0):
                raise ModelInputError("Charging segment needs ports, power and charging minutes")
            steps.append([minutes / 180, energy / 35, distance / 200, ports / 16, power / 250,
                          math.sin(angle), math.cos(angle), float(rain), wait / 90, price / 30,
                          float(charge > 0), charge / 75, charging / 120, target])
        rows.append(steps)
        lengths.append(len(steps))
        accepted.append(identifier)
    # Even an empty pool must not hide a missing release.
    _, lstm = load_models(artifact_dir)
    if not accepted:
        return dict(bestRouteId=None, rankedCandidates=[], model="trained_gnn+lstm",
                    evidence="synthetic_training_only", reason="No planner-approved feasible candidates")
    batch = np.zeros((1, len(rows), max(lengths), len(ROUTE_FIELDS)), dtype=np.float32)
    for index, steps in enumerate(rows):
        batch[0, index, :len(steps)] = steps
    if not np.isfinite(batch).all():
        raise ModelInputError("Route features overflow float32")
    with torch.inference_mode():
        scores = lstm(torch.from_numpy(batch), torch.tensor([lengths]),
                      torch.from_numpy(weights[None])).flatten().tolist()
    if not all(math.isfinite(score) for score in scores):
        raise ModelUnavailableError("LSTM returned invalid selector scores")
    ranked = sorted([dict(id=identifier, selectorScore=score) for identifier, score in
                     zip(accepted, scores, strict=True)], key=lambda row: row["selectorScore"])
    return dict(bestRouteId=ranked[0]["id"], rankedCandidates=ranked,
                model="trained_gnn+lstm", evidence="synthetic_training_only")
