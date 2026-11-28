from datetime import UTC, datetime
from pathlib import Path

from scripts.import_ocm_stations import (
    DEFAULT_CONNECTIONS,
    DEFAULT_OPERATORS,
    DEFAULT_STATUSES,
    duplicate_key,
    normalize_station,
    parse_usage_cost,
    quarantine_reason,
)
from services.data_service.main import station_by_id, stations_network_summary
from services.platform.forecasting import forecast_station
from services.platform.repository import get_station, load_dataset_payload, load_stations


def raw_station(**attributes):
    return {
        "ID": 123,
        "AddressInfo": {
            "Title": "Test EV Station",
            "Latitude": 13.1388,
            "Longitude": 78.2094,
            "CountryID": 106,
            "AddressLine1": "Test Highway",
        },
    } | attributes


def normalize(raw):
    return normalize_station(
        raw, DEFAULT_OPERATORS, DEFAULT_CONNECTIONS, DEFAULT_STATUSES,
        datetime(2026, 8, 25, tzinfo=UTC),
    )


def test_tariffs_keep_explicit_units_and_tax_treatment():
    assert parse_usage_cost("Rs.22/-") is None
    assert parse_usage_cost("12–15/kWh") is None
    tariff = parse_usage_cost("INR 22.5/kWh + GST")
    assert tariff["unit"] == "kWh"
    assert tariff["amount"] == 22.5
    assert tariff["taxTreatment"] == "excluded"
    station = normalize(raw_station(UsageCost="₹ 4/min incl GST"))
    assert station["sourceBilling"]["unit"] == "minute"
    assert station["sourceBilling"]["taxTreatment"] == "included"
    assert station["sourcePricePerKwh"] is None


def test_unknown_mobile_and_closed_are_independent_of_listed_equipment():
    raw = raw_station(StatusTypeID=200)
    raw["AddressInfo"]["Title"] = "Mobile EV Charging Service"
    station = normalize(raw)
    assert station["stationType"] == "mobile"
    assert station["catalogStatus"] == "decommissioned"
    assert station["isOperational"] is False
    assert station["connectorTypes"] == []
    assert station["sourcePowerKw"] is None
    assert normalize(raw_station(StatusTypeID=30))["catalogStatus"] == "temporarily_unavailable"
    assert normalize(raw_station())["isOperational"] is None


def test_colocated_hardware_with_different_ratings_stays_distinct():
    first = raw_station(Connections=[{"ConnectionTypeID": 33, "PowerKW": 30, "Quantity": 1}])
    other = raw_station(
        ID=124, Connections=[{"ConnectionTypeID": 33, "PowerKW": 60, "Quantity": 1}],
    )
    assert duplicate_key(first, normalize(first)) != duplicate_key(other, normalize(other))
    assert duplicate_key(first, normalize(first)) == duplicate_key(
        first | {"ID": 125}, normalize(first | {"ID": 125}),
    )
    notes = first | {"Connections": [first["Connections"][0] | {"Comments": "Power Shared"}]}
    assert duplicate_key(first, normalize(first)) != duplicate_key(notes, normalize(notes))
    other_operator_ref = first | {"OperatorsReference": "different EVSE"}
    assert duplicate_key(first, normalize(first)) != duplicate_key(other_operator_ref, normalize(other_operator_ref))
    first["AddressInfo"]["Longitude"] = 11
    assert quarantine_reason(first, normalize(first)) == "outside_india_coordinate_envelope"


def test_bundled_catalog_keeps_aliases_and_supports_existing_dataset_paths(monkeypatch):
    data_dir = Path(__file__).resolve().parents[3] / "data"
    try:
        monkeypatch.setenv("STATION_DATASET_PATH", str(data_dir / "stations.ocm.india.json"))
        load_dataset_payload.cache_clear()
        load_stations.cache_clear()
        alias = station_by_id("ocm-474467")["station"]
        assert alias["id"] == "ocm-474466"
        assert alias["verified_at"] == "2026-01-22T13:43:00Z"
        assert alias["sourceAliases"][0]["sourceVerifiedAt"] == "2026-01-22T13:44:00Z"
        assert alias["equipment"][0]["sourceComments"] == "Power Shared"
        assert get_station("zeon-kolar-highway-star").id == "ocm-308879"
        assert get_station("ocm-301542") is None
        assert get_station("statiq-8337").sourcePowerKw == 180
        assert load_dataset_payload()["metadata"]["isRealtime"] is False
        monkeypatch.setenv("STATION_DATASET_PATH", str(data_dir / "stations.synthetic.json"))
        monkeypatch.setenv("VOLTPATH_ENABLE_STATION_DEMO", "1")
        load_dataset_payload.cache_clear()
        load_stations.cache_clear()
        assert len(load_stations()) == 69
        fixture = get_station("st-delhi-01")
        assert fixture.dataSource == "synthetic"
        summary = stations_network_summary(lat=28.63, lng=77.22, radius_km=10, connector_type="CCS2")
        assert summary["isSynthetic"] is True
        assert summary["live"] is False
        assert summary["provider"] == "Synthetic station fixture"
        assert station_by_id(fixture.id)["planningPriceBasis"] == "synthetic"
        forecast = forecast_station(fixture, datetime(2026, 11, 28, tzinfo=UTC), 0)
        assert forecast["planningPriceBasis"] == "synthetic"
        assert forecast["priceSource"] == "synthetic"
        assert forecast["observedPricePerKwh"] is None
        assert forecast["planningPricePerKwh"] == forecast["currentPricePerKwh"] == 22
    finally:
        load_dataset_payload.cache_clear()
        load_stations.cache_clear()



def test_corridor_evidence_preserves_ocm_equipment_and_distinct_sites():
    balugaon = get_station("ocm-479219")
    assert balugaon.id == get_station("bee-bpcl-balugaon").id == "ocm-479129"
    assert balugaon.operator == "BPCL"
    assert balugaon.fieldProvenance["operator"] == "bee_registry"
    evidence = balugaon.listingEvidence[0]
    assert evidence["coordinates"] == balugaon.coordinates
    assert evidence["equipment"][0]["sourceConnectorLabel"] == "CCS"
    assert balugaon.equipment[0]["sourceConnectorLabel"] == "CCS (Type 2)"
    assert balugaon.equipment[0]["sourceQuantity"] == 2

    regalia = get_station("statiq-4176")
    assert regalia.id == "ocm-479261"
    assert regalia.connectorTypes == ["CCS2", "Type 2"]
    evidence = regalia.listingEvidence[0]
    assert evidence["equipment"][1] == {
        "connectorType": "Type 2", "sourcePowerKw": 7.4, "sourceQuantity": 2,
    }
    registry_only = evidence["additionalEquipmentEvidence"][0]
    assert registry_only["sourceConnectorLabel"] == "Bharat DC-001"
    assert registry_only["sourcePowerKw"] == 15
    assert registry_only["currentEquipmentStatus"] == "unknown"

    assert get_station("ocm-479107").connectorTypes == ["Type 2"]
    assert get_station("statiq-4164").connectorTypes == ["CCS2", "CHAdeMO"]
    assert get_station("statiq-7130") is None
