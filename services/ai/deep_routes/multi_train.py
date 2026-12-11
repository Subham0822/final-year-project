"""Train variable-graph GNN and route LSTM/GRU with corridor-separated evaluation.

Run: python3 -m services.ai.deep_routes.multi_train
Only public inputs and explicitly synthetic outcome labels enter this run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from .data import ROUTE_FIELDS
from .models import ResidualEdgeGNN, RouteGRUv2, RouteLSTMv2
from .multi_data import (EDGE_FIELDS, ROAD_FILE, ROOT, SEED, SPLITS, WEATHER_FILE,
                         candidate_rows, load_corridors, sample)

EDGE_SCALE = torch.tensor([180.0, 35.0])
COUNTS = {"train": 300, "validation": 200, "test": 240}


def edge_examples(corridor, split):
    rows = [sample(corridor, SEED + index + list(SPLITS).index(split) * 100000
                   + list(load_ids(split)).index(corridor.id) * 10000, split)
            for index in range(COUNTS[split])]
    return ([item[0] for item in rows], torch.tensor(np.stack([item[1] for item in rows])),
            torch.tensor(np.stack([item[2] for item in rows])))


def load_ids(split):
    return SPLITS[split]


def train_gnn(corridors, data, epochs):
    torch.manual_seed(SEED)
    model = ResidualEdgeGNN(len(EDGE_FIELDS))
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=0.002)
    rng = np.random.default_rng(SEED)
    best, state, best_epoch, patience = float("inf"), None, 0, 0
    for epoch in range(epochs):
        model.train()
        for name in rng.permutation(SPLITS["train"]):
            _, features, targets = data[name]
            for indexes in np.array_split(rng.permutation(len(features)), 8):
                optimizer.zero_grad()
                output = model(features[indexes], corridors[name].adjacency)
                loss = F.smooth_l1_loss(output, targets[indexes] / EDGE_SCALE)
                loss.backward()
                optimizer.step()
        model.eval()
        with torch.no_grad():
            name = SPLITS["validation"][0]
            _, features, targets = data[name]
            result = model(features, corridors[name].adjacency).clamp(min=0)
            validation = F.l1_loss(result, targets / EDGE_SCALE).item()
        if validation < best - 1e-5:
            best, state, best_epoch, patience = validation, {key: value.detach().clone() for key, value in model.state_dict().items()}, epoch + 1, 0
        else:
            patience += 1
            if patience >= 12:
                break
    model.load_state_dict(state)
    return model, best_epoch


def edge_evaluation(model, corridor, rows):
    _, features, targets = rows
    model.eval()
    with torch.no_grad():
        predicted = (model(features, corridor.adjacency).clamp(min=0) * EDGE_SCALE).numpy()
    actual = targets.numpy()
    error = np.abs(predicted - actual).mean(axis=(0, 1))
    provider = np.asarray([[edge.provider_minutes, edge.distance_km * .15] for edge in corridor.edges])
    baseline = np.abs(provider - actual).mean(axis=(0, 1))
    return {"gnnMaeMinutes": round(float(error[0]), 4), "gnnMaeKwh": round(float(error[1]), 4),
            "providerMaeMinutes": round(float(baseline[0]), 4), "nominalMaeKwh": round(float(baseline[1]), 4)}, predicted


def route_examples(corridor, rows, predicted, split):
    contexts, _, targets = rows
    route_rows = [candidate_rows(corridor, context, estimate, actual,
                                 SEED + index * 131 + list(SPLITS).index(split) * 100000)
                  for index, (context, estimate, actual) in enumerate(zip(contexts, predicted, targets.numpy(), strict=True))]
    valid = [(index, item) for index, item in enumerate(route_rows) if item is not None]
    if len(valid) < len(route_rows) * .75:
        raise ValueError(f"Too few feasible route pools for {corridor.id}")
    return (torch.tensor(np.stack([item[0] for _, item in valid])),
            torch.tensor(np.stack([item[1] for _, item in valid])),
            torch.tensor(np.stack([item[2] for _, item in valid])),
            torch.tensor([item[3] for _, item in valid], dtype=torch.long),
            np.stack([item[4] for _, item in valid]),
            [contexts[index]["weather_timestamp"] for index, _ in valid])


def train_selector(data, epochs, model_type):
    torch.manual_seed(SEED + 1)
    model = model_type(len(ROUTE_FIELDS))
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0015, weight_decay=0.004)
    rng = np.random.default_rng(SEED + 1)
    best, state, best_epoch, patience = float("inf"), None, 0, 0
    for epoch in range(epochs):
        model.train()
        for name in rng.permutation(SPLITS["train"]):
            rows = data[name]
            for indexes in np.array_split(rng.permutation(len(rows[0])), 10):
                optimizer.zero_grad()
                scores = model(*(part[indexes] for part in rows[:3]))
                realized = torch.tensor(rows[4][indexes], dtype=torch.float32)
                loss = F.smooth_l1_loss(scores, realized) + .2 * F.cross_entropy(-scores, rows[3][indexes])
                loss.backward()
                optimizer.step()
        model.eval()
        with torch.no_grad():
            rows = data[SPLITS["validation"][0]]
            scores = model(*rows[:3])
            validation = (F.smooth_l1_loss(scores, torch.tensor(rows[4], dtype=torch.float32))
                          + .2 * F.cross_entropy(-scores, rows[3])).item()
        if validation < best - 1e-5:
            best, state, best_epoch, patience = validation, {key: value.detach().clone() for key, value in model.state_dict().items()}, epoch + 1, 0
        else:
            patience += 1
            if patience >= 12:
                break
    model.load_state_dict(state)
    return model, best_epoch, best


def selector_evaluation(model, rows):
    model.eval()
    with torch.no_grad():
        selected = model(*rows[:3]).argmin(dim=1).numpy()
    oracle, utility = rows[3].numpy(), rows[4]
    regret = utility[np.arange(len(selected)), selected] - utility.min(axis=1)
    return {"pools": len(selected), "top1Accuracy": round(float(np.mean(selected == oracle)), 4),
            "meanUtilityRegret": round(float(regret.mean()), 5),
            "selectionCounts": np.bincount(selected, minlength=utility.shape[1]).tolist(),
            "oracleCounts": np.bincount(oracle, minlength=utility.shape[1]).tolist()}


def expected_utility_baseline(rows):
    sequence, _, preferences, labels, utility = rows[:5]
    steps = sequence.numpy()
    weights = preferences.numpy()
    drive = (steps[:, :, :, 0] * 180).sum(axis=2)
    charge = (steps[:, :, :, 12] * 120).sum(axis=2)
    wait = (steps[:, :, :, 8] * 90).sum(axis=2)
    cost = (steps[:, :, :, 9] * 30 * steps[:, :, :, 11] * 75).sum(axis=2)
    estimate = (weights[:, 0, None] * (drive + charge) / 300
                + weights[:, 1, None] * wait / 100 + weights[:, 2, None] * cost / 500)
    chosen = estimate.argmin(axis=1)
    regret = utility[np.arange(len(chosen)), chosen] - utility.min(axis=1)
    return {"top1Accuracy": round(float(np.mean(chosen == labels.numpy())), 4),
            "meanUtilityRegret": round(float(regret.mean()), 5)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "reports/deep-routes-multi-v1")
    parser.add_argument("--epochs", type=int, default=60)
    args = parser.parse_args()
    torch.set_num_threads(2)
    corridors = load_corridors()
    data = {name: edge_examples(corridors[name], split)
            for split, names in SPLITS.items() for name in names}
    gnn, gnn_epoch = train_gnn(corridors, data, args.epochs)
    edges, predictions, routes = {}, {}, {}
    for split, names in SPLITS.items():
        for name in names:
            edges[name], predictions[name] = edge_evaluation(gnn, corridors[name], data[name])
            routes[name] = route_examples(corridors[name], data[name], predictions[name], split)
    lstm, lstm_epoch, lstm_loss = train_selector(routes, args.epochs, RouteLSTMv2)
    gru, gru_epoch, gru_loss = train_selector(routes, args.epochs, RouteGRUv2)
    selectors = {"lstm": lstm, "gru": gru}
    selector_scores = {kind: {name: selector_evaluation(model, rows)
                              for name, rows in routes.items()}
                       for kind, model in selectors.items()}
    validation_name = SPLITS["validation"][0]
    chosen = min(selectors, key=lambda name: (
        selector_scores[name][validation_name]["meanUtilityRegret"],
        -selector_scores[name][validation_name]["top1Accuracy"]))
    report = {"splitByCorridor": SPLITS, "scenarioCounts": COUNTS,
              "edgeScores": edges, "gnnBestEpoch": gnn_epoch,
              "selectorValidationObjective": {"lstm": lstm_loss, "gru": gru_loss},
              "selectorBestEpoch": {"lstm": lstm_epoch, "gru": gru_epoch},
              "selectedOnValidation": chosen,
              "selectionCriterion": "lowest validation mean utility regret; accuracy tie-break",
              "selectorScores": selector_scores,
              "expectedUtilityBaseline": {name: expected_utility_baseline(rows)
                                          for name, rows in routes.items()},
              "labelSource": "synthetic_simulation",
              "sourceFiles": {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                              for path in (ROAD_FILE, WEATHER_FILE, ROOT / "data/stations.india.json")},
              "scope": "Seven frozen corridors; test corridor held out entirely; no measured trips"}
    args.output.mkdir(parents=True, exist_ok=True)
    for name, rows in data.items():
        route = routes[name]
        np.savez_compressed(args.output / f"{name}-synthetic.npz",
                            edgeFeatures=rows[1].numpy(), edgeTargets=rows[2].numpy(),
                            routeSequences=route[0].numpy(), routeLengths=route[1].numpy(),
                            routePreferences=route[2].numpy(), bestChoice=route[3].numpy(),
                            realizedUtility=route[4], weatherTimestamps=np.asarray(route[5]),
                            labelSource=np.asarray("synthetic_simulation"))
    torch.save({"state_dict": gnn.state_dict(), "edge_fields": EDGE_FIELDS, "synthetic_labels": True},
               args.output / "candidate-gnn.pt")
    for name, model in selectors.items():
        torch.save({"state_dict": model.state_dict(), "route_fields": ROUTE_FIELDS,
                    "synthetic_labels": True}, args.output / f"selector-{name}.pt")
    (args.output / "selection.json").write_text(json.dumps({"selectedOnValidation": chosen,
        "validationObjective": report["selectorValidationObjective"]}, indent=2) + "\n")
    (args.output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    # Normal planner serving explicitly requires LSTM, regardless of the
    # separate research LSTM/GRU comparison above. Pin the trained files.
    (args.output / "runtime-manifest.json").write_text(json.dumps({
        "version": 1, "selector": "lstm", "labelSource": "synthetic_simulation",
        "sha256": {name: hashlib.sha256((args.output / name).read_bytes()).hexdigest()
                   for name in ("candidate-gnn.pt", "selector-lstm.pt")},
    }, indent=2) + "\n")
    print(json.dumps({"selected": chosen, "gnnTest": edges[SPLITS["test"][0]],
        "selectorTest": {name: report["selectorScores"][name][SPLITS["test"][0]] for name in selectors}}, indent=2))


if __name__ == "__main__":
    main()
