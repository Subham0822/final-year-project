"""Serve the seven-corridor GNN + route-sequence research release."""

from __future__ import annotations

import argparse
import hashlib
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch

from .data import ROUTE_FIELDS, route_observation, safe_path
from .explain import explain
from .models import ResidualEdgeGNN, RouteGRUv2, RouteLSTMv2
from .multi_data import EDGE_FIELDS, ROAD_FILE, ROOT, WEATHER_FILE, edge_features, load_corridors

ARTIFACTS = ROOT / "reports/deep-routes-multi-v1"


@lru_cache(maxsize=1)
def release():
    torch.set_num_threads(2)
    metadata = json.loads((ARTIFACTS / "report.json").read_text())
    for path in (ROAD_FILE, WEATHER_FILE):
        if hashlib.sha256(path.read_bytes()).hexdigest() != metadata["sourceFiles"][str(path.relative_to(ROOT))]:
            raise ValueError("Multi-corridor input changed after training")
    chosen = json.loads((ARTIFACTS / "selection.json").read_text())["selectedOnValidation"]
    if chosen not in {"lstm", "gru"} or chosen != metadata["selectedOnValidation"]:
        raise ValueError("Invalid selector release")
    edge_state = torch.load(ARTIFACTS / "candidate-gnn.pt", map_location="cpu", weights_only=True)
    route_state = torch.load(ARTIFACTS / f"selector-{chosen}.pt", map_location="cpu", weights_only=True)
    if (not edge_state.get("synthetic_labels") or not route_state.get("synthetic_labels")
            or tuple(edge_state["edge_fields"]) != EDGE_FIELDS
            or tuple(route_state["route_fields"]) != ROUTE_FIELDS):
        raise ValueError("Unexpected multi-corridor model artifact")
    gnn = ResidualEdgeGNN(len(EDGE_FIELDS))
    gnn.load_state_dict(edge_state["state_dict"])
    gnn.eval()
    selector = (RouteLSTMv2 if chosen == "lstm" else RouteGRUv2)(len(ROUTE_FIELDS))
    selector.load_state_dict(route_state["state_dict"])
    selector.eval()
    return load_corridors(), gnn, selector, chosen


def recommend(corridor_id: str, *, hour: int, weekend: bool, rain: bool,
              ambient_c: float, wind_kmh: float, starting_soc: float,
              time_weight: float, wait_weight: float, cost_weight: float):
    corridors, gnn, selector, chosen = release()
    if corridor_id not in corridors:
        raise ValueError("Unsupported deep route corridor")
    corridor = corridors[corridor_id]
    weights = np.asarray([time_weight, wait_weight, cost_weight], dtype=np.float32)
    weights /= weights.sum()
    context = {"hour": hour, "weekend": weekend, "rain": rain,
               "ambient_c": ambient_c, "wind_kmh": wind_kmh,
               "payload_kg": 150, "traffic": 1, "starting_soc": starting_soc,
               "preferences": weights}
    with torch.no_grad():
        outcomes = (gnn(torch.tensor(edge_features(corridor, context))[None],
                        corridor.adjacency)[0] * torch.tensor([180.0, 35.0])).numpy()
    candidates = []
    for route_index, path in enumerate(corridor.paths):
        for target_soc in (.65, .80, .95):
            observation = route_observation(path, corridor.edges, corridor.equipment,
                                            context, outcomes, outcomes, 0, target_soc, vehicle_charge_kw=200)
            if observation is None:
                continue
            features, _, stops = observation
            candidates.append((route_index, path, target_soc, features, stops))
    if not candidates:
        return {"bestRoute": None, "routes": [], "reason": "No candidate meets the modeled battery reserve",
                "corridorId": corridor_id, "scope": "frozen_multi_corridor_research"}
    max_steps = max(len(item[3]) for item in candidates)
    batch = np.zeros((1, len(candidates), max_steps, len(ROUTE_FIELDS)), dtype=np.float32)
    lengths = []
    for index, (_, _, _, features, _) in enumerate(candidates):
        batch[0, index, :len(features)] = features
        lengths.append(len(features))
    with torch.no_grad():
        scores = selector(torch.tensor(batch), torch.tensor([lengths]),
                          torch.tensor(weights[None])).flatten().tolist()
    result = []
    for index, (route_index, path, target_soc, features, stops) in enumerate(candidates):
        charging_steps = [step for step in features if step[10] > .5]
        wait = sum(float(step[8]) * 90 for step in charging_steps)
        cost = sum(float(step[9]) * 30 * float(step[11]) * 75 for step in charging_steps)
        charge_minutes = sum(float(step[12]) * 120 for step in charging_steps)
        drive = sum(float(outcomes[edge, 0]) for edge in path)
        waypoints = [corridor.edges[edge].start for edge in path] + [corridor.edges[path[-1]].end]
        result.append({"id": f"{corridor_id}-path-{route_index + 1}-charge-{int(target_soc * 100)}",
                       "label": f"Path {route_index + 1} · charge to {int(target_soc * 100)}%",
                       "waypoints": waypoints,
                       "distanceKm": round(sum(corridor.edges[edge].distance_km for edge in path), 2),
                       "predictedDriveMinutes": round(drive, 1),
                       "predictedEnergyKwh": round(sum(float(outcomes[edge, 1]) for edge in path), 2),
                       "modeledWaitMinutes": round(wait, 1),
                       "modeledChargingCostInr": round(cost, 2),
                       "modeledTotalMinutes": round(drive + wait + charge_minutes, 1),
                       "waitCostBasis": "synthetic_assumptions",
                       "chargeTargetSoc": int(target_soc * 100),
                       "chargingStops": [{"id": node, "name": corridor.stops[node]["name"],
                                          "modeledChargeKwh": round(added, 2)}
                                         for node, added, _, _, _ in stops],
                       "selectorScore": round(scores[index], 5), "feasible": True})
    result.sort(key=lambda row: row["selectorScore"])
    return {"bestRoute": result[0], "routes": result, "explanation": explain(result),
            "model": f"residual edge GNN + route attention {chosen.upper()}",
            "evidence": "synthetic_training_only", "corridorId": corridor_id,
            "scope": "frozen_multi_corridor_research",
            "inputWeather": {"source": "departure-hour forecast or explicit input", "rain": rain,
                             "ambientC": ambient_c, "windKmh": wind_kmh}}


def main():
    parser = argparse.ArgumentParser(description="Run the current GNN and LSTM on a frozen research corridor.")
    parser.add_argument("--corridor", choices=sorted(load_corridors()), default="bengaluru-chennai")
    parser.add_argument("--hour", type=int, default=9, help="Departure hour in India (0-23)")
    parser.add_argument("--soc", type=float, default=80, help="Starting battery percentage")
    parser.add_argument("--rain", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.hour <= 23 or not 0 <= args.soc <= 100:
        parser.error("--hour must be 0-23 and --soc must be 0-100")
    result = recommend(args.corridor, hour=args.hour, weekend=False, rain=args.rain,
                       ambient_c=30, wind_kmh=0, starting_soc=args.soc,
                       time_weight=.5, wait_weight=.2, cost_weight=.3)
    print(f"Models: {result['model']}")
    print(f"Research sample: {args.corridor}; {len(result['routes'])} feasible plans")
    if result["bestRoute"] is None:
        print(result["reason"])
        return
    best = result["bestRoute"]
    print(f"Selected: {best['label']}")
    print(f"Distance: {best['distanceKm']} km | drive: {best['predictedDriveMinutes']} min | "
          f"energy: {best['predictedEnergyKwh']} kWh | charging stops: {len(best['chargingStops'])}")
    print("These are predictions from models trained on synthetic outcomes, not a measured trip.")


if __name__ == "__main__":
    main()
