import json
from datetime import UTC, datetime, timedelta

import pytest

from services.data_service.main import station_by_id
from services.platform.station_observations import station_observations

# All operator identifiers and prices below are test fixtures.
NOW = datetime(2026, 11, 28, 4, tzinfo=UTC)
EVIDENCE = {"sourceRef": "fixture:operator-export:42", "observedAt": NOW.isoformat(),
            "retrievedAt": NOW.isoformat()}
ROW = {
    "operator": "Test operator", "locationId": "L1", "evseId": "E1",
    "connectorId": "1", "connectorType": "CCS2",
    "availability": {**EVIDENCE, "status": "occupied"},
    "tariff": {**EVIDENCE, "effectiveFrom": NOW.isoformat(),
               "validUntil": (NOW + timedelta(days=1)).isoformat(), "currency": "INR",
               "charges": [{"amount": 10, "unit": "kWh"}, {"amount": 2, "unit": "session"}],
               "taxTreatment": "excluded", "feeCoverage": "unknown", "paymentPlan": "walk-in"},
}


@pytest.fixture
def snapshot(monkeypatch, tmp_path):
    path = tmp_path / "snapshot.json"
    monkeypatch.setenv("STATION_OBSERVATIONS_PATH", str(path))
    path.write_text(json.dumps({"ocm-308879": [ROW]}))
    return path


def detail(now=NOW):
    return station_observations("ocm-308879", now)["connectors"][0]


def test_synthetic_station_cannot_resolve_observations(monkeypatch):
    monkeypatch.setenv("STATION_OBSERVATIONS_PATH", "/this-path-must-not-be-read")
    observation = station_observations("ocm-479129", synthetic=True)
    assert observation == {
        "mapping": "unknown", "availability": {"state": "unknown"},
        "tariff": {"state": "unknown"}, "connectors": [],
    }


def test_detail_uses_canonical_station_and_preserves_unknown_conditions(snapshot):
    response = station_by_id("zeon-kolar-highway-star")
    assert response["station"]["id"] == "ocm-308879"
    assert response["station"]["availabilityState"] == "unknown"
    assert response["station"]["availablePorts"] is None
    assert "basePricePerKwh" not in response["station"]
    assert "liveStatus" not in response["station"]
    assert response["observations"]["mapping"] == "mapped"
    assert station_by_id("nonexistent-station") == {"station": None}


def test_freshness_and_expiry_are_independent(snapshot):
    connector = detail()
    assert connector["availability"]["status"] == "occupied"
    assert connector["tariff"]["charges"] == ROW["tariff"]["charges"]
    boundary = detail(NOW + timedelta(minutes=5))
    assert boundary["availability"]["state"] == "unknown" and boundary["availability"]["reason"] == "stale"
    assert "status" not in boundary["availability"]
    assert boundary["tariff"]["state"] == "verified"
    expired = detail(NOW + timedelta(days=1))["tariff"]
    assert expired["state"] == "unknown" and expired["reason"] == "stale" and "charges" not in expired


@pytest.mark.parametrize("field,value", [
    ("sourceRef", ""), ("observedAt", "2026-11-28"), ("status", "unknown code"),
    ("retrievedAt", (NOW + timedelta(seconds=1)).isoformat()),
])
def test_invalid_availability_preserves_tariff(snapshot, field, value):
    row = {**ROW, "availability": {**ROW["availability"], field: value}}
    snapshot.write_text(json.dumps({"ocm-308879": [row]}))
    assert detail()["availability"]["state"] == "unknown"
    assert detail()["tariff"]["state"] == "verified"


def test_unconfigured_unreadable_unmapped_and_conflicting(snapshot, monkeypatch):
    assert station_observations("unmapped")["mapping"] == "unknown"
    snapshot.write_text(json.dumps({"ocm-308879": [ROW, ROW]}))
    assert station_observations("ocm-308879")["connectors"] == []
    snapshot.write_text("{")
    assert station_by_id("ocm-308879")["observations"]["reason"] == "invalid_snapshot"
    monkeypatch.delenv("STATION_OBSERVATIONS_PATH")
    observations = station_by_id("ocm-308879")["observations"]
    assert observations["mapping"] == "unknown" and observations["connectors"] == []
    assert observations["availability"] == observations["tariff"] == {"state": "unknown"}


def test_listing_verification_is_independent_of_operational_evidence(monkeypatch):
    monkeypatch.delenv("STATION_OBSERVATIONS_PATH", raising=False)
    response = station_by_id("zeon-kolar-highway-star")
    station = response["station"]
    assert station["verified_at"] == station["sourceVerifiedAt"] == "2025-03-04T03:29:00Z"
    assert station["listingEvidence"][0]["checkedAt"] != station["verified_at"]
    assert response["observations"]["mapping"] == "unknown"
    assert response["planningPriceBasis"] == "historical_source"
