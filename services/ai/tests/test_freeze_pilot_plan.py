from datetime import UTC, datetime
import sqlite3

import pytest

from scripts.freeze_pilot_plan import capture
from services.platform import telemetry


@pytest.mark.parametrize("vehicle_code, capacity", [
    ("tata-nexon-ev-30-india", 30), ("tata-nexon-ev-45-india", 45),
])
def test_predeparture_snapshot_captures_three_candidates_without_outcomes(
    tmp_path, monkeypatch, vehicle_code, capacity,
):
    monkeypatch.setenv("VOLTPATH_TELEMETRY_DIR", str(tmp_path))
    monkeypatch.setattr(telemetry, "_now_iso", lambda: "2026-11-29T10:00:00+00:00")
    plan_id = telemetry.log_recommendation({
        "departureTime": "2026-12-01T08:00:00+05:30",
        "vehicle": {"batteryCapacityKwh": capacity, "efficiencyKmPerKwh": 1000 / 150},
    }, {"bestRoute": {
        "id": "route-a", "feasible": True,
        "roadLegs": [{"distanceKm": 100, "providerDriveMinutes": 120,
                      "expectedDepartureAt": "2026-12-01T08:00:00+05:30", "routeSource": "osrm"}],
    }})
    snapshot = capture(tmp_path / "telemetry.sqlite", plan_id, "route-a", vehicle_code,
                       datetime(2026, 11, 29, 11, tzinfo=UTC))
    candidates = snapshot["legs"][0]["candidates"]
    assert set(candidates) == {"physics", "regional_ridge", "hybrid_residual"}
    assert all(candidate["supported"] and candidate["energyKwh"] > 0
               for candidate in candidates.values())
    assert snapshot["plannedAt"] < snapshot["snapshotAt"] < snapshot["plannedDepartureAt"]
    assert snapshot["source"] == "isolated_pretrip_snapshot"
    with sqlite3.connect(tmp_path / "telemetry.sqlite") as connection:
        assert connection.execute("SELECT COUNT(*) FROM measured_trips").fetchone()[0] == 0
    with pytest.raises(ValueError, match="capacity"):
        capture(tmp_path / "telemetry.sqlite", plan_id, "route-a",
                "tata-nexon-ev-45-india" if capacity == 30 else "tata-nexon-ev-30-india",
                datetime(2026, 11, 29, 11, tzinfo=UTC))
    with pytest.raises(ValueError, match="precede planned departure"):
        capture(tmp_path / "telemetry.sqlite", plan_id, "route-a", vehicle_code,
                datetime(2026, 12, 1, 11, tzinfo=UTC))
