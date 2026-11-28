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
PROVIDER_BASELINES = {
    "synthetic_drive_minutes": "raw provider ETA",
    "synthetic_required_pack_kwh": "nominal Wh/km times distance",
}
PORT_TARGETS = {"synthetic_free_plugs", "synthetic_occupied_plugs"}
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


def label_scale(row, target, nominal_wh_per_km):
    if target == "synthetic_drive_minutes":
        return row["provider_minutes"]
    if target == "synthetic_required_pack_kwh":
        return row["distance_km"] * nominal_wh_per_km / 1000
    return 1.0


def point_predictions(estimator, baseline_value, rows, target, features, nominal_wh_per_km):
    scale = np.array([label_scale(row, target, nominal_wh_per_km) for row in rows])
    if estimator is None:
        values = baseline_value * scale
    else:
        inputs = np.array([[row[field] for field in features] for row in rows])
        values = np.maximum(0, estimator.predict(inputs) * scale)
    if target in PORT_TARGETS:
        values = np.minimum(values, [row["listed_ccs2_plugs"] for row in rows])
    return values


def select_predictor(metrics):
    baseline, model = metrics["baseline_mae"], metrics["model_mae"]
    if model is not None and baseline is not None and model < baseline:
        choice, reason, mae = "model", "lower_holdout_mae", model
    elif model is None or baseline is None:
        choice, reason, mae = "baseline", "missing_holdout_metrics", baseline
    elif model > baseline:
        choice, reason, mae = "baseline", "baseline_has_lower_holdout_mae", baseline
    else:
        choice, reason, mae = "baseline", "tied_holdout_mae", baseline
    return {"predictor": choice, "reason": reason, "metric": "mae", "mae": mae}


def predict_selected(artifact, rows):
    """Use a locally generated, trusted artifact for offline simulation scoring."""
    sim.require(artifact["label_source"] == sim.LABEL_SOURCE and artifact["simulation_only"] is True
                and artifact["schema_version"] == sim.SCHEMA, "Expected an offline simulation artifact")
    selection = artifact["selection"]["predictor"]
    sim.require(selection in {"model", "baseline"}, "Invalid simulation predictor selection")
    if not rows:
        return np.array([], dtype=float)
    return point_predictions(
        artifact["estimator"] if selection == "model" else None,
        artifact["baseline"]["normalized_value"], rows, artifact["target"],
        artifact["features"], artifact["nominal_wh_per_km"],
    )


def fit_target(train_rows, test_rows, target, features, unit, nominal_wh_per_km, seed):
    sim.require(set(features) <= POINT_IN_TIME_FIELDS and
                not any(field.startswith("synthetic_") for field in features),
                f"{target}: features contain labels or non-approved fields")
    train_x = np.array([[row[field] for field in features] for row in train_rows])
    train_scale = np.array([label_scale(row, target, nominal_wh_per_km) for row in train_rows])
    divisor = 100 if unit.startswith("INR") else 1
    train_y = np.array([row[target] for row in train_rows]) / divisor / train_scale
    test_y = np.array([row[target] for row in test_rows]) / divisor
    model = HistGradientBoostingRegressor(
        max_iter=100, max_leaf_nodes=20, min_samples_leaf=30, l2_regularization=1,
        early_stopping=False, random_state=seed,
    )
    model.fit(train_x, train_y)
    baseline_value = 1.0 if target in PROVIDER_BASELINES else float(np.median(train_y))
    baseline = point_predictions(None, baseline_value, test_rows, target, features, nominal_wh_per_km)
    predicted = point_predictions(model, baseline_value, test_rows, target, features, nominal_wh_per_km)
    return model, errors(test_y, baseline, predicted, unit), baseline_value, baseline, predicted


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
    nominal_wh_per_km = sim.References().vehicle_assumptions["netConsumptionWhPerKm"]["value"]
    manifest = sim.read_json(output / "manifest.json")
    seed = manifest["assumptions"]["seed"] % (2 ** 32)
    report = {
        "label_source": sim.LABEL_SOURCE, "schema_version": sim.SCHEMA, "simulation_only": True,
        "evaluation_scope": "Held-out synthetic scenarios over shared corridor references",
        "selection_scope": "The same grouped holdout is used for comparison and selection",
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
                model, metrics, baseline_value, baseline, predicted = fit_target(
                    train_rows, test_rows, target, features, unit, nominal_wh_per_km, seed,
                )
                comparator = PROVIDER_BASELINES.get(target, "training median")
                selection = select_predictor(metrics)
                model_path = stage / (target.removeprefix("synthetic_") + ".joblib")
                joblib.dump({"estimator": model, "features": features, "target": target,
                             "label_source": sim.LABEL_SOURCE, "schema_version": sim.SCHEMA,
                             "simulation_only": True, "selection": selection,
                             "baseline": {"method": comparator, "normalized_value": baseline_value},
                             "units": unit, "scale": {
                                 "synthetic_drive_minutes": "multiply prediction by provider_minutes",
                                 "synthetic_required_pack_kwh": "multiply prediction by nominal_pack_kwh",
                             }.get(target, "prediction is in the reported units"),
                             "nominal_wh_per_km": nominal_wh_per_km},
                            model_path)
                report["targets"][target] = metrics | {
                    "model": model_path.name, "model_sha256": sim.sha256(model_path),
                    "features": features,
                    "comparator": comparator, "selection": selection,
                }
                if target == "synthetic_required_pack_kwh":
                    soc = soc_metrics(test_rows, baseline, predicted)
                    report["targets"]["synthetic_arrival_soc_pct"] = soc | {
                        "comparator": "nominal Wh/km and battery balance",
                        "estimator": "energy baseline model and battery balance on completed legs",
                        "selection": select_predictor(soc),
                    }
        sim.require(report["split"]["drive"] == report["split"]["station"],
                    "Drive and station groups disagree")
        write_json(stage / "metrics.json", report)
        stage.rename(destination)
    return report
