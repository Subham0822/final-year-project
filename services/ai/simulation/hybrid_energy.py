"""Pinned, synthetic-only physics plus histogram-boosting energy residual."""

from functools import lru_cache
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

import joblib
from sklearn.ensemble import HistGradientBoostingRegressor

from . import regional

RELEASE = Path(__file__).resolve().parents[1] / "data/hybrid-energy-v1"
PINNED_MODEL_SHA256 = "54b3c2517dcf870abfce276953415fa8540e3babdc3e470655f04cd8f0036147"
FEATURES = ("distance_km", "provider_minutes", "hour_ist", "weekend", "rain_scenario",
            "ambient_c", "payload_kg", "hvac_kw", "nominal_wh_per_km")


def vector(row):
    if not regional.supported_drive(row.get("distance_km"), row.get("provider_minutes")):
        raise ValueError("Unsupported energy road leg")
    values = [row[key] for key in FEATURES]
    if any(type(value) not in (int, float, bool) or not isfinite(value) for value in values):
        raise ValueError("Invalid hybrid energy features")
    if not all(regional.in_bounds(key, row[key]) for key in
               ("ambient_c", "payload_kg", "hvac_kw", "nominal_wh_per_km", "hour_ist")):
        raise ValueError("Hybrid energy features outside training support")
    if type(row["weekend"]) is not bool or type(row["rain_scenario"]) is not bool:
        raise ValueError("Invalid hybrid energy scenario flags")
    return [float(value) for value in values]


def physics_baseline(row):
    traction = row["distance_km"] * row["nominal_wh_per_km"] / 1000
    return traction + row["hvac_kw"] * row["provider_minutes"] / 60, traction


class HybridEnergy:
    def __init__(self, model, card):
        self.model = model
        self.card = card

    def predict(self, row):
        baseline, traction = physics_baseline(row)
        value = baseline + float(self.model.predict([vector(row)])[0]) * traction
        if not isfinite(value) or value < 0 or value > 500:
            raise ValueError("Invalid hybrid energy prediction")
        return value


@lru_cache(maxsize=1)
def load():
    """Only deserialize the repository-owned artifact after checking its pinned digest."""
    card = json.loads((RELEASE / "card.json").read_text())
    raw = (RELEASE / "model.joblib").read_bytes()
    if (card.get("version") != 1 or card.get("source") != "synthetic_simulation"
            or card.get("simulationOnly") is not True or card.get("features") != list(FEATURES)
            or sha256(raw).hexdigest() != card.get("modelSha256")
            or card.get("modelSha256") != PINNED_MODEL_SHA256
            or type(card.get("calibrationRelativeError90")) is not float
            or not 0 <= card["calibrationRelativeError90"] <= 2):
        raise ValueError("Invalid hybrid energy release")
    model = joblib.load(RELEASE / "model.joblib")
    if not isinstance(model, HistGradientBoostingRegressor) or model.n_features_in_ != len(FEATURES):
        raise ValueError("Unexpected hybrid energy estimator")
    return HybridEnergy(model, card)
