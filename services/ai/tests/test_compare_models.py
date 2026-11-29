import json
import sqlite3

import pytest

from scripts.compare_models import HOLDOUT_SEED, _measured_gate, render_markdown
from services.ai.simulation.train_hybrid_energy import SEEDS


def test_simulated_holdout_seed_is_not_train_or_calibration():
    assert HOLDOUT_SEED not in SEEDS.values()


def test_measured_gate_rejects_non_table_and_unmatched_rows(tmp_path):
    text = tmp_path / "rows.json"
    text.write_text(json.dumps([{"source": "measured", "consent": True}]))
    with pytest.raises(ValueError, match="database"):
        _measured_gate(text)
    database = tmp_path / "trips.sqlite"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE measured_trips (trip_json TEXT)")
        connection.execute("INSERT INTO measured_trips VALUES (?)", (
            json.dumps({"source": "measured", "consent": True, "actualDrivingEnergyKwh": 8}),
        ))
    with pytest.raises(ValueError, match="frozen per-leg plans"):
        _measured_gate(database)


def test_report_renderer_labels_simulated_evidence():
    example = {"holdoutRows": 1, "holdoutSeed": HOLDOUT_SEED, "priorAudit": "Simulated audit.",
               "models": {"hybrid_residual": {"energyMaeKwh": 1.0, "driveMaeMinutes": 2.0,
                 "energyIntervalCoverage": 0.9, "energyIntervalMeanWidthKwh": 3.0,
                 "reserveMisses": 0, "predictedFeasible": 1, "fallbackCount": 0}},
               "groups": {}}
    rendered = render_markdown(example)
    assert "Simulated VoltPath model comparison" in rendered
    assert "No measured trip was scored" in rendered
