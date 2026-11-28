"""Contract and metric checks with no synthetic generation, fit or provider calls."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
import pytest
from threadpoolctl import threadpool_info

from services.ai.simulation.contracts import ARRIVAL_SOC, AVAILABILITY, DRIVE_TIME, ENERGY
from services.ai.simulation.evaluation import classification, regression, reserve_analysis
from services.ai.simulation.inference import load_bundle


def test_inference_import_has_no_training_side_effects():
    completed = subprocess.run(
        [sys.executable, "-B", "-c",
         "import sys; import services.ai.simulation.inference; "
         "assert not {'services.ai.simulation.training', 'services.ai.simulation.evaluation', "
         "'services.ai.simulation.dataset', 'sklearn'} & set(sys.modules)"],
        check=False, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr


def test_zero_and_undefined_metrics_are_explicit():
    zero = np.array([0., 0.])
    assert regression(zero, zero)["smape_pct"] == 0
    assert regression(zero, zero)["r2"] is None
    assert regression(zero[:0], zero[:0])["mae"] is None
    scores = classification(np.array([0, 0]), np.array([0., .2]))
    assert scores["precision"] is None
    assert scores["recall"] is None
    assert scores["average_precision"] is None
    assert scores["roc_auc"] is None
    assert scores["brier"] == pytest.approx(.02)


def test_reserve_analysis_includes_incomplete_legs_and_false_safe_errors():
    public_inputs = {"departure_soc_pct": 50, "usable_battery_kwh_assumption": 40, "reserve_soc_pct": 15}
    result = reserve_analysis([public_inputs, public_inputs], np.array([22., 4.]), np.array([8., 4.]))
    assert result["actual_incomplete"] == result["false_safe"] == result["predicted_complete_when_incomplete"] == 1
    assert result["completed_soc"]["rows"] == 1


def test_missing_bundle_is_value_error(tmp_path):
    with pytest.raises(ValueError, match="Cannot load simulation bundle"):
        load_bundle(tmp_path / "missing")


@pytest.fixture(scope="module")
def real_bundle():
    value = os.getenv("VOLTPATH_VERIFIED_BUNDLE")
    if value is None:
        pytest.skip("Provide VOLTPATH_VERIFIED_BUNDLE for the reload and contract checks")
    path = Path(value)
    return path, load_bundle(path)


def test_real_shared_bundle_and_physical_soc_identity(real_bundle):
    _, predictor = real_bundle
    public = predictor.metadata
    support = public["support"]
    assert public["simulation_only"] is True
    assert public["reference_release"] == "2026-11-28.1"
    assert len(support["stations"]) == 21
    assert len(support["directed_legs"]) == 34
    assert support["vehicle_ids"] == ["tata-nexon-ev-45-india"]
    row = support["directed_legs"][0] | {
        "vehicle_id": support["vehicle_ids"][0], "hour_ist": 5, "weekend": False,
        "rain_scenario": False, "ambient_c": 26, "payload_kg": 150, "hvac_kw": .6,
        "departure_soc_pct": 80, "usable_battery_kwh_assumption": 42,
    }
    predicted = predictor.predict(DRIVE_TIME, [row])
    assert len(predicted) == 1 and predicted[0] > 0
    assert predictor.predict(DRIVE_TIME, [dict(reversed(list(row.items())))]) == predicted
    energy, = predictor.predict(ENERGY, [row])
    assert predictor.predict(ARRIVAL_SOC, [row]) == pytest.approx([max(0, 80 - 100 * energy / 42)])
    public["support"]["vehicle_ids"].append("other")
    with pytest.raises(ValueError, match="vehicle"):
        predictor.predict(DRIVE_TIME, [row | {"vehicle_id": "other"}])
    for overrides in ({"leg_to": "other"}, {"road_provider": "mapbox"}, {"provider_minutes": row["provider_minutes"] + 1}):
        with pytest.raises(ValueError, match="OSRM reference leg"):
            predictor.predict(DRIVE_TIME, [row | overrides])
    for overrides in ({"rain_scenario": 1}, {"hour_ist": 5.5}, {"payload_kg": float("inf")},
                      {"ambient_c": float("nan")}, {"ambient_c": 41}, {"hvac_kw": None}, {"weekend": "false"}):
        with pytest.raises(ValueError):
            predictor.predict(DRIVE_TIME, [row | overrides])
    with pytest.raises(ValueError, match="Unsupported simulation target"):
        predictor.predict("unknown", [])
    assert predictor.predict(DRIVE_TIME, []) == []


def test_real_station_probability_and_scope(real_bundle):
    _, predictor = real_bundle
    support = predictor.metadata["support"]
    station_id, station = next(iter(support["stations"].items()))
    row = station | {"station_id": station_id, "vehicle_id": support["vehicle_ids"][0],
                     "arrival_hour_ist": 18, "weekend": True}
    probability, = predictor.predict(AVAILABILITY, [row])
    assert 0 <= probability <= 1
    with pytest.raises(ValueError, match="station"):
        predictor.predict(AVAILABILITY, [row | {"station_id": "unknown"}])
    with pytest.raises(ValueError, match="equipment"):
        predictor.predict(AVAILABILITY, [row | {"listed_ccs2_plugs": 1 if row["listed_ccs2_plugs"] != 1 else 2}])


def test_real_corruption_rejected_before_deserializing(real_bundle, tmp_path, monkeypatch):
    path, _ = real_bundle
    for filename in ("bundle.json", "selection.json", "models.joblib"):
        shutil.copyfile(path / filename, tmp_path / filename)

    def fail_load(*_):
        pytest.fail("Corrupt bundle reached pickle deserialization")

    monkeypatch.setattr("services.ai.simulation.inference.joblib.load", fail_load)
    good_metadata = json.loads((tmp_path / "bundle.json").read_bytes())
    metadata = json.loads((tmp_path / "bundle.json").read_bytes())
    metadata["targets"][ENERGY]["features"].reverse()
    (tmp_path / "bundle.json").write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match="target contract"):
        load_bundle(tmp_path)
    (tmp_path / "bundle.json").write_text(json.dumps(good_metadata))

    selection_path = tmp_path / "selection.json"
    selection = json.loads(selection_path.read_bytes())
    selection["selected"][ENERGY] = "unsupported"
    selection_path.write_text(json.dumps(selection))
    with pytest.raises(ValueError, match="selection checksum"):
        load_bundle(tmp_path)
    metadata = good_metadata | {"hashes": good_metadata["hashes"] |
                                {"selection.json": hashlib.sha256(selection_path.read_bytes()).hexdigest()}}
    (tmp_path / "bundle.json").write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match="selection disagree"):
        load_bundle(tmp_path)

    shutil.copyfile(path / "selection.json", selection_path)
    (tmp_path / "bundle.json").write_text(json.dumps(good_metadata))
    (tmp_path / "models.joblib").write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="Estimator checksum"):
        load_bundle(tmp_path)


@pytest.mark.parametrize("timestamp", [
    None, "", 20261129, "date pending", "2026-11-29", "2026-11-29T01:07:00",
    "2026-02-30T01:07:00Z", "2026-11-29T25:07:00Z", "2026-11-29T01:07:00+05:60",
])
def test_real_invalid_creation_timestamp_fails_before_model_load(real_bundle, timestamp, tmp_path):
    _, predictor = real_bundle
    metadata = predictor.metadata
    metadata["created_at"] = timestamp
    (tmp_path / "bundle.json").write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match="created_at must be a valid timezone-aware ISO timestamp"):
        load_bundle(tmp_path)


@pytest.mark.parametrize("timestamp", ["2026-11-29T01:07:00Z", "2026-11-29T01:07:00.42+05:30"])
def test_real_timezone_offsets_are_accepted(real_bundle, timestamp, tmp_path):
    source, predictor = real_bundle
    metadata = predictor.metadata
    metadata["created_at"] = timestamp
    (tmp_path / "bundle.json").write_text(json.dumps(metadata))
    for name in ("selection.json", "models.joblib"):
        shutil.copyfile(source / name, tmp_path / name)
    assert load_bundle(tmp_path).metadata["created_at"] == timestamp


def test_real_inference_caps_native_threads_and_restores_them(real_bundle, monkeypatch):
    _, predictor = real_bundle
    support = predictor.metadata["support"]
    row = support["directed_legs"][0] | {
        "vehicle_id": support["vehicle_ids"][0], "hour_ist": 18, "weekend": False,
        "rain_scenario": False, "ambient_c": 26, "payload_kg": 150, "hvac_kw": .6,
    }
    estimator = predictor._models[DRIVE_TIME]
    predict = estimator.predict
    observed = []

    def record_native_threads(features):
        observed.extend(threadpool_info())
        return predict(features)

    monkeypatch.setattr(estimator, "predict", record_native_threads)
    before = threadpool_info()
    assert predictor.predict(DRIVE_TIME, [row])[0] > 0
    assert observed
    assert all(pool["num_threads"] == 1 for pool in observed)
    assert threadpool_info() == before
