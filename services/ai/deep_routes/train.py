"""Train two independent models: edge GNN, then feasible-route LSTM selector.

Usage: python3 -m services.ai.deep_routes.train --output reports/deep-routes-v1
Only the frozen OSRM corridor is supported. All outcome labels are synthetic.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from .data import EDGE_FIELDS, ROUTE_FIELDS, ROOT, SEED, graph, paths, route_observation, scenario, weather_history
from .models import EdgeGNN, RouteGRU, RouteLSTM

SPLITS = {"train": range(1, 641), "validation": range(10001, 10161), "test": range(20001, 20241)}
EDGE_SCALE = torch.tensor([180.0, 35.0])


def examples(ids, edges, equipment, weather):
    contexts, features, targets = [], [], []
    for index in ids:
        context, x, y = scenario(SEED + index, edges, equipment, weather)
        contexts.append(context)
        features.append(x)
        targets.append(y)
    return contexts, torch.tensor(np.stack(features)), torch.tensor(np.stack(targets))


def edge_scores(model, adjacency, features, targets):
    model.eval()
    with torch.no_grad():
        result = model(features, adjacency).clamp(min=0) * EDGE_SCALE
    error = torch.abs(result - targets).mean((0, 1)).tolist()
    return {"driveMaeMinutes": round(error[0], 4), "energyMaeKwh": round(error[1], 4)}, result


def train_gnn(splits, adjacency, epochs):
    torch.manual_seed(SEED)
    model = EdgeGNN(len(EDGE_FIELDS))
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=0.002)
    best, state, bad, best_epoch = float("inf"), None, 0, 0
    train_x, train_y = splits["train"][1:]
    val_x, val_y = splits["validation"][1:]
    rng = np.random.default_rng(SEED)
    for epoch in range(epochs):
        model.train()
        for indexes in np.array_split(rng.permutation(len(train_x)), 20):
            optimizer.zero_grad()
            predicted = model(train_x[indexes], adjacency)
            loss = F.smooth_l1_loss(predicted, train_y[indexes] / EDGE_SCALE)
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            val = F.l1_loss(model(val_x, adjacency).clamp(min=0), val_y / EDGE_SCALE).item()
        if val < best - 1e-5:
            best, state, bad, best_epoch = val, {k: v.detach().clone() for k, v in model.state_dict().items()}, 0, epoch + 1
        else:
            bad += 1
            if bad >= 12:
                break
    model.load_state_dict(state)
    return model, best_epoch


def route_rows(contexts, predicted, actual, candidate_specs, edges, equipment, seed):
    rows, labels, costs, valid_ids = [], [], [], []
    max_length = max(len(path) for path, _ in candidate_specs)
    for scenario_index, (context, estimate, realized) in enumerate(zip(contexts, predicted, actual, strict=True)):
        pool = []
        for choice, (path, target_soc) in enumerate(candidate_specs):
            observation = route_observation(path, edges, equipment, context, estimate, realized,
                                            seed + scenario_index * 131, target_soc)
            if observation is None:
                break
            pool.append(observation)
        if len(pool) != len(candidate_specs):
            continue  # Do not train a preference using an infeasible candidate.
        sequence = np.zeros((len(candidate_specs), max_length, len(ROUTE_FIELDS)), dtype=np.float32)
        lengths = []
        for choice, (features, _, _) in enumerate(pool):
            sequence[choice, :len(features)] = features
            lengths.append(len(features))
        utility = [item[1] for item in pool]
        rows.append((sequence, lengths, context["preferences"] / context["preferences"].sum()))
        labels.append(int(np.argmin(utility)))
        costs.append(utility)
        valid_ids.append(scenario_index)
    if not rows:
        raise ValueError("No fully feasible candidate pools")
    return (torch.tensor(np.stack([r[0] for r in rows])),
            torch.tensor(np.stack([r[1] for r in rows])),
            torch.tensor(np.stack([r[2] for r in rows])),
            torch.tensor(labels, dtype=torch.long), np.asarray(costs), valid_ids)


def train_selector(train, validation, epochs, model_type):
    torch.manual_seed(SEED + 1)
    model = model_type(len(ROUTE_FIELDS))
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=0.004)
    best, state, bad, best_epoch = float("inf"), None, 0, 0
    rng = np.random.default_rng(SEED + 1)
    for epoch in range(epochs):
        model.train()
        for indexes in np.array_split(rng.permutation(len(train[0])), max(1, len(train[0]) // 32)):
            optimizer.zero_grad()
            scores = model(train[0][indexes], train[1][indexes], train[2][indexes])
            loss = F.cross_entropy(-scores, train[3][indexes])
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            val = F.cross_entropy(-model(*validation[:3]), validation[3]).item()
        if val < best - 1e-5:
            best, state, bad, best_epoch = val, {k: v.detach().clone() for k, v in model.state_dict().items()}, 0, epoch + 1
        else:
            bad += 1
            if bad >= 12:
                break
    model.load_state_dict(state)
    return model, best_epoch, best


def selector_scores(model, rows):
    model.eval()
    with torch.no_grad():
        selected = model(*rows[:3]).argmin(dim=1).numpy()
    labels, utility = rows[3].numpy(), rows[4]
    regret = utility[np.arange(len(selected)), selected] - utility.min(axis=1)
    return {"candidatePools": len(selected), "top1Accuracy": round(float(np.mean(selected == labels)), 4),
            "meanUtilityRegret": round(float(regret.mean()), 5),
            "selectionCounts": np.bincount(selected, minlength=utility.shape[1]).tolist(),
            "oracleCounts": np.bincount(labels, minlength=utility.shape[1]).tolist()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/deep-routes-v1"))
    parser.add_argument("--epochs", type=int, default=70)
    args = parser.parse_args()
    if args.epochs <= 0:
        parser.error("--epochs must be positive")
    torch.set_num_threads(2)
    edges, adjacency, equipment, nodes = graph()
    path_list = paths(edges)
    if len(path_list) < 2:
        raise ValueError("Reference graph has fewer than two candidate routes")
    candidate_specs = [(path, target_soc) for path in path_list for target_soc in (0.65, 0.80, 0.95)]
    weather = weather_history()
    weather_splits = {"train": [row for row in weather if row["month"] <= 8],
                      "validation": [row for row in weather if 9 <= row["month"] <= 10],
                      "test": [row for row in weather if row["month"] >= 11]}
    if any(len(rows) < 1000 for rows in weather_splits.values()):
        raise ValueError("Weather split is too small or missing")
    splits = {name: examples(ids, edges, equipment, weather_splits[name])
              for name, ids in SPLITS.items()}
    gnn, gnn_epoch = train_gnn(splits, adjacency, args.epochs)
    edge_report, predictions, route_data = {}, {}, {}
    for name, (contexts, features, targets) in splits.items():
        edge_report[name], predictions[name] = edge_scores(gnn, adjacency, features, targets)
        route_data[name] = route_rows(contexts, predictions[name].numpy(), targets.numpy(),
                                     candidate_specs, edges, equipment, SEED + list(SPLITS).index(name) * 100000)
    lstm, lstm_epoch, lstm_loss = train_selector(route_data["train"], route_data["validation"],
                                                  args.epochs, RouteLSTM)
    gru, gru_epoch, gru_loss = train_selector(route_data["train"], route_data["validation"],
                                               args.epochs, RouteGRU)
    selectors = {"lstm": lstm, "gru": gru}
    selected_name = "lstm" if lstm_loss <= gru_loss else "gru"
    selector_report = {name: {split: selector_scores(model, rows) for split, rows in route_data.items()}
                       for name, model in selectors.items()}
    # Same test pools: a fixed fastest-provider choice and the oracle upper bound.
    baseline_choice = int(np.argmin([sum(edges[i].provider_minutes for i in path)
                                     for path, target_soc in candidate_specs if target_soc == 0.80])) * 3 + 1
    baseline_labels = route_data["test"][3].numpy()
    baseline_costs = route_data["test"][4]
    majority = int(np.bincount(route_data["train"][3].numpy(), minlength=len(candidate_specs)).argmax())
    baselines = {"providerFastestAccuracy": round(float(np.mean(baseline_labels == baseline_choice)), 4),
                 "providerFastestMeanUtilityRegret": round(float(np.mean(
                     baseline_costs[:, baseline_choice] - baseline_costs.min(axis=1))), 5),
                 "trainMajorityChoice": majority,
                 "trainMajorityAccuracy": round(float(np.mean(baseline_labels == majority)), 4),
                 "trainMajorityMeanUtilityRegret": round(float(np.mean(
                     baseline_costs[:, majority] - baseline_costs.min(axis=1))), 5)}
    provider_baseline = np.asarray([[edge.provider_minutes, edge.distance_km * 0.15]
                                    for edge in edges], dtype=np.float32)
    test_y = splits["test"][2].numpy()
    baseline_mae = np.abs(test_y - provider_baseline).mean(axis=(0, 1))
    args.output.mkdir(parents=True, exist_ok=True)
    for split, (contexts, features, targets) in splits.items():
        np.savez_compressed(args.output / f"edge-{split}-synthetic.npz",
                            features=features.numpy(), targets=targets.numpy(),
                            weather_timestamp=np.asarray([row["weather_timestamp"] for row in contexts]),
                            label_source=np.asarray("synthetic_simulation"))
        route = route_data[split]
        np.savez_compressed(args.output / f"routes-{split}-synthetic.npz",
                            sequences=route[0].numpy(), lengths=route[1].numpy(),
                            preferences=route[2].numpy(), best_choice=route[3].numpy(),
                            realized_utility=route[4],
                            weather_timestamp=np.asarray([contexts[index]["weather_timestamp"]
                                                          for index in route[5]]),
                            label_source=np.asarray("synthetic_simulation"))
    torch.save({"state_dict": gnn.state_dict(), "edge_fields": EDGE_FIELDS,
                "seed": SEED, "synthetic_labels": True}, args.output / "candidate-gnn.pt")
    torch.save({"state_dict": lstm.state_dict(), "route_fields": ROUTE_FIELDS,
                "seed": SEED, "synthetic_labels": True}, args.output / "selector-lstm.pt")
    torch.save({"state_dict": gru.state_dict(), "route_fields": ROUTE_FIELDS,
                "seed": SEED, "synthetic_labels": True}, args.output / "selector-gru.pt")
    (args.output / "selection.json").write_text(json.dumps({"selectedOnValidation": selected_name,
        "validationCrossEntropy": {"lstm": lstm_loss, "gru": gru_loss}}, indent=2) + "\n")
    report = {"stage1": {"model": "directed edge-message-passing GNN", "bestEpoch": gnn_epoch,
                         "scores": edge_report, "providerTestBaselineMae": {
                             "driveMinutes": round(float(baseline_mae[0]), 4),
                             "energyKwh": round(float(baseline_mae[1]), 4)}},
              "stage2": {"models": ["two-layer attention LSTM", "two-layer attention GRU"],
                         "selectedOnValidation": selected_name,
                         "bestEpoch": {"lstm": lstm_epoch, "gru": gru_epoch},
                         "validationCrossEntropy": {"lstm": round(lstm_loss, 5), "gru": round(gru_loss, 5)},
                         "scores": selector_report, "testBaselines": baselines},
              "data": {"roadLegs": len(edges), "referenceNodes": len(nodes),
                       "datasetFormat": "compressed NumPy arrays, one edge and route file per split; all targets synthetic",
                       "edgeOrder": [{"from": edge.start, "to": edge.end,
                                      "distanceKm": edge.distance_km,
                                      "providerMinutes": edge.provider_minutes} for edge in edges],
                       "candidatePaths": [{"waypoints": [edges[i].start for i in path] + [edges[path[-1]].end],
                                           "chargeTargetSoc": target_soc}
                                          for path, target_soc in candidate_specs],
                       "scenarioSeeds": {name: [SEED + ids.start, SEED + ids.stop - 1]
                                         for name, ids in SPLITS.items()},
                       "roadSource": "frozen OSRM provider estimates in data/india-reference-evidence.2026-11-28.1.json",
                       "stationSource": "audited corridor charging listings in data/corridor.bengaluru-bhubaneswar.json",
                       "weatherSource": "Open-Meteo 2025 historical reanalysis, averaged across three corridor points",
                       "weatherTimeSplit": {"train": "2025-01 through 2025-08",
                                            "validation": "2025-09 through 2025-10",
                                            "test": "2025-11 through 2025-12"},
                       "targetSource": "synthetic_simulation",
                       "inputHashes": {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                       for path in (ROOT / "data/india-reference-evidence.2026-11-28.1.json",
                                                    ROOT / "data/corridor.bengaluru-bhubaneswar.json",
                                                    ROOT / "data/india-weather-openmeteo-2025.json")}},
              "software": {"torch": torch.__version__, "numpy": np.__version__},
              "scope": "Offline frozen Bengaluru-Bhubaneswar corridor only; no live planner integration or measured accuracy."}
    (args.output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"output": str(args.output), "test": {"gnn": edge_report["test"],
                                                                "lstm": selector_report["lstm"]["test"],
                                                                "gru": selector_report["gru"]["test"],
                                                                "baselines": baselines}}, indent=2))


if __name__ == "__main__":
    main()
