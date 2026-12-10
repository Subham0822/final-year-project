"""Reproducible deep-vs-tree benchmark on clearly synthetic India scenarios.

This is an offline experiment. It never changes the route service or claims
measured-trip accuracy. Run with: python3 -m scripts.benchmark_deep_models
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from pathlib import Path
from random import Random

import numpy as np
import torch
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error
from sklearn.preprocessing import StandardScaler

from services.ai.simulation import regional
from services.ai.simulation.contracts import DRIVE_TIME, ENERGY
from services.ai.simulation.train_regional import drive_examples, station_examples

SEED = 20261210
DRIVE_FEATURES = ("distance_km", "provider_minutes", "hour_ist", "weekend",
                  "rain_scenario", "ambient_c", "hvac_kw", "payload_kg", "nominal_wh_per_km")
STATION_FEATURES = ("arrival_hour_ist", "weekend", "listed_ccs2_plugs",
                    "modeled_nameplate_kw_assumption", "effective_charge_kw",
                    "usable_battery_kwh_assumption", "vehicle_cap_kw_assumption",
                    "charge_start_soc_pct", "charge_target_soc_pct")
TASKS = {
    "drive": (DRIVE_FEATURES, (DRIVE_TIME, ENERGY)),
    "station": (STATION_FEATURES, (regional.WAIT, regional.TARIFF)),
}


class MultiTaskNet(torch.nn.Module):
    def __init__(self, inputs: int, outputs: int):
        super().__init__()
        self.layers = torch.nn.Sequential(
            torch.nn.Linear(inputs, 128), torch.nn.ReLU(),
            torch.nn.Linear(128, 128), torch.nn.ReLU(),
            torch.nn.Linear(128, 64), torch.nn.ReLU(),
            torch.nn.Linear(64, 32), torch.nn.ReLU(),
            torch.nn.Linear(32, outputs),
        )

    def forward(self, values):
        return self.layers(values)


def arrays(examples, fields, targets):
    x = np.asarray([[float(row[key]) for key in fields] for row, _ in examples], dtype=np.float32)
    y = np.asarray([[float(labels[key]) for key in targets] for _, labels in examples], dtype=np.float32)
    return x, y


def score(actual, predicted, targets):
    return {name: round(float(mean_absolute_error(actual[:, index], predicted[:, index])), 5)
            for index, name in enumerate(targets)}


def write_rows(path, splits, fields, targets, groups=None):
    with gzip.open(path, "wt", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=("label_source", "split", "group_id", *fields, *targets))
        writer.writeheader()
        for split, examples in splits.items():
            for index, (row, labels) in enumerate(examples):
                writer.writerow({"label_source": "synthetic_simulation", "split": split,
                                 "group_id": groups[split][index] if groups else f"{split}-road-{index}",
                                 **{field: row[field] for field in fields},
                                 **{target: labels[target] for target in targets}})


def run_task(name, splits, output, epochs):
    fields, targets = TASKS[name]
    train_x, train_y = arrays(splits["train"], fields, targets)
    valid_x, valid_y = arrays(splits["validation"], fields, targets)
    test_x, test_y = arrays(splits["test"], fields, targets)
    scaler = StandardScaler().fit(train_x)
    train_x, valid_x, test_x = (scaler.transform(x).astype(np.float32)
                               for x in (train_x, valid_x, test_x))
    # log1p handles the long, zero-heavy wait distribution; fit normalization on train only.
    log_y = np.log1p(train_y)
    mean, std = log_y.mean(axis=0), np.maximum(log_y.std(axis=0), 1e-6)
    tx = torch.from_numpy(train_x)
    ty = torch.from_numpy(((log_y - mean) / std).astype(np.float32))
    vx = torch.from_numpy(valid_x)
    torch.manual_seed(SEED)
    torch.set_num_threads(2)
    net = MultiTaskNet(len(fields), len(targets))
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.001, weight_decay=0.01)
    best, patience, best_state, best_epoch = float("inf"), 0, None, 0
    rng = np.random.default_rng(SEED)
    for epoch in range(epochs):
        net.train()
        for ids in np.array_split(rng.permutation(len(tx)), max(1, int(np.ceil(len(tx) / 256)))):
            optimizer.zero_grad()
            loss = torch.nn.functional.smooth_l1_loss(net(tx[ids]), ty[ids])
            loss.backward()
            optimizer.step()
        net.eval()
        with torch.no_grad():
            prediction = np.expm1(net(vx).numpy() * std + mean).clip(min=0)
        validation = float(np.mean(np.abs(prediction - valid_y) / np.maximum(valid_y.mean(axis=0), 1)))
        if validation < best - 1e-5:
            best, patience, best_epoch = validation, 0, epoch + 1
            best_state = {key: value.detach().clone() for key, value in net.state_dict().items()}
        else:
            patience += 1
            if patience >= 8:
                break
    net.load_state_dict(best_state)
    net.eval()
    with torch.no_grad():
        deep_valid = np.expm1(net(vx).numpy() * std + mean).clip(min=0)
        deep_test = np.expm1(net(torch.from_numpy(test_x)).numpy() * std + mean).clip(min=0)

    tree_valid, tree_test = [], []
    for index in range(len(targets)):
        tree = HistGradientBoostingRegressor(max_iter=100, max_leaf_nodes=20,
                                             min_samples_leaf=30, l2_regularization=1,
                                             random_state=SEED)
        tree.fit(train_x, np.log1p(train_y[:, index]))
        tree_valid.append(np.expm1(tree.predict(valid_x)).clip(min=0))
        tree_test.append(np.expm1(tree.predict(test_x)).clip(min=0))
    tree_valid, tree_test = np.column_stack(tree_valid), np.column_stack(tree_test)
    baseline = np.tile(np.median(train_y, axis=0), (len(test_y), 1))
    if name == "drive":
        baseline[:, 0] = [row["provider_minutes"] for row, _ in splits["test"]]
        baseline[:, 1] = [row["distance_km"] * row["nominal_wh_per_km"] / 1000
                          for row, _ in splits["test"]]
    validation_scores = {"deep": score(valid_y, deep_valid, targets),
                         "tree": score(valid_y, tree_valid, targets)}
    test_scores = {"deep": score(test_y, deep_test, targets),
                   "tree": score(test_y, tree_test, targets),
                   "baseline": score(test_y, baseline, targets)}
    wait_slices = None
    if name == "station":
        actual_wait = test_y[:, 0]
        wait_slices = {}
        for label, mask in (("zero", actual_wait == 0), ("positive", actual_wait > 0),
                            ("at_least_60_minutes", actual_wait >= 60)):
            wait_slices[label] = {"rows": int(mask.sum()),
                                  "deepMaeMinutes": round(float(mean_absolute_error(actual_wait[mask], deep_test[mask, 0])), 5),
                                  "treeMaeMinutes": round(float(mean_absolute_error(actual_wait[mask], tree_test[mask, 0])), 5)}
    # Save an offline research artifact, not a serving bundle.
    torch.save({"state_dict": best_state, "features": fields, "targets": targets,
                "input_mean": scaler.mean_, "input_scale": scaler.scale_,
                "target_log_mean": mean, "target_log_scale": std,
                "synthetic_only": True, "seed": SEED}, output / f"{name}-deep-research.pt")
    return {"rows": {split: len(rows) for split, rows in splits.items()},
            "features": fields, "targets": targets, "bestEpoch": best_epoch,
            "validationMae": validation_scores, "testMae": test_scores,
            "testTrainGap": {target: round(test_scores["deep"][target] -
                                            score(train_y, np.expm1(net(tx).detach().numpy() * std + mean).clip(min=0), targets)[target], 5)
                             for target in targets},
            "winnerByValidation": {target: min(validation_scores, key=lambda key: validation_scores[key][target])
                                   for target in targets}, "waitSlices": wait_slices}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/deep-model-benchmark-2026-12-10"))
    parser.add_argument("--epochs", type=int, default=45)
    args = parser.parse_args()
    if args.epochs < 1:
        parser.error("--epochs must be positive")
    args.output.mkdir(parents=True, exist_ok=True)
    drive = {split: list(drive_examples(Random(SEED + index), count))
             for index, (split, count) in enumerate((("train", 12000), ("validation", 3000), ("test", 4000)), 1)}
    catalog = regional.india_catalog()
    ids = sorted(catalog)
    Random(SEED).shuffle(ids)
    station_ids = {"train": ids[:1000], "validation": ids[1000:1200], "test": ids[1200:]}
    station = {split: list(station_examples(Random(SEED + index + 10),
                                           (catalog[station_id] for station_id in selected)))
               for index, (split, selected) in enumerate(station_ids.items(), 1)}
    write_rows(args.output / "drive-synthetic.csv.gz", drive, *TASKS["drive"])
    write_rows(args.output / "station-synthetic.csv.gz", station, *TASKS["station"],
               groups={split: [station_id for station_id in selected for _ in range(24)]
                       for split, selected in station_ids.items()})
    report = {"evidence": "synthetic_simulation", "seed": SEED,
              "split": "Independent road scenario seeds; station IDs disjoint across splits",
              "selection": "Lowest validation MAE per target; test used only after training and selection",
              "tasks": {"drive": run_task("drive", drive, args.output, args.epochs),
                        "station": run_task("station", station, args.output, args.epochs)},
              "limitation": "No measured Indian trip outcomes, route-choice labels or real queue/tariff history. Research artifacts are not served."}
    (args.output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
