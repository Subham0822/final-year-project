"""CPU regression baselines over the frozen scenario holdout."""

import hashlib
import json
from itertools import combinations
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
    splits = {split: [] for split in sim.SPLITS}
    digest = hashlib.sha256()
    with (output / f"{kind}.jsonl").open("rb") as stream:
        for line in stream:
            digest.update(line)
            row = json.loads(line)
            splits[row["split"]].append(row)
    sim.require(digest.hexdigest() == recorded["sha256"], f"{kind} changed before training")
    groups = {split: {row["scenario_id"] for row in data} for split, data in splits.items()}
    sim.require(all(groups.values()) and all(a.isdisjoint(b) for a, b in combinations(groups.values(), 2)),
                f"{kind}: empty split or scenario leakage")
    return splits, groups


def errors(actual, baseline, predicted, unit):
    return {
        "unit": unit,
        "rows": len(actual),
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
        choice, reason, mae = "model", "lower_validation_mae", model
    elif model is None or baseline is None:
        choice, reason, mae = "baseline", "missing_validation_metrics", baseline
    elif model > baseline:
        choice, reason, mae = "baseline", "baseline_has_lower_validation_mae", baseline
    else:
        choice, reason, mae = "baseline", "tied_validation_mae", baseline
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


def fit_target(train_rows, validation_rows, target, features, unit, nominal_wh_per_km, seed):
    sim.require(set(features) <= POINT_IN_TIME_FIELDS and
                not any(field.startswith("synthetic_") for field in features),
                f"{target}: features contain labels or non-approved fields")
    train_x = np.array([[row[field] for field in features] for row in train_rows])
    train_scale = np.array([label_scale(row, target, nominal_wh_per_km) for row in train_rows])
    divisor = 100 if unit.startswith("INR") else 1
    train_y = np.array([row[target] for row in train_rows]) / divisor / train_scale
    validation_y = np.array([row[target] for row in validation_rows]) / divisor
    model = HistGradientBoostingRegressor(
        max_iter=100, max_leaf_nodes=20, min_samples_leaf=30, l2_regularization=1,
        early_stopping=False, random_state=seed,
    )
    model.fit(train_x, train_y)
    baseline_value = 1.0 if target in PROVIDER_BASELINES else float(np.median(train_y))
    baseline = point_predictions(None, baseline_value, validation_rows, target, features, nominal_wh_per_km)
    predicted = point_predictions(model, baseline_value, validation_rows, target, features, nominal_wh_per_km)
    return model, errors(validation_y, baseline, predicted, unit), baseline_value, baseline, predicted


def arrival_soc(energy, rows):
    return [max(0, row["departure_soc_pct"] - 100 * value / row["usable_battery_kwh_assumption"])
            for value, row in zip(energy, rows, strict=True)]


def soc_validation(rows, nominal_energy, estimated_energy):
    actual, baseline, predicted = [], [], []
    for row, nominal, estimate in zip(rows, arrival_soc(nominal_energy, rows),
                                      arrival_soc(estimated_energy, rows), strict=True):
        if row["synthetic_arrival_soc_pct"] is not None:
            actual.append(row["synthetic_arrival_soc_pct"])
            baseline.append(nominal)
            predicted.append(estimate)
    if not actual:
        return {"unit": "percentage points", "rows": 0, "baseline_mae": None,
                "model_mae": None, "model_rmse": None}
    return errors(actual, baseline, predicted, "percentage points")


def freeze_selection(stage, development, nominal_wh_per_km, seed):
    """Fit on training scenarios and freeze every choice using validation scenarios."""
    targets = {}
    for kind, target, features, unit in TARGETS:
        train_rows, validation_rows = development[kind]
        model, metrics, baseline_value, baseline, predicted = fit_target(
            train_rows, validation_rows, target, features, unit, nominal_wh_per_km, seed,
        )
        comparator = PROVIDER_BASELINES.get(target, "training median")
        selection = select_predictor(metrics)
        model_path = stage / (target.removeprefix("synthetic_") + ".joblib")
        artifact = {
            "estimator": model, "features": features, "target": target,
            "label_source": sim.LABEL_SOURCE, "schema_version": sim.SCHEMA,
            "simulation_only": True, "selection": selection, "selection_split": "validation",
            "baseline": {"method": comparator, "normalized_value": baseline_value},
            "units": unit, "scale": {
                "synthetic_drive_minutes": "multiply prediction by provider_minutes",
                "synthetic_required_pack_kwh": "multiply prediction by nominal_pack_kwh",
            }.get(target, "prediction is in the reported units"),
            "nominal_wh_per_km": nominal_wh_per_km,
        }
        targets[target] = {
            "validation": metrics, "model": model_path.name, "features": features,
            "comparator": comparator, "selection": selection,
        }
        if target == "synthetic_required_pack_kwh":
            soc = soc_validation(validation_rows, baseline, predicted)
            derived = select_predictor(soc)
            artifact["arrival_soc_selection"] = derived
            targets["synthetic_arrival_soc_pct"] = {
                "validation": soc, "comparator": "nominal Wh/km and battery balance",
                "derived_from": target, "selection": derived,
            }
        joblib.dump(artifact, model_path)
        targets[target]["model_sha256"] = sim.sha256(model_path)
    return targets


def selected_errors(actual, predicted, unit):
    return {
        "unit": unit, "rows": len(actual),
        "mae": float(mean_absolute_error(actual, predicted)) if len(actual) else None,
        "rmse": float(np.sqrt(mean_squared_error(actual, predicted))) if len(actual) else None,
    }


def evaluate_final(stage, frozen_targets, test):
    """Evaluate only the frozen predictors and verify all reloaded model packages."""
    results = {}
    for kind, target, _, unit in TARGETS:
        info = frozen_targets[target]
        model_path = stage / info["model"]
        sim.require(info["model_sha256"] == sim.sha256(model_path), f"{target}: frozen model changed")
        artifact = joblib.load(model_path)
        sim.require(artifact["selection"] == info["selection"], f"{target}: frozen selection changed")
        rows = test[kind]
        actual = np.array([row[target] for row in rows]) / (100 if unit.startswith("INR") else 1)
        results[target] = selected_errors(actual, predict_selected(artifact, rows), unit)
        if target == "synthetic_required_pack_kwh":
            soc_target = "synthetic_arrival_soc_pct"
            selected = frozen_targets[soc_target]["selection"]
            sim.require(artifact["arrival_soc_selection"] == selected, "Frozen SOC selection changed")
            completed = [row for row in rows if row[soc_target] is not None]
            energy = predict_selected(artifact | {"selection": selected}, completed)
            results[soc_target] = selected_errors([row[soc_target] for row in completed],
                                                  arrival_soc(energy, completed), "percentage points")
    return results


def train(output, validation):
    destination = output / "models"
    sim.require(not destination.exists(), f"Models already exist: {destination}")
    nominal_wh_per_km = sim.References().vehicle_assumptions["netConsumptionWhPerKm"]["value"]
    manifest = sim.read_json(output / "manifest.json")
    seed = manifest["assumptions"]["seed"] % (2 ** 32)
    datasets, groups = {}, {}
    for kind in sim.DATASETS:
        datasets[kind], groups[kind] = read_splits(output, kind, manifest["datasets"][kind])
    sim.require(groups["drive"] == groups["station"], "Drive and station groups disagree")
    split_info = {
        split: {"scenarios": len(ids),
                "scenario_ids_sha256": hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()}
        for split, ids in groups["drive"].items()
    }
    report = {
        "label_source": sim.LABEL_SOURCE, "schema_version": sim.SCHEMA, "simulation_only": True,
        "manifest_sha256": sim.sha256(output / "manifest.json"),
        "training_code_sha256": sim.sha256(Path(__file__)),
        "split_protocol": manifest["split_protocol"], "split": split_info,
        "evaluation_scope": "Final synthetic test scenarios over shared corridor references",
        "versions": {"numpy": np.__version__, "scikit_learn": sklearn.__version__,
                     "joblib": joblib.__version__},
        "dataset_validation": validation,
    }
    with TemporaryDirectory(dir=output) as temp, threadpool_limits(limits=1):
        stage = Path(temp) / "models"
        stage.mkdir()
        development = {kind: (splits["train"], splits["validation"]) for kind, splits in datasets.items()}
        targets = freeze_selection(stage, development, nominal_wh_per_km, seed)
        selection_path = stage / "selection.json"
        write_json(selection_path, report | {"selection_split": "validation", "targets": targets})
        frozen = sim.read_json(selection_path)
        final = evaluate_final(stage, frozen["targets"], {kind: splits["test"] for kind, splits in datasets.items()})
        report["selection_sha256"] = sim.sha256(selection_path)
        report["targets"] = {target: info | {"final_test": final[target]} for target, info in targets.items()}
        write_json(stage / "metrics.json", report)
        stage.rename(destination)
    return report
