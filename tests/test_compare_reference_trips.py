"""Offline checks of the published-reference comparison and its refusal paths."""

import csv
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.compare_reference_trips import CSV, PROFILES, compare, load_rows, render

ROOT = Path(__file__).resolve().parents[1]


def write_csv(path, rows, fields=None):
    fields = fields or list(rows[0])
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        writer.writerows(rows)


def test_end_to_end_report_runs_offline(tmp_path):
    output = tmp_path / "report.md"
    result = subprocess.run(
        [sys.executable, "-m", "scripts.compare_reference_trips", "--csv", str(CSV),
         "--profiles", str(PROFILES), "--output", str(output)],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    report = output.read_text(encoding="utf-8")
    assert str(output) in result.stdout
    assert "Comparison against published road tests" in report
    assert "published figures (not our measurements)" in report.lower()
    assert "| physics |" in report and "| regional ridge |" in report and "| hybrid residual |" in report
    assert "skipped: usable battery kWh and direct energy figure unpublished" in report
    assert "No pooled average" in report
    for prohibited in ("validated", "accuracy", "error rate", "measured trip result"):
        assert prohibited not in report.lower()


def test_missing_required_column_fails_clearly(tmp_path):
    row = load_rows()[0]
    path = tmp_path / "trips.csv"
    write_csv(path, [{key: value for key, value in row.items() if key != "source_url"}],
              [key for key in row if key != "source_url"])
    with pytest.raises(ValueError, match="missing required columns: source_url"):
        load_rows(path)


def test_missing_or_non_https_source_fails_clearly(tmp_path):
    row = load_rows()[0]
    path = tmp_path / "trips.csv"
    for url in ("", "http://example.com/test", "not-a-url"):
        write_csv(path, [dict(row, source_url=url)])
        with pytest.raises(ValueError, match="published https source URL"):
            load_rows(path)


def test_unknown_vehicle_spec_skips_without_loading_models():
    row = load_rows()[0]
    profile = {"planningAssumptions": {"netConsumptionWhPerKm": {"value": None}},
               "specifications": {"manufacturerUsableBatteryKwh": {"value": None}}}
    result = compare([row], {row["vehicle_profile_id"]: profile})
    assert result[0]["models"] == {}
    assert "required vehicle net-consumption specification unknown" in render(result)


def test_battery_percentage_is_not_pack_energy_when_usable_capacity_unknown():
    row = load_rows()[1]
    profile = {"planningAssumptions": {"netConsumptionWhPerKm": {"value": 156}},
               "specifications": {"manufacturerUsableBatteryKwh": {"value": None}}}
    result = compare([row], {row["vehicle_profile_id"]: profile})
    assert result[0]["models"] == {}
    assert result[0]["skip"] == "usable battery kWh and direct energy figure unpublished"
