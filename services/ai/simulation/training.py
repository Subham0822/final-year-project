"""CPU regression baselines over the frozen scenario holdout."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from threadpoolctl import threadpool_limits

from . import dataset as sim
from .pipeline import write_json

DRIVE_FEATURES = (
    "distance_km", "provider_minutes", "hour_ist", "weekend", "rain_scenario",
    "ambient_c", "payload_kg", "hvac_kw",
)
STATION_FEATURES = (
    "listed_ccs2_plugs", "modeled_nameplate_kw_assumption", "arrival_hour_ist", "weekend",
)
CHARGE_FEATURES = STATION_FEATURES + (
    "usable_battery_kwh_assumption", "charge_start_soc_pct", "charge_target_soc_pct",
    "vehicle_cap_kw_assumption",
)
POINT_IN_TIME_FIELDS = frozenset(DRIVE_FEATURES + CHARGE_FEATURES)
TARGETS = (
    ("drive", "synthetic_drive_minutes", DRIVE_FEATURES, "minutes"),
    ("drive", "synthetic_required_pack_kwh", DRIVE_FEATURES, "kWh"),
    ("station", "synthetic_occupied_plugs", STATION_FEATURES, "plugs"),
    ("station", "synthetic_free_plugs", STATION_FEATURES, "plugs"),
    ("station", "synthetic_queue_length", STATION_FEATURES, "vehicles"),
    ("station", "synthetic_wait_minutes", STATION_FEATURES, "minutes"),
    ("station", "synthetic_active_charge_minutes", CHARGE_FEATURES, "minutes"),
    ("station", "synthetic_tariff_paise_per_kwh", STATION_FEATURES, "INR/kWh"),
    ("station", "synthetic_bill_paise", CHARGE_FEATURES, "INR"),
)


def read_splits(output, kind, recorded):
    splits = {"train": [], "test": []}
    digest = hashlib.sha256()
    with (output / f"{kind}.jsonl").open("rb") as stream:
        for line in stream:
            digest.update(line)
            row = json.loads(line)
            splits[row["split"]].append(row)
    sim.require(digest.hexdigest() == recorded["sha256"], f"{kind} changed before training")
    train, test = splits["train"], splits["test"]
    groups = {split: {row["scenario_id"] for row in data} for split, data in splits.items()}
    sim.require(groups["train"] and groups["test"] and groups["train"].isdisjoint(groups["test"]),
                f"{kind}: empty split or scenario leakage")
    return train, test, groups


def errors(actual, baseline, predicted, unit):
    return {
        "unit": unit,
        "test_rows": len(actual),
        "baseline_mae": float(mean_absolute_error(actual, baseline)),
        "model_mae": float(mean_absolute_error(actual, predicted)),
        "model_rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
    }


def label_scale(row, target, vehicle):
    if target == "synthetic_drive_minutes":
        return row["provider_minutes"]
    if target == "synthetic_required_pack_kwh":
        return row["distance_km"] * vehicle["netConsumptionWhPerKm"]["value"] / 1000
    return 1.0


def fit_target(train_rows, test_rows, target, features, unit, vehicle, seed):
    sim.require(set(features) <= POINT_IN_TIME_FIELDS and
                not any(field.startswith("synthetic_") for field in features),
                f"{target}: features contain labels or non-approved fields")
    train_x = np.array([[row[field] for field in features] for row in train_rows])
    test_x = np.array([[row[field] for field in features] for row in test_rows])
    train_scale = np.array([label_scale(row, target, vehicle) for row in train_rows])
    test_scale = np.array([label_scale(row, target, vehicle) for row in test_rows])
    divisor = 100 if unit.startswith("INR") else 1
    train_y = np.array([row[target] for row in train_rows]) / divisor / train_scale
    test_y = np.array([row[target] for row in test_rows]) / divisor
    model = HistGradientBoostingRegressor(
        max_iter=100, max_leaf_nodes=20, min_samples_leaf=30, l2_regularization=1,
        early_stopping=False, random_state=seed,
    )
    model.fit(train_x, train_y)
    predicted = np.maximum(0, model.predict(test_x) * test_scale)
    baseline = (1.0 if target in ("synthetic_drive_minutes", "synthetic_required_pack_kwh")
                else float(np.median(train_y))) * test_scale
    if target in ("synthetic_free_plugs", "synthetic_occupied_plugs"):
        cap = [row["listed_ccs2_plugs"] for row in test_rows]
        predicted = np.minimum(predicted, cap)
        baseline = np.minimum(baseline, cap)
    return model, errors(test_y, baseline, predicted, unit), baseline, predicted


def soc_metrics(test_rows, nominal_energy, estimated_energy):
    actual, baseline, predicted = [], [], []
    for row, nominal, estimate in zip(test_rows, nominal_energy, estimated_energy, strict=True):
        arrival = row["synthetic_arrival_soc_pct"]
        if arrival is None:
            continue
        battery = row["usable_battery_kwh_assumption"]
        start = row["departure_soc_pct"]
        actual.append(arrival)
        baseline.append(max(0, start - 100 * nominal / battery))
        predicted.append(max(0, start - 100 * estimate / battery))
    if not actual:
        return {"unit": "percentage points", "test_rows": 0, "baseline_mae": None,
                "model_mae": None, "model_rmse": None}
    return errors(actual, baseline, predicted, "percentage points")


def train(output, validation):
    destination = output / "models"
    sim.require(not destination.exists(), f"Models already exist: {destination}")
    vehicle = sim.References().vehicle_assumptions
    manifest = sim.read_json(output / "manifest.json")
    seed = manifest["assumptions"]["seed"] % (2 ** 32)
    report = {
        "label_source": sim.LABEL_SOURCE, "schema_version": sim.SCHEMA,
        "evaluation_scope": "Held-out synthetic scenarios over shared corridor references",
        "manifest_sha256": sim.sha256(output / "manifest.json"),
        "training_code_sha256": sim.sha256(Path(__file__)),
        "versions": {"numpy": np.__version__, "scikit_learn": sklearn.__version__,
                     "joblib": joblib.__version__},
        "validation": validation, "targets": {}, "split": {}, "test_label_counts": {},
    }
    with TemporaryDirectory(dir=output) as temp, threadpool_limits(limits=1):
        stage = Path(temp) / "models"
        stage.mkdir()
        for kind in sim.DATASETS:
            train_rows, test_rows, groups = read_splits(output, kind, manifest["datasets"][kind])
            if kind == "drive":
                report["test_label_counts"][kind] = {
                    "incomplete_legs": sum(not row["synthetic_completed"] for row in test_rows),
                    "below_reserve_or_incomplete": sum(not row["synthetic_meets_reserve"] for row in test_rows),
                }
            else:
                report["test_label_counts"][kind] = {
                    "positive_waits": sum(row["synthetic_wait_minutes"] > 0 for row in test_rows),
                    "positive_queues": sum(row["synthetic_queue_length"] > 0 for row in test_rows),
                    "free_plug_snapshots": sum(row["synthetic_free_plugs"] > 0 for row in test_rows),
                }
            report["split"][kind] = {
                split: {"scenarios": len(ids),
                        "scenario_ids_sha256": hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()}
                for split, ids in groups.items()
            }
            for data_kind, target, features, unit in TARGETS:
                if data_kind != kind:
                    continue
                model, metrics, baseline, predicted = fit_target(
                    train_rows, test_rows, target, features, unit, vehicle, seed,
                )
                model_path = stage / (target.removeprefix("synthetic_") + ".joblib")
                joblib.dump({"estimator": model, "features": features, "target": target,
                             "label_source": sim.LABEL_SOURCE, "schema_version": sim.SCHEMA,
                             "units": unit, "scale": {
                                 "synthetic_drive_minutes": "multiply prediction by provider_minutes",
                                 "synthetic_required_pack_kwh": "multiply prediction by nominal_pack_kwh",
                             }.get(target, "prediction is in the reported units"),
                             "nominal_wh_per_km": vehicle["netConsumptionWhPerKm"]["value"]},
                            model_path)
                report["targets"][target] = metrics | {
                    "model": model_path.name, "model_sha256": sim.sha256(model_path),
                    "features": features,
                    "comparator": {
                        "synthetic_drive_minutes": "raw provider ETA",
                        "synthetic_required_pack_kwh": "nominal Wh/km times distance",
                    }.get(target, "training median"),
                }
                if target == "synthetic_required_pack_kwh":
                    report["targets"]["synthetic_arrival_soc_pct"] = (
                        soc_metrics(test_rows, baseline, predicted)
                        | {"comparator": "nominal Wh/km and battery balance",
                           "estimator": "energy baseline model and battery balance on completed legs"}
                    )
        sim.require(report["split"]["drive"] == report["split"]["station"],
                    "Drive and station groups disagree")
        write_json(stage / "metrics.json", report)
        stage.rename(destination)
    return report
