"""Load trusted local simulation bundles and predict without training imports."""

from datetime import datetime
import hashlib
import io
import json
from pathlib import Path
import re
from threading import Lock
from types import MappingProxyType

from .contracts import (
    ARRIVAL_SOC, AVAILABILITY, BOOL_FIELDS, BUNDLE_VERSION, DRIVE, ENERGY, INTEGER_FIELDS,
    PORT_TARGETS, RELEASE, SCHEMA, SOURCE, SOURCE_FILES, TARGETS, finite_number,
)
from .regional import SCHEMA as REGIONAL_SCHEMA, load_regional_bundle


_CREATED_AT = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]+)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)
# BLAS limits can be process-wide. Keep scoped controller changes from racing
# other serving predictions, including calls through different bundles.
_NATIVE_PREDICT_LOCK = Lock()


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _check_hash(value):
    return (isinstance(value, str) and len(value) == 64
            and all(char in "0123456789abcdef" for char in value))


def _validate_metadata(metadata):
    _require(type(metadata) is dict, "Expected bundle metadata object")
    _require(type(metadata["version"]) is int and metadata["version"] == BUNDLE_VERSION
             and metadata["schema"] == SCHEMA and metadata["source"] == SOURCE
             and metadata["simulation_only"] is True and metadata["reference_release"] == RELEASE,
             "Unsupported simulation bundle version or provenance")
    created_at = metadata.get("created_at")
    try:
        if not isinstance(created_at, str) or not _CREATED_AT.fullmatch(created_at):
            raise ValueError
        datetime.fromisoformat(created_at)
    except ValueError as exc:
        raise ValueError("created_at must be a valid timezone-aware ISO timestamp") from exc
    hashes = metadata["hashes"]
    _require(hashes["datasets"] == SOURCE_FILES and _check_hash(hashes["models.joblib"])
             and _check_hash(hashes["selection.json"]), "Bundle provenance hashes are invalid")
    references = hashes["references"]
    _require(type(references) is dict and len(references) == 4
             and all(_check_hash(value) for value in references.values()), "Reference hashes are invalid")
    _require(finite_number(metadata["nominal_wh_per_km"]) and metadata["nominal_wh_per_km"] > 0,
             "Invalid nominal consumption")
    support = metadata["support"]
    _require(support["road_provider"] == "osrm"
             and support["connector"] == "CCS2"
             and support["vehicle_ids"] == ["tata-nexon-ev-45-india"],
             "Unexpected deployment scope")
    station_map = support["stations"]
    _require(type(station_map) is dict and len(station_map) == 21
             and all(type(value["listed_ccs2_plugs"]) is int and value["listed_ccs2_plugs"] > 0
                     and finite_number(value["modeled_nameplate_kw_assumption"])
                     and value["modeled_nameplate_kw_assumption"] > 0 for value in station_map.values()),
             "Invalid station scope")
    legs = support["directed_legs"]
    _require(type(legs) is list and len(legs) == 34
             and len({(leg["leg_from"], leg["leg_to"], leg["road_source_receipt"]) for leg in legs}) == 34
             and all(isinstance(leg[key], str) and leg[key] for leg in legs
                     for key in ("leg_from", "leg_to", "road_source_receipt"))
             and all(finite_number(leg[field]) and leg[field] > 0 for leg in legs
                     for field in ("distance_km", "provider_minutes")), "Invalid directed leg scope")
    expected_bounds = {field for target in TARGETS.values() for field in target.features} - BOOL_FIELDS
    bounds = support["bounds"]
    _require(set(bounds) == expected_bounds and all(
        type(pair) is list and len(pair) == 2 and all(finite_number(value) for value in pair)
        and pair[0] <= pair[1] for pair in bounds.values()), "Invalid input bounds")
    _require(support["usable_battery_kwh_values"] == [40, 42, 44], "Unexpected battery support")
    _require(set(metadata["targets"]) == set(TARGETS), "Unexpected target schema")
    for name, spec in TARGETS.items():
        target = metadata["targets"][name]
        allowed = {"baseline", "hist_gradient_boosting", "scaled_mlp"}
        if name == ARRIVAL_SOC:
            allowed = {"derived_from_energy"}
        elif name == AVAILABILITY:
            allowed = {"baseline", "hist_gradient_boosting"}
        _require(target["features"] == list(spec.features) and target["unit"] == spec.unit
                 and target["transform"] == spec.transform and target["kind"] == spec.kind
                 and target["selected"] in allowed
                 and finite_number(target["baseline_value"]) and target["baseline_value"] >= 0,
                 f"Invalid target contract: {name}")
    _require(metadata["targets"][AVAILABILITY]["baseline_value"] <= 1,
             "Availability prevalence must be a probability")


def _predict_numeric(estimator, target, x, scale, baseline):
    """Apply shared postprocessing to ordered numeric feature matrices."""
    import numpy as np

    if estimator is None:
        raw = np.full(len(x), baseline, dtype=float)
    elif target == AVAILABILITY:
        raw = np.asarray(estimator.predict_proba(x), dtype=float)[:, 1]
    else:
        raw = np.asarray(estimator.predict(x), dtype=float)
    _require(raw.shape == (len(x),) and bool(np.all(np.isfinite(raw))),
             f"Invalid model output for {target}")
    values = np.maximum(raw * scale, 0.0)
    if target in PORT_TARGETS:
        values = np.minimum(values, x[:, 0])
    if target == AVAILABILITY:
        _require(bool(np.all((raw >= 0.0) & (raw <= 1.0))), "Availability output is outside [0, 1]")
    _require(bool(np.all(np.isfinite(values))), f"Nonfinite prediction for {target}")
    return values


class SimulationPredictor:
    """Bounded predictor for the frozen India reference inputs."""

    def __init__(self, metadata, models):
        from threadpoolctl import ThreadpoolController

        self._metadata = metadata
        self._models = MappingProxyType(models)
        self._threadpools = ThreadpoolController()
        self._legs = {}
        support = metadata["support"]
        for leg in support["directed_legs"]:
            endpoints = (leg["leg_from"], leg["leg_to"])
            self._legs.setdefault(endpoints, []).append(leg)

    @property
    def metadata(self):
        # An API caller cannot loosen the predictor's validated scope in place.
        return json.loads(json.dumps(self._metadata))

    def _row(self, target, row):
        _require(isinstance(row, dict), "Each prediction row must be a dict")
        support = self._metadata["support"]
        _require(row.get("vehicle_id") in support["vehicle_ids"], "Unsupported simulation vehicle")
        spec = TARGETS[target]
        values = []
        for field in spec.features:
            value = row.get(field)
            if field in BOOL_FIELDS:
                _require(type(value) is bool, f"{field} must be a boolean")
            else:
                _require(finite_number(value), f"{field} must be a finite number")
                low, high = support["bounds"][field]
                _require(low <= value <= high, f"{field} is outside bundle support")
                if field in INTEGER_FIELDS:
                    _require(float(value).is_integer(), f"{field} must be integral")
            values.append(value)
        if "usable_battery_kwh_assumption" in spec.features:
            _require(row["usable_battery_kwh_assumption"] in support["usable_battery_kwh_values"],
                     "Unsupported usable battery capacity")
        if spec.kind == "drive":
            matching = self._legs.get((row.get("leg_from"), row.get("leg_to")), ())
            receipt = row.get("road_source_receipt")
            _require(row.get("road_provider", "osrm") == "osrm" and any(
                (receipt is None or receipt == leg["road_source_receipt"])
                and abs(row["distance_km"] - leg["distance_km"]) <= .001
                and abs(row["provider_minutes"] - leg["provider_minutes"]) <= 1 / 60
                for leg in matching), "Unsupported OSRM reference leg")
        else:
            station = support["stations"].get(row.get("station_id"))
            _require(station is not None and all(row[field] == value for field, value in station.items()),
                     "Unsupported station identity or equipment")
        if "charge_start_soc_pct" in spec.features:
            _require(row["charge_target_soc_pct"] - row["charge_start_soc_pct"] >= 5,
                     "Unsupported charging SOC window")
        return values

    def predict(self, target: str, rows: list[dict]) -> list[float]:
        """Predict in documented units; reject invalid inputs or model outputs."""
        import numpy as np

        _require(isinstance(target, str) and target in TARGETS, "Unsupported simulation target")
        _require(isinstance(rows, list), "Rows must be a list")
        if not rows:
            return []
        try:
            x = np.asarray([self._row(target, row) for row in rows], dtype=float)
            model_target = ENERGY if target == ARRIVAL_SOC else target
            spec = TARGETS[model_target]
            actual_inputs = x[:, :len(DRIVE)] if target == ARRIVAL_SOC else x
            scale = 1.0
            if spec.transform == "provider_minutes":
                scale = x[:, 1]
            elif spec.transform == "nominal_pack_kwh":
                scale = x[:, 0] * self._metadata["nominal_wh_per_km"] / 1000
            estimator = self._models.get(model_target)
            baseline = self._metadata["targets"][model_target]["baseline_value"]
            if estimator is None:
                values = _predict_numeric(None, model_target, actual_inputs, scale, baseline)
            else:
                with _NATIVE_PREDICT_LOCK, self._threadpools.limit(limits=1):
                    values = _predict_numeric(estimator, model_target, actual_inputs, scale, baseline)
            if target == ARRIVAL_SOC:
                values = np.maximum(0.0, x[:, -2] - 100 * values / x[:, -1])
            return values.tolist()
        except Exception as exc:
            raise ValueError(f"Invalid prediction for {target}: {exc}") from exc


def load_bundle(path):
    """Load a known-trusted local directory. Checksums verify integrity, not authenticity."""
    try:
        path = Path(path)
        metadata = json.loads((path / "bundle.json").read_bytes())
        if metadata.get("schema") == REGIONAL_SCHEMA:
            return load_regional_bundle(path, metadata)
        _validate_metadata(metadata)
        selection_bytes = (path / "selection.json").read_bytes()
        _require(hashlib.sha256(selection_bytes).hexdigest() == metadata["hashes"]["selection.json"],
                 "Frozen selection checksum mismatch")
        selection = json.loads(selection_bytes)
        expected_selection = {name: target["selected"] for name, target in metadata["targets"].items()}
        _require(selection["selection_split"] == "validation" and selection["selected"] == expected_selection,
                 "Bundle and frozen selection disagree")
        model_bytes = (path / "models.joblib").read_bytes()
        _require(hashlib.sha256(model_bytes).hexdigest() == metadata["hashes"]["models.joblib"],
                 "Estimator checksum mismatch")
        import joblib

        models = joblib.load(io.BytesIO(model_bytes))
        selected = {name for name, choice in expected_selection.items()
                    if choice not in {"baseline", "derived_from_energy"}}
        _require(type(models) is dict and set(models) == selected, "Estimator registry does not match selection")
        for name, model in models.items():
            method = "predict_proba" if name == AVAILABILITY else "predict"
            _require(callable(getattr(model, method, None))
                     and getattr(model, "n_features_in_", None) == len(TARGETS[name].features),
                     f"Estimator feature schema mismatch: {name}")
            if name == AVAILABILITY:
                _require(list(getattr(model, "classes_", ())) == [0, 1],
                         "Unexpected availability class order")
        return SimulationPredictor(metadata, models)
    except Exception as exc:
        raise ValueError(f"Cannot load simulation bundle: {exc}") from exc
