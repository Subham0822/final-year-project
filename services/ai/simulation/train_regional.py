"""Fit the portable India scenario models and evaluate on a sealed synthetic split."""

import argparse
from datetime import datetime
import hashlib
import json
from math import exp, log, sqrt
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

import sklearn
from sklearn.linear_model import LogisticRegression, Ridge
from threadpoolctl import threadpool_limits

from . import regional as model
from .contracts import ARRIVAL_SOC, AVAILABILITY, DRIVE_TIME, ENERGY, SOURCE, file_sha256
from .dataset import bill_paise, charge_energy_and_minutes, queue_wait

SEED = 20261129
DRIVE_COUNTS = (18000, 6000)
STATION_SCENARIOS = 24


def drive_examples(rng, count):
    for _ in range(count):
        # Balanced coverage in log-distance, with independent provider pace.
        while True:
            km = exp(rng.uniform(log(0.1), log(1000)))
            minutes = 60 * km / rng.uniform(*model.SPEED_RANGE)
            if model.supported_drive(km, minutes):
                break
        hour = rng.randrange(24)
        weekend, rain = rng.random() < 2 / 7, rng.random() < 0.24
        ambient = rng.uniform(21, 40)
        climate_hvac = max(0.2, 0.25 + 0.09 * (ambient - 22)) + 0.25 * rain
        hvac = climate_hvac if rng.random() < 0.5 else rng.uniform(*model.BOUNDS["hvac_kw"])
        payload = rng.uniform(70, 330)
        nominal = rng.uniform(*model.BOUNDS["nominal_wh_per_km"])
        peak = model.drive_peak(hour)
        eta = minutes * rng.uniform(0.90, 1.16) * rng.uniform(0.93, 1.10)
        eta *= 1 + 0.13 * peak + 0.11 * rain - 0.04 * weekend
        eta = max(km * 60 / 115, eta)
        speed = km * 60 / eta
        motion = nominal * (0.78 + 0.22 * (speed / 76) ** 2)
        motion *= rng.uniform(0.92, 1.08) * rng.uniform(0.95, 1.07) * (1 + 0.00022 * payload + 0.07 * rain)
        energy = km * motion / 1000 + hvac * eta / 60
        battery = rng.uniform(*model.BOUNDS["usable_battery_kwh_assumption"])
        departure = rng.uniform(20, 100)
        row = {
            "distance_km": km, "provider_minutes": minutes, "hour_ist": hour, "weekend": weekend,
            "rain_scenario": rain, "ambient_c": ambient, "hvac_kw": hvac, "payload_kg": payload,
            "nominal_wh_per_km": nominal, "departure_soc_pct": departure,
            "usable_battery_kwh_assumption": battery,
        }
        yield row, {
            DRIVE_TIME: eta, ENERGY: energy,
            ARRIVAL_SOC: max(0, departure - 100 * energy / battery),
        }


def station_examples(rng, stations):
    for station in stations:
        ports, nameplate = station.listed_ports, station.modeled_nameplate_kw
        for _ in range(STATION_SCENARIOS):
            hour, weekend = rng.randrange(24), rng.random() < 2 / 7
            peak = model.station_peak(hour)
            online = max(1, ports - sum(rng.random() < 0.08 for _ in range(ports)))
            demand = min(0.97, rng.uniform(0.12, 0.42) + 0.29 * peak + 0.16 * weekend + rng.uniform(0, 0.14))
            residuals = [rng.uniform(5, 45) if rng.random() < demand else 0 for _ in range(online)]
            occupied = sum(bool(value) for value in residuals)
            free = online - occupied
            queue = rng.randrange(1, 5) if free == 0 and rng.random() < demand else 0
            wait = queue_wait(residuals, (rng.uniform(18, 55) for _ in range(queue)))
            battery = rng.uniform(*model.BOUNDS["usable_battery_kwh_assumption"])
            vehicle_cap = rng.uniform(*model.BOUNDS["vehicle_cap_kw_assumption"])
            start = rng.uniform(*model.BOUNDS["charge_start_soc_pct"])
            target = rng.uniform(start + 5, model.CHARGE_WINDOW[1])
            power = rng.uniform(15, min(nameplate, vehicle_cap))
            _, metered, minutes = charge_energy_and_minutes(
                battery, start, target, power * rng.uniform(0.5, 1),
                rng.uniform(0.7, 0.9), rng.uniform(0.45, 0.65), rng.uniform(0.88, 0.95),
            )
            paise = round(100 * rng.uniform(12, 21) * (1 + 0.16 * peak + 0.0016 * nameplate))
            row = {
                "arrival_hour_ist": hour, "weekend": weekend, "listed_ccs2_plugs": ports,
                "modeled_nameplate_kw_assumption": nameplate, "effective_charge_kw": power,
                "usable_battery_kwh_assumption": battery, "vehicle_cap_kw_assumption": vehicle_cap,
                "charge_start_soc_pct": start, "charge_target_soc_pct": target,
            }
            yield row, {
                AVAILABILITY: int(free > 0), model.PORT_TARGETS[0]: free, model.PORT_TARGETS[1]: occupied,
                model.QUEUE: queue, model.WAIT: wait, model.ACTIVE: minutes, model.TARIFF: paise / 100,
                model.BILL: bill_paise(metered, paise, rng.uniform(0, 2000), 0.18) / 100,
            }


def fit(examples):
    models = {}
    for name, kind in model.KINDS.items():
        if name not in examples[0][1]:
            continue
        x, y = [], []
        for row, labels in examples:
            scale, offset, _, _ = model.target_context(name, row)
            x.append(model.features(kind, row))
            y.append((labels[name] - offset) / scale)
        estimator = LogisticRegression(max_iter=1000) if name == AVAILABILITY else Ridge(alpha=1)
        estimator.fit(x, y)
        weights = estimator.coef_.ravel().tolist()
        intercept = estimator.intercept_.item()
        models[name] = [intercept, *weights]
    return models


def error_metrics(errors):
    return {
        "mae": round(sum(map(abs, errors)) / len(errors), 5),
        "rmse": round(sqrt(sum(value * value for value in errors) / len(errors)), 5),
        "bias": round(sum(errors) / len(errors), 5),
    }


def evaluate(training, holdout, coefficients):
    targets = {}
    for name in holdout[0][1]:
        errors, baseline_errors = [], []
        mean = sum(labels[name] for _, labels in training) / len(training)
        for row, labels in holdout:
            if name == ARRIVAL_SOC:
                energy = model.apply_model(ENERGY, row, coefficients[ENERGY])
                capacity = row["usable_battery_kwh_assumption"]
                scale, offset, _, _ = model.target_context(ENERGY, row)
                nominal = scale + offset
                actual = max(0, row["departure_soc_pct"] - 100 * energy / capacity)
                baseline = max(0, row["departure_soc_pct"] - 100 * nominal / capacity)
            else:
                actual = model.apply_model(name, row, coefficients[name])
                if name == DRIVE_TIME:
                    baseline = row["provider_minutes"]
                elif name in (ENERGY, model.ACTIVE):
                    scale, offset, _, _ = model.target_context(name, row)
                    baseline = scale + offset
                else:
                    baseline = mean
            errors.append(actual - labels[name])
            baseline_errors.append(baseline - labels[name])
        targets[name] = {
            "count": len(errors), "unit": model.TARGETS[name].unit,
            "model": error_metrics(errors), "baseline": error_metrics(baseline_errors),
        }
    return targets


def write_json(path, payload):
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def train(destination, created_at):
    catalog_content = model.CATALOG.read_bytes()
    catalog = model.india_catalog(catalog_content)
    ids = sorted(catalog)
    Random(SEED).shuffle(ids)
    split = len(ids) * 4 // 5
    drive_train, drive_test = (
        list(drive_examples(Random(seed), count))
        for seed, count in zip((SEED + 1, SEED + 2), DRIVE_COUNTS, strict=True)
    )
    station_train, station_test = (
        list(station_examples(Random(seed), (catalog[station_id] for station_id in selected)))
        for seed, selected in ((SEED + 3, ids[:split]), (SEED + 4, ids[split:]))
    )
    with threadpool_limits(limits=1):
        coefficients = fit(drive_train) | fit(station_train)
    report = {
        "label_source": SOURCE,
        "simulation_only": True,
        "holdout_scope": "Independent seeded road scenarios and disjoint catalog station IDs",
        "seed": SEED,
        "road_scenarios": {"train": len(drive_train), "test": len(drive_test)},
        "station_ids": {"train": split, "test": len(ids) - split},
        "station_ids_test_sha256": hashlib.sha256("\n".join(sorted(ids[split:])).encode()).hexdigest(),
        "station_scenarios": {"train": len(station_train), "test": len(station_test)},
        "baselines": {
            "drive_time": "raw provider minutes", "energy_and_soc": "declared nominal traction energy plus HVAC at provider minutes",
            "active_charge": "ideal pack transfer with no taper or losses",
            "other_targets": "training mean",
        },
        "training_code_sha256": file_sha256(Path(__file__)),
        "feature_code_sha256": file_sha256(Path(model.__file__)),
        "scikit_learn": sklearn.__version__,
        "targets": evaluate(drive_train, drive_test, coefficients) | evaluate(station_train, station_test, coefficients),
    }
    if destination.exists():
        raise FileExistsError(f"Release already exists: {destination}")
    with TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp) / "release"
        stage.mkdir()
        write_json(stage / "coefficients.json", coefficients)
        write_json(stage / "evaluation.json", report)
        metadata = {
            "version": model.VERSION, "schema": model.SCHEMA, "source": SOURCE, "simulation_only": True,
            "created_at": created_at, "support": model.support_metadata(len(catalog)), "targets": model.target_metadata(),
            "hashes": {
                "station_catalog": hashlib.sha256(catalog_content).hexdigest(),
                **{name: file_sha256(stage / name) for name in ("coefficients.json", "evaluation.json")},
            },
        }
        write_json(stage / "bundle.json", metadata)
        model.load_regional_bundle(stage, metadata)
        stage.rename(destination)
    print(json.dumps({"destination": str(destination), "road_scenarios": report["road_scenarios"],
                      "station_ids": report["station_ids"], "station_scenarios": report["station_scenarios"]}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New release directory with an existing parent")
    parser.add_argument("--created-at", required=True, help="Timezone-aware ISO timestamp")
    args = parser.parse_args()
    if datetime.fromisoformat(args.created_at).utcoffset() is None:
        parser.error("--created-at must include a timezone")
    train(args.destination, args.created_at)


if __name__ == "__main__":
    main()
