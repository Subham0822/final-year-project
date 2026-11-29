"""Train and calibrate a synthetic energy residual; never read measured trips."""

from hashlib import sha256
import json
from pathlib import Path
from random import Random

import joblib
from sklearn.ensemble import HistGradientBoostingRegressor

from .contracts import ENERGY
from .hybrid_energy import FEATURES, physics_baseline, vector
from .train_regional import drive_examples

SEEDS = {"train": 20261131, "calibration": 20261132}
COUNTS = {"train": 12000, "calibration": 3000}


def quantile(values, probability):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(probability * (len(ordered) + 1)))]


def train(destination: Path):
    if destination.exists():
        raise FileExistsError(destination)
    splits = {
        name: list(drive_examples(Random(seed), COUNTS[name]))
        for name, seed in SEEDS.items()
    }
    x, residuals = [], []
    for row, labels in splits["train"]:
        baseline, traction = physics_baseline(row)
        x.append(vector(row))
        residuals.append((labels[ENERGY] - baseline) / traction)
    model = HistGradientBoostingRegressor(
        max_iter=120, max_leaf_nodes=31, min_samples_leaf=40,
        learning_rate=0.08, l2_regularization=0.1, random_state=20261131,
    ).fit(x, residuals)
    errors = []
    for row, labels in splits["calibration"]:
        baseline, traction = physics_baseline(row)
        # Calibrate the point actually served after the planning physics floor.
        point = max(baseline, 0.000001, baseline + float(model.predict([vector(row)])[0]) * traction)
        errors.append(abs(point - labels[ENERGY]) / point)
    destination.mkdir(parents=True)
    joblib.dump(model, destination / "model.joblib", compress=3)
    card = {
        "version": 1, "source": "synthetic_simulation", "simulationOnly": True,
        "estimator": "physics_plus_hist_gradient_boosting_residual",
        "features": list(FEATURES), "splitSeeds": SEEDS, "splitCounts": COUNTS,
        "calibrationRelativeError90": float(quantile(errors, 0.90)),
        "intervalFloorRelative": 0.10,
        "modelSha256": sha256((destination / "model.joblib").read_bytes()).hexdigest(),
        "limitations": "Synthetic validation only. No measured-trip accuracy or coverage claim.",
    }
    (destination / "card.json").write_text(json.dumps(card, indent=2, sort_keys=True) + "\n")
    return card


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m services.ai.simulation.train_hybrid_energy DESTINATION")
    print(json.dumps(train(Path(sys.argv[1]))))
