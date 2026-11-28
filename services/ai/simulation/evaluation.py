"""Train and evaluate bounded models on the already published v2 snapshots.

This entry point does not invoke the simulation generator or legacy validation replay.
"""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import warnings

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import (
    average_precision_score, brier_score_loss, f1_score, log_loss, mean_absolute_error,
    mean_squared_error, precision_score, r2_score, recall_score, roc_auc_score,
)
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from . import dataset
from .contracts import (
    ARRIVAL_SOC, AVAILABILITY, BUNDLE_VERSION, DRIVE_TIME, ENERGY, RELEASE, SCHEMA, SOURCE,
    SOURCE_FILES, TARGETS, file_sha256,
)
from .inference import _predict_numeric, load_bundle
from .pipeline import write_json

SEED = 20261129
WAIT = "synthetic_wait_minutes"
SUPPORT_BOUNDS = {
    "distance_km": [4, 179], "provider_minutes": [5, 151], "hour_ist": [0, 23],
    "ambient_c": [21, 40], "payload_kg": [70, 330], "hvac_kw": [0.2, 2.12],
    "departure_soc_pct": [0, 100], "usable_battery_kwh_assumption": [40, 44],
    "listed_ccs2_plugs": [1, 4], "modeled_nameplate_kw_assumption": [24, 240],
    "arrival_hour_ist": [0, 23], "charge_start_soc_pct": [10, 70],
    "charge_target_soc_pct": [66, 80], "vehicle_cap_kw_assumption": [60, 60],
}


def verify_sources(v2, v1):
    for version, root in (("v1", v1), ("v2", v2)):
        for filename, expected in SOURCE_FILES[version].items():
            if file_sha256(root / filename) != expected:
                raise ValueError(f"Existing {version} dataset checksum mismatch: {filename}")


def read_snapshots(root):
    """Check group placement and pinned inputs without invoking a generator."""
    manifest = dataset.read_json(root / "manifest.json")
    references = dataset.References()
    if manifest["input_sha256"] != references.hashes:
        raise ValueError("Source reference manifest mismatch")
    tables, groups, row_ids = {}, {}, set()
    for kind in ("drive", "station"):
        partitions = tables[kind] = {split: [] for split in ("train", "validation", "test")}
        with (root / f"{kind}.jsonl").open(encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                if (row["row_id"] in row_ids or row["label_source"] != SOURCE
                        or row["schema_version"] != SCHEMA or row["reference_release"] != RELEASE):
                    raise ValueError("Unexpected or duplicate snapshot")
                row_ids.add(row["row_id"])
                partitions[row["split"]].append(row)
        if sum(map(len, partitions.values())) != manifest["datasets"][kind]["rows"]:
            raise ValueError(f"Unexpected {kind} row count")
        ids = groups[kind] = {split: {r["scenario_id"] for r in rows} for split, rows in partitions.items()}
        if any(a & b for a, b in combinations(ids.values(), 2)):
            raise ValueError(f"Scenario overlap across {kind} splits")
    if groups["drive"] != groups["station"]:
        raise ValueError("Station and drive split membership differs")
    if sorted(groups["drive"]["test"]) != [f"sim-{SEED}-{i:06d}" for i in range(1000, 1200)]:
        raise ValueError("Exposed test group mismatch")
    split_info = {
        split: {"groups": len(ids), "group_ids_sha256": sha256("\n".join(sorted(ids)).encode()).hexdigest(),
                "rows": {kind: len(parts[split]) for kind, parts in tables.items()}}
        for split, ids in groups["drive"].items()
    }
    return tables, split_info, references


def model_scope(refs):
    stations = {
        station.station_id: {"listed_ccs2_plugs": station.listed_ports,
                             "modeled_nameplate_kw_assumption": station.modeled_nameplate_kw}
        for station in refs.stations
    }
    legs = [
        {"leg_from": leg["from"], "leg_to": leg["to"], "road_source_receipt": route["sourceReceipt"],
         "distance_km": leg["distanceMetres"] / 1000, "provider_minutes": leg["rawDriveSeconds"] / 60}
        for route in refs.routes.values() for leg in route["legs"]
    ]
    return {"road_provider": "osrm", "connector": "CCS2", "vehicle_ids": [refs.vehicle["id"]],
            "stations": stations, "directed_legs": legs, "bounds": SUPPORT_BOUNDS,
            "usable_battery_kwh_values": [40, 42, 44]}


def regression(actual, predicted):
    count = len(actual)
    if not count:
        return {"rows": 0, "mae": None, "rmse": None, "r2": None, "smape_pct": None, "bias": None}
    denominator = np.abs(actual) + np.abs(predicted)
    relative = np.divide(2 * np.abs(actual - predicted), denominator, out=np.zeros_like(denominator),
                         where=denominator != 0)
    return {"rows": count, "mae": float(mean_absolute_error(actual, predicted)),
            "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
            "r2": float(r2_score(actual, predicted)) if count >= 2 and np.ptp(actual) else None,
            "smape_pct": float(100 * relative.mean()), "bias": float(np.mean(predicted - actual))}


def classification(actual, probability):
    if not len(actual):
        raise ValueError("Classification requires nonempty input")
    predicted = probability >= 0.5
    two_classes = len(np.unique(actual)) == 2
    bin_index = np.minimum((probability * 10).astype(int), 9)
    bins, calibration_error = [], 0.0
    for index in range(10):
        mask = bin_index == index
        count = int(mask.sum())
        estimate = float(probability[mask].mean()) if count else None
        rate = float(actual[mask].mean()) if count else None
        if count:
            calibration_error += count / len(actual) * abs(estimate - rate)
        bins.append({"lower": index / 10, "upper": (index + 1) / 10, "rows": count,
                     "mean_probability": estimate, "observed_rate": rate})
    return {"rows": len(actual), "positives": int(actual.sum()), "prevalence": float(actual.mean()),
            "threshold": 0.5, "predicted_positive": int(predicted.sum()),
            "precision": float(precision_score(actual, predicted, zero_division=0)) if predicted.any() else None,
            "recall": float(recall_score(actual, predicted, zero_division=0)) if actual.any() else None,
            "f1": float(f1_score(actual, predicted, zero_division=0)) if actual.any() or predicted.any() else None,
            "average_precision": float(average_precision_score(actual, probability)) if two_classes else None,
            "roc_auc": float(roc_auc_score(actual, probability)) if two_classes else None,
            "brier": float(brier_score_loss(actual, probability)), "log_loss": float(log_loss(actual, probability, labels=[0, 1])),
            "expected_calibration_error": float(calibration_error), "reliability_bins": bins}


def reserve_analysis(rows, actual_energy, predicted_energy):
    departure = np.array([r["departure_soc_pct"] for r in rows])
    capacity = np.array([r["usable_battery_kwh_assumption"] for r in rows])
    reserve = np.array([r["reserve_soc_pct"] for r in rows])
    actual_soc = departure - 100 * actual_energy / capacity
    predicted_soc = departure - 100 * predicted_energy / capacity
    at_risk = actual_soc < reserve
    predicted_risk = predicted_soc < reserve
    false_safe = int(np.count_nonzero(at_risk & ~predicted_risk))
    incomplete = actual_soc < 0
    return {"actual_below_reserve": int(at_risk.sum()), "predicted_below_reserve": int(predicted_risk.sum()),
            "false_safe": false_safe, "false_safe_rate_among_at_risk": false_safe / int(at_risk.sum()) if at_risk.any() else None,
            "actual_incomplete": int(incomplete.sum()),
            "predicted_complete_when_incomplete": int(np.count_nonzero(incomplete & (predicted_soc >= 0))),
            "completed_soc": regression(actual_soc[~incomplete], np.maximum(predicted_soc[~incomplete], 0.0))}


def scores(target, rows, actual, predicted):
    if target == AVAILABILITY:
        return classification(actual, predicted)
    result = regression(actual, predicted)
    if target == ENERGY:
        result["reserve"] = reserve_analysis(rows, actual, predicted)
    if target == WAIT:
        for name, mask in (("zero_wait", actual == 0), ("positive_wait", actual > 0), ("at_least_60_min", actual >= 60)):
            result[name] = regression(actual[mask], predicted[mask])
        result["actual_p90_minutes"] = float(np.quantile(actual, .90))
        result["predicted_p90_minutes"] = float(np.quantile(predicted, .90))
        result["positive_wait_event"] = {
            "actual": int(np.count_nonzero(actual > 0)), "predicted": int(np.count_nonzero(predicted >= 1)),
            "true_positive": int(np.count_nonzero((actual > 0) & (predicted >= 1))),
            "prediction_threshold_minutes": 1,
        }
    return result


def prepare(target, rows, nominal_wh_per_km):
    spec = TARGETS[target]
    x = np.asarray([[r[field] for field in spec.features] for r in rows], dtype=float)
    if not np.all(np.isfinite(x)):
        raise ValueError(f"Nonfinite feature: {target}")
    if target == AVAILABILITY:
        y = np.array([int(r["synthetic_free_plugs"] > 0) for r in rows])
    else:
        y = np.array([r[target] for r in rows], dtype=float) / spec.divisor
    if target == DRIVE_TIME:
        scale = x[:, 1]
    elif target == ENERGY:
        scale = x[:, 0] * nominal_wh_per_km / 1000
    else:
        scale = 1.0
    return x, y, scale


def models_for(target):
    params = dict(max_iter=100, max_leaf_nodes=20, min_samples_leaf=30,
                  l2_regularization=1, early_stopping=False, random_state=SEED)
    if target == AVAILABILITY:
        return {"hist_gradient_boosting": HistGradientBoostingClassifier(**params)}
    models = {"hist_gradient_boosting": HistGradientBoostingRegressor(**params)}
    if target in {DRIVE_TIME, ENERGY}:
        models["scaled_mlp"] = make_pipeline(
            StandardScaler(),
            MLPRegressor(hidden_layer_sizes=(32, 16), solver="lbfgs", alpha=.01,
                         max_iter=400, max_fun=1000, random_state=SEED, early_stopping=False),
        )
    return models


def fit_target(target, train, validation, nominal_wh_per_km, candidate_dir):
    train_x, train_y, train_scale = prepare(target, train, nominal_wh_per_km)
    val_x, val_y, val_scale = prepare(target, validation, nominal_wh_per_km)
    scaled_y = train_y / train_scale
    estimators = models_for(target)
    criterion = "brier" if target == AVAILABILITY else "mae"
    if target in {DRIVE_TIME, ENERGY}:
        baseline = 1.0
    else:
        baseline = float(train_y.mean() if target == AVAILABILITY else np.median(train_y))
    results, reloaded_models = {}, {}
    for name, estimator in {"baseline": None, **estimators}.items():
        fit_seconds, load_seconds, fit_warnings, artifact_hash = 0.0, None, [], None
        if estimator is not None:
            with warnings.catch_warnings(record=True) as seen:
                warnings.simplefilter("always", ConvergenceWarning)
                start = perf_counter()
                estimator.fit(train_x, train_y if target == AVAILABILITY else scaled_y)
                fit_seconds = perf_counter() - start
            fit_warnings = [str(item.message) for item in seen]
            model_path = candidate_dir / f"{target}--{name}.joblib"
            joblib.dump(estimator, model_path)
            artifact_hash = file_sha256(model_path)
            start = perf_counter()
            reloaded = joblib.load(model_path)
            load_seconds = perf_counter() - start
            reloaded_models[name] = reloaded
            initial_validation = _predict_numeric(estimator, target, val_x, val_scale, baseline)
            estimator = reloaded
        train_predictions = _predict_numeric(estimator, target, train_x, train_scale, baseline)
        val_predictions = _predict_numeric(estimator, target, val_x, val_scale, baseline)
        if estimator is not None:
            np.testing.assert_array_equal(initial_validation, val_predictions)
        train_scores = scores(target, train, train_y, train_predictions)
        validation_scores = scores(target, validation, val_y, val_predictions)
        results[name] = {"fit_seconds": fit_seconds, "artifact_load_seconds": load_seconds, "artifact_sha256": artifact_hash,
                         "warnings": fit_warnings, "train": train_scores, "validation": validation_scores,
                         "validation_minus_train": validation_scores[criterion] - train_scores[criterion]}
    selected = min(results, key=lambda name: results[name]["validation"][criterion])
    return {"selected": selected, "criterion": criterion, "baseline_value": baseline, "candidates": results}, reloaded_models.get(selected)


def measure_inference(predictor, target, rows, size, repeats=35):
    batch = rows[:size]
    predictor.predict(target, batch)
    samples = []
    for _ in range(repeats):
        start = perf_counter()
        predictor.predict(target, batch)
        samples.append((perf_counter() - start) * 1000)
    return {"rows_per_call": len(batch), "calls": repeats,
            "median_ms": float(np.median(samples)), "p95_ms": float(np.quantile(samples, .95))}


def evaluate(v2, v1, output, score_exposed_test=False):
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}")
    verify_sources(v2, v1)
    tables, split_info, refs = read_snapshots(v2)
    nominal = float(refs.vehicle_assumptions["netConsumptionWhPerKm"]["value"])
    with TemporaryDirectory(prefix=".voltpath-ml-phase-", dir=output.parent) as temp, threadpool_limits(limits=1):
        stage = Path(temp) / "publish"
        stage.mkdir()
        candidate_dir = stage / "candidates"
        candidate_dir.mkdir()
        results, selected_models = {}, {}
        for target, spec in TARGETS.items():
            if target == ARRIVAL_SOC:
                continue
            table = tables[spec.kind]
            result, model = fit_target(target, table["train"], table["validation"], nominal, candidate_dir)
            results[target] = result
            if model is not None:
                selected_models[target] = model
        energy_winner = results[ENERGY]["selected"]
        results[ARRIVAL_SOC] = {
            "selected": "derived_from_energy", "criterion": "selected energy estimator",
            "baseline_value": 0.0, "energy_winner": energy_winner,
            "candidates": {
                name: {split: result[split]["reserve"]["completed_soc"] for split in ("train", "validation")}
                for name, result in results[ENERGY]["candidates"].items()
            },
        }

        # Publish the immutable selection record before any test predictions or metric calculation.
        selection = {target: result["selected"] for target, result in results.items()}
        write_json(stage / "selection.json", {"selection_split": "validation", "selected": selection,
                                             "scenario_ids_sha256": split_info["validation"]["group_ids_sha256"],
                                             "criteria": {target: result["criterion"] for target, result in results.items()}})
        joblib.dump(selected_models, stage / "models.joblib")
        metadata = {
            "version": BUNDLE_VERSION, "schema": SCHEMA, "source": SOURCE, "simulation_only": True,
            "reference_release": RELEASE, "created_at": datetime.now(timezone.utc).isoformat(),
            "nominal_wh_per_km": nominal, "support": model_scope(refs),
            "hashes": {"datasets": SOURCE_FILES, "references": refs.hashes,
                       "models.joblib": file_sha256(stage / "models.joblib"),
                       "selection.json": file_sha256(stage / "selection.json")},
            "targets": {
                name: {"kind": spec.kind, "features": list(spec.features), "unit": spec.unit,
                       "transform": spec.transform, "selected": selection[name],
                       "baseline_value": results[name]["baseline_value"]}
                for name, spec in TARGETS.items()
            },
        }
        write_json(stage / "bundle.json", metadata)
        start = perf_counter()
        predictor = load_bundle(stage)
        bundle_load_seconds = perf_counter() - start
        for target, spec in TARGETS.items():
            table = tables[spec.kind]
            validation = table["validation"]
            if target == ARRIVAL_SOC:
                validation = [row for row in validation if row[target] is not None]
                expected = results[target]["candidates"][energy_winner]["validation"]
            else:
                expected = results[target]["candidates"][selection[target]]["validation"]
            val_predictions = np.asarray(predictor.predict(target, validation))
            _, actual, _ = prepare(target, validation, nominal)
            validation_replay = scores(target, validation, actual, val_predictions)
            key = "brier" if target == AVAILABILITY else "mae"
            np.testing.assert_allclose(validation_replay[key], expected[key], atol=1e-12, rtol=0)
            results[target]["reloaded_validation"] = validation_replay
            results[target]["warm_inference"] = {
                "one": measure_inference(predictor, target, validation, 1),
                "batch_32": measure_inference(predictor, target, validation, 32),
            }
            if score_exposed_test:
                test = table["test"]
                if target == ARRIVAL_SOC:
                    test = [row for row in test if row[target] is not None]
                _, actual, _ = prepare(target, test, nominal)
                results[target]["exposed_test_exploratory"] = scores(
                    target, test, actual, np.asarray(predictor.predict(target, test)),
                )
        report = {
            "scope": "synthetic fixed India corridor snapshots; no dated or horizon claims",
            "validation_only_selection": True,
            "exposed_test": "exploratory after frozen selection" if score_exposed_test else "unscored",
            "seed": SEED, "splits": split_info, "bundle_load_seconds": bundle_load_seconds,
            "timing": "wall-clock, local process, single threadpool worker, no process startup or IPC",
            "versions": {"numpy": np.__version__, "scikit_learn": sklearn.__version__, "joblib": joblib.__version__},
            "code_sha256": {name: file_sha256(Path(__file__).with_name(name))
                            for name in ("evaluation.py", "contracts.py", "inference.py")},
            "bundle_sha256": file_sha256(stage / "bundle.json"), "targets": results,
        }
        write_json(stage / "evaluation.json", report)
        verify_sources(v2, v1)
        if output.exists():
            raise FileExistsError(f"Output already exists: {output}")
        stage.rename(output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v2", required=True, type=Path)
    parser.add_argument("--v1", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--score-exposed-test", action="store_true",
                        help="Report previously exposed test as exploratory after validation selection")
    args = parser.parse_args()
    report = evaluate(args.v2.resolve(), args.v1.resolve(), args.output.resolve(), args.score_exposed_test)
    print(json.dumps({"bundle_sha256": report["bundle_sha256"], "splits": report["splits"],
                      "exposed_test": report["exposed_test"]}, indent=2))


if __name__ == "__main__":
    main()
