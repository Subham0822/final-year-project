"""Compare energy and drive models on one fixed, held-out simulated road split.

The measured switch only accepts consented rows from measured_trips; current
rows lack frozen per-leg plans, so it refuses to issue a measured score.
"""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from random import Random
import sqlite3

from services.ai.simulation.contracts import DRIVE_TIME, ENERGY
from services.ai.simulation.hybrid_energy import load as load_hybrid, physics_baseline
from services.ai.simulation.inference import load_bundle
from services.ai.simulation.regional import DEFAULT_BUNDLE_PATH
from services.ai.simulation.train_hybrid_energy import drive_examples

HOLDOUT_SEED = 20261135  # Fresh split after calibrating the served, floor-clamped point.
HOLDOUT_COUNT = 3000
RESERVE_SOC = 15


def _measured_gate(path):
    if path is None or not path.is_file():
        raise ValueError("measured comparison requires a SQLite database with measured_trips")
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
            tables = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='measured_trips'"
            ).fetchall()
            if not tables:
                raise ValueError("measured comparison requires rows from measured_trips")
            rows = [json.loads(item[0]) for item in connection.execute("SELECT trip_json FROM measured_trips")]
    except sqlite3.DatabaseError as exc:
        raise ValueError("measured comparison requires a valid measured_trips database") from exc
    rows = [row for row in rows if row.get("source") == "measured" and row.get("consent") is True]
    if not rows:
        raise ValueError("measured_trips has no consented measured rows")
    # Stage 1 records actual readings but no pre-departure frozen predictions.
    # Never match a later plan by route ID or use SOC/charger kWh as driving kWh.
    raise ValueError("measured_trips lacks matched frozen per-leg plans; measured scoring is unavailable")


def _metric(records):
    count = len(records)
    return {
        "simulatedRows": count,
        "energyMaeKwh": round(sum(abs(item["energyErrorKwh"]) for item in records) / count, 5),
        "driveMaeMinutes": round(sum(abs(item["driveErrorMinutes"]) for item in records) / count, 5),
        "energyIntervalCoverage": round(sum(item["covered"] for item in records) / count, 5),
        "energyIntervalMeanWidthKwh": round(sum(item["widthKwh"] for item in records) / count, 5),
        "reserveMisses": sum(item["reserveMiss"] for item in records),
        "predictedFeasible": sum(item["predictedFeasible"] for item in records),
        "fallbackCount": sum(item["fallback"] for item in records),
    }


def compare():
    ridge = load_bundle(Path(DEFAULT_BUNDLE_PATH))
    hybrid = load_hybrid()
    records = defaultdict(list)
    groups = defaultdict(lambda: defaultdict(list))
    for row, actual in drive_examples(Random(HOLDOUT_SEED), HOLDOUT_COUNT):
        supported_row = dict(row, vehicle_id="custom-ccs2", road_provider="osrm")
        physics, _ = physics_baseline(row)
        ridge_energy = ridge.predict(ENERGY, [supported_row])[0]
        ridge_drive = ridge.predict(DRIVE_TIME, [supported_row])[0]
        try:
            hybrid_energy = hybrid.predict(row)
            hybrid_fallback = False
        except (ValueError, OverflowError):
            hybrid_energy, hybrid_fallback = physics, True
        width = max(0.10, hybrid.card["calibrationRelativeError90"])
        candidates = {
            "physics": (physics, row["provider_minutes"], 0.10, False),
            "regional_ridge": (max(physics, ridge_energy), ridge_drive, 0.10, False),
            "hybrid_residual": (max(physics, hybrid_energy), ridge_drive, width, hybrid_fallback),
        }
        vehicle_group = ("nominal_3_to_5_km_per_kwh" if row["nominal_wh_per_km"] >= 200
                         else "nominal_5_to_12_km_per_kwh")
        distance_group = ("road_under_50_km" if row["distance_km"] < 50 else
                          "road_50_to_200_km" if row["distance_km"] < 200 else "road_over_200_km")
        for name, (point, minutes, relative_width, fallback) in candidates.items():
            low, high = max(0, point * (1 - relative_width)), point * (1 + relative_width)
            predicted_feasible = row["departure_soc_pct"] - 100 * high / row["usable_battery_kwh_assumption"] >= RESERVE_SOC
            true_feasible = row["departure_soc_pct"] - 100 * actual[ENERGY] / row["usable_battery_kwh_assumption"] >= RESERVE_SOC
            entry = {
                "energyErrorKwh": point - actual[ENERGY],
                "driveErrorMinutes": minutes - actual[DRIVE_TIME],
                "covered": low <= actual[ENERGY] <= high,
                "widthKwh": high - low,
                "reserveMiss": predicted_feasible and not true_feasible,
                "predictedFeasible": predicted_feasible,
                "fallback": fallback,
            }
            records[name].append(entry)
            groups["vehicleAssumption"][vehicle_group, name].append(entry)
            groups["roadDistance"][distance_group, name].append(entry)
    return {
        "title": "Simulated VoltPath model comparison",
        "evidence": "simulated", "measuredTripResults": None,
        "holdoutSeed": HOLDOUT_SEED, "holdoutRows": HOLDOUT_COUNT,
        "split": "Independent synthetic road generator seed; no training or calibration rows reused",
        "priorAudit": "Seeds 20261133 and 20261134 exposed interval implementation and calibration errors; both original reports are retained separately. Model weights were not tuned to either holdout.",
        "reserveSocPercent": RESERVE_SOC,
        "models": {name: _metric(items) for name, items in records.items()},
        "groups": {
            group: {label: {name: _metric(groups[group][label, name]) for name in records}
                    for label in sorted({label for label, _ in values})}
            for group, values in groups.items()
        },
        "limitations": "Simulated generator only. No real-trip accuracy, interval coverage, or live wait/price claim.",
    }


def render_markdown(report):
    lines = ["# Simulated VoltPath model comparison", "", "All outcomes below are **simulated**. No measured trip was scored.", "",
             f"Fixed synthetic holdout: {report['holdoutRows']} rows, seed {report['holdoutSeed']}; reserve {RESERVE_SOC}%.", "",
             report["priorAudit"], "",
             "| Simulated model | Energy MAE (kWh) | Drive MAE (min) | Energy interval coverage | Mean width (kWh) | Reserve misses / predicted feasible | Fallbacks |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for name, metric in report["models"].items():
        lines.append(f"| {name} | {metric['energyMaeKwh']:.3f} | {metric['driveMaeMinutes']:.3f} | "
                     f"{metric['energyIntervalCoverage']:.1%} | {metric['energyIntervalMeanWidthKwh']:.3f} | "
                     f"{metric['reserveMisses']} / {metric['predictedFeasible']} | {metric['fallbackCount']} |")
    lines += ["", "The hybrid uses regional ridge drive time. The point estimate keeps a planning physics floor and every upper bound keeps at least a 10% margin. The physics floor is not used as a statistical lower bound.",
              "The holdout changes no production model or calibration setting.", "",
              "## Simulated group coverage", ""]
    for dimension, labels in report["groups"].items():
        lines.append(f"| {dimension} | Simulated rows | Hybrid energy MAE (kWh) | Hybrid interval coverage |")
        lines.append("|---|---:|---:|---:|")
        for label, models in labels.items():
            item = models["hybrid_residual"]
            lines.append(f"| {label} | {item['simulatedRows']} | {item['energyMaeKwh']:.3f} | "
                         f"{item['energyIntervalCoverage']:.1%} |")
        lines.append("")
    lines += ["**Limit:** These simulated results do not establish Indian road accuracy or coverage. "
              "Measured evaluation requires consented `measured_trips` rows matched to frozen pre-departure plans "
              "and the precommitted study split.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("simulated", "measured"), default="simulated")
    parser.add_argument("--database", type=Path, help="SQLite measured_trips database for the measured gate")
    parser.add_argument("--output", type=Path, help="Write simulated JSON and sibling Markdown report")
    args = parser.parse_args()
    if args.source == "measured":
        try:
            _measured_gate(args.database)
        except ValueError as exc:
            parser.error(str(exc))
        parser.error("measured scoring is unavailable without matched frozen plans")
    if args.database is not None:
        parser.error("--database is only valid with --source measured")
    report = compare()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
        args.output.with_suffix(".md").write_text(render_markdown(report))
    else:
        print(render_markdown(report))


if __name__ == "__main__":
    main()
