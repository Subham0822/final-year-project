"""Evaluate the callable runtime on a corridor excluded from model fitting.

Run python3 -m services.ai.deep_routes.evaluate_runtime. Public frozen road and
weather inputs; fresh synthetic labels. Never an estimate of measured accuracy.
"""
import json
from pathlib import Path

import numpy as np

from .data import ROOT, route_observation
from .multi_data import SEED, SPLITS, load_corridors, sample
from .runtime import predict_segments, rank_candidates


def evaluate(count=240):
    reports = {}
    for name in SPLITS["test"]:
        corridor = load_corridors()[name]
        roads = [dict(id=str(i), start=e.start, end=e.end, distanceKm=e.distance_km,
                      providerMinutes=e.provider_minutes,
                      ports=corridor.equipment[e.end][0], powerKw=corridor.equipment[e.end][1])
                 for i, e in enumerate(corridor.edges)]
        errors, baseline_errors, matches, regrets, baseline_matches, baseline_regrets = [], [], [], [], [], []
        for index in range(count):
            # New seeds, separate from the original train/validation/test snapshots.
            context, _, actual = sample(corridor, SEED + 900000 + index, "test")
            prediction = predict_segments(roads, hour=context["hour"], weekend=context["weekend"],
                rain=context["rain"], ambient_c=context["ambient_c"], wind_kmh=context["wind_kmh"],
                payload_kg=context["payload_kg"])
            predicted = np.asarray([[r["predictedDriveMinutes"], r["predictedEnergyKwh"]] for r in prediction])
            baseline = np.asarray([[e.provider_minutes, e.distance_km * .15] for e in corridor.edges])
            errors.append(np.abs(predicted - actual))
            baseline_errors.append(np.abs(baseline - actual))
            weights = context["preferences"] / context["preferences"].sum()
            candidates, utility, baseline_utility = [], [], []
            for path_index, path in enumerate(corridor.paths):
                for target in (.65, .8, .95):
                    observation = route_observation(path, corridor.edges, corridor.equipment, context,
                        predicted, actual, SEED + 900000 + index, target, vehicle_charge_kw=200)
                    if observation is None:
                        continue
                    features, realized, _ = observation
                    segments = []
                    for f in features:
                        segments.append(dict(predictedDriveMinutes=float(f[0]) * 180,
                            predictedEnergyKwh=float(f[1]) * 35, distanceKm=float(f[2]) * 200,
                            ports=float(f[3]) * 16, powerKw=float(f[4]) * 250,
                            waitMinutes=float(f[8]) * 90, pricePerKwh=float(f[9]) * 30,
                            chargeKwh=float(f[11]) * 75, chargeMinutes=float(f[12]) * 120,
                            chargeTargetSoc=float(f[13])))
                    candidates.append(dict(id=f"{path_index}-{target}", feasible=True, segments=segments))
                    utility.append(realized)
                    baseline_utility.append(weights[0] * sum(s["predictedDriveMinutes"] + s["chargeMinutes"] for s in segments) / 300
                        + weights[1] * sum(s["waitMinutes"] for s in segments) / 100
                        + weights[2] * sum(s["pricePerKwh"] * s["chargeKwh"] for s in segments) / 500)
            if not candidates:
                continue
            ranked = rank_candidates(candidates, hour=context["hour"], rain=context["rain"],
                time_weight=float(weights[0]), wait_weight=float(weights[1]), cost_weight=float(weights[2]))
            selected = next(i for i, row in enumerate(candidates) if row["id"] == ranked["bestRouteId"])
            oracle = int(np.argmin(utility))
            base_selected = int(np.argmin(baseline_utility))
            matches.append(selected == oracle)
            regrets.append(utility[selected] - min(utility))
            baseline_matches.append(base_selected == oracle)
            baseline_regrets.append(utility[base_selected] - min(utility))
        error, base_error = np.mean(errors, axis=(0, 1)), np.mean(baseline_errors, axis=(0, 1))
        reports[name] = dict(scenarios=count, feasiblePools=len(matches),
            gnnMaeMinutes=float(error[0]), gnnMaeKwh=float(error[1]),
            providerMaeMinutes=float(base_error[0]), nominalMaeKwh=float(base_error[1]),
            lstmTop1Accuracy=float(np.mean(matches)), lstmMeanUtilityRegret=float(np.mean(regrets)),
            weightedBaselineTop1Accuracy=float(np.mean(baseline_matches)),
            weightedBaselineMeanUtilityRegret=float(np.mean(baseline_regrets)))
    return dict(labelSource="synthetic_simulation", measuredTrips=0, freshSeedStart=SEED + 900000,
        splitByCorridor=SPLITS, results=reports,
        limits="One unseen corridor, November-December 2025 public weather; 75 kWh generic vehicle, 200 kW cap; synthetic traffic/energy/queue/tariff outcomes. No measured accuracy, calibrated uncertainty, arbitrary-corridor validation or real vehicle transfer evidence.")


if __name__ == "__main__":
    result = evaluate()
    target = ROOT / "reports/deep-routes-multi-v1/runtime-evaluation.json"
    target.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result, indent=2))
