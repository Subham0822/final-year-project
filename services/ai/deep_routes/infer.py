"""Run the frozen two-stage research model on the audited corridor.

Example: python3 -m services.ai.deep_routes.infer --hour 18 --rain --soc 80
This is offline research inference, not live weather or charger availability.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import torch

from .data import EDGE_FIELDS, ROUTE_FIELDS, edge_features, graph, paths, route_observation, safe_path
from .explain import explain
from .models import EdgeGNN, RouteGRU, RouteLSTM


def load_models(directory: Path):
    edge_artifact = torch.load(directory / "candidate-gnn.pt", map_location="cpu", weights_only=True)
    selected = json.loads((directory / "selection.json").read_text())["selectedOnValidation"]
    if selected not in {"lstm", "gru"}:
        raise ValueError("Unexpected route selector")
    route_artifact = torch.load(directory / f"selector-{selected}.pt", map_location="cpu", weights_only=True)
    if (not edge_artifact.get("synthetic_labels") or not route_artifact.get("synthetic_labels")
            or tuple(edge_artifact["edge_fields"]) != EDGE_FIELDS
            or tuple(route_artifact["route_fields"]) != ROUTE_FIELDS):
        raise ValueError("Unexpected deep-route research artifact")
    gnn = EdgeGNN(len(EDGE_FIELDS))
    gnn.load_state_dict(edge_artifact["state_dict"])
    gnn.eval()
    lstm = (RouteLSTM if selected == "lstm" else RouteGRU)(len(ROUTE_FIELDS))
    lstm.load_state_dict(route_artifact["state_dict"])
    lstm.eval()
    return gnn, lstm, selected


def recommend(directory: Path, *, hour: int, rain: bool, ambient_c: float,
              wind_kmh: float, starting_soc: float, time_weight: float,
              wait_weight: float, cost_weight: float):
    if not (0 <= hour <= 23 and 0 <= starting_soc <= 100 and -10 <= ambient_c <= 55
            and 0 <= wind_kmh <= 120 and min(time_weight, wait_weight, cost_weight) >= 0
            and time_weight + wait_weight + cost_weight > 0):
        raise ValueError("Inputs outside research model limits")
    torch.set_num_threads(2)
    edges, adjacency, equipment, _ = graph()
    gnn, lstm, selected_model = load_models(directory)
    weights = np.asarray([time_weight, wait_weight, cost_weight], dtype=np.float32)
    weights /= weights.sum()
    context = {"hour": hour, "weekend": False, "rain": rain,
               "ambient_c": ambient_c, "wind_kmh": wind_kmh,
               "payload_kg": 150, "traffic": 1, "starting_soc": starting_soc,
               "preferences": weights}
    with torch.no_grad():
        outcomes = (gnn(torch.tensor(edge_features(edges, equipment, context))[None], adjacency)
                    .clamp(min=0)[0] * torch.tensor([180.0, 35.0])).numpy()
    candidates = []
    for path in paths(edges):
        for target_soc in (0.65, 0.80, 0.95):
            stops = safe_path(path, edges, outcomes[:, 1], equipment, starting_soc,
                              target_soc=target_soc)
            if stops is None:
                continue
            features, _, _ = route_observation(path, edges, equipment, context, outcomes,
                                               outcomes, 0, target_soc)
            candidates.append((path, target_soc, features, stops))
    if not candidates:
        return {"bestRoute": None, "routes": [], "reason": "No candidate meets the modeled battery reserve"}
    max_steps = max(len(item[2]) for item in candidates)
    array = np.zeros((1, len(candidates), max_steps, len(ROUTE_FIELDS)), dtype=np.float32)
    lengths = []
    for index, (_, _, features, _) in enumerate(candidates):
        array[0, index, :len(features)] = features
        lengths.append(len(features))
    with torch.no_grad():
        scores = lstm(torch.tensor(array), torch.tensor([lengths]),
                      torch.tensor(weights[None])).flatten().tolist()
    results = []
    for index, (path, target_soc, features, stops) in enumerate(candidates):
        waypoints = [edges[i].start for i in path] + [edges[path[-1]].end]
        via = "Balugaon" if "bee-bpcl-balugaon" in waypoints else "coastal bypass"
        charging_steps = [step for step in features if step[10] > 0.5]
        modeled_wait = sum(float(step[8]) * 90 for step in charging_steps)
        modeled_cost = sum(float(step[9]) * 30 * float(step[11]) * 75 for step in charging_steps)
        charging_minutes = sum(float(step[12]) * 120 for step in charging_steps)
        results.append({"id": f"reference-path-{index + 1}",
                        "label": f"Via {via} · charge to {int(target_soc * 100)}%",
                        "waypoints": waypoints,
                        "distanceKm": round(sum(edges[i].distance_km for i in path), 2),
                        "predictedDriveMinutes": round(sum(float(outcomes[i, 0]) for i in path), 1),
                        "predictedEnergyKwh": round(sum(float(outcomes[i, 1]) for i in path), 2),
                        "modeledWaitMinutes": round(modeled_wait, 1),
                        "modeledChargingCostInr": round(modeled_cost, 2),
                        "modeledTotalMinutes": round(sum(float(outcomes[i, 0]) for i in path) + modeled_wait + charging_minutes, 1),
                        "waitCostBasis": "synthetic_assumptions",
                        "chargeTargetSoc": int(target_soc * 100),
                        "chargingStops": [{"id": node, "modeledChargeKwh": round(added, 2)}
                                          for node, added, _, _, _ in stops],
                        "selectorScore": round(scores[index], 5), "feasible": True})
    results.sort(key=lambda row: row["selectorScore"])
    return {"bestRoute": results[0], "routes": results, "explanation": explain(results),
            "model": f"edge GNN + route {selected_model.upper()}", "evidence": "synthetic_training_only",
            "inputWeather": {"source": "explicit research input", "rain": rain,
                             "ambientC": ambient_c, "windKmh": wind_kmh},
            "note": "Frozen corridor only; wait and price preferences were learned from synthetic outcomes."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, default=Path("reports/deep-routes-v1"))
    parser.add_argument("--hour", type=int, required=True)
    parser.add_argument("--rain", action="store_true")
    parser.add_argument("--ambient-c", type=float, default=30)
    parser.add_argument("--wind-kmh", type=float, default=10)
    parser.add_argument("--soc", type=float, default=80)
    parser.add_argument("--time-weight", type=float, default=0.5)
    parser.add_argument("--wait-weight", type=float, default=0.2)
    parser.add_argument("--cost-weight", type=float, default=0.3)
    args = parser.parse_args()
    print(json.dumps(recommend(args.model_dir, hour=args.hour, rain=args.rain,
                               ambient_c=args.ambient_c, wind_kmh=args.wind_kmh,
                               starting_soc=args.soc, time_weight=args.time_weight,
                               wait_weight=args.wait_weight, cost_weight=args.cost_weight), indent=2))


if __name__ == "__main__":
    main()
