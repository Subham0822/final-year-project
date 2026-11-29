from copy import deepcopy
import asyncio
import json
import sqlite3
from tempfile import TemporaryDirectory

import pytest

from services.api_gateway.main import app
from services.platform import telemetry


UNKNOWN_PLAN = "00000000-0000-4000-8000-000000000001"


@pytest.fixture
def client(monkeypatch):
    with TemporaryDirectory() as folder:
        monkeypatch.setenv("VOLTPATH_TELEMETRY_DIR", folder)
        plan_id = save_plan(monkeypatch)

        def request_with_plan(method, path, payload=None):
            if method == "POST" and path == "/measured-trips":
                payload = {"recommendationId": plan_id, **payload}
            return request(method, path, payload)

        yield request_with_plan


def save_plan(monkeypatch, created_at="2026-11-29T02:29:59+00:00"):
    with monkeypatch.context() as clock:
        clock.setattr(telemetry, "_now_iso", lambda: created_at)
        return telemetry.log_recommendation({}, {
            "bestRoute": {"id": "direct-route"}, "alternatives": [{"id": "one-stop-route"}],
        })


def request(method, path, payload=None):
    body = b"" if payload is None else json.dumps(payload).encode()
    messages = []

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        messages.append(message)

    async def call():
        await app({
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
            "method": method, "scheme": "http", "path": path, "raw_path": path.encode(),
            "query_string": b"", "root_path": "", "headers": [(b"content-type", b"application/json")],
            "client": ("test", 0), "server": ("test", 80),
        }, receive, send)

    asyncio.run(call())
    return (next(message["status"] for message in messages if message["type"] == "http.response.start"),
            json.loads(b"".join(message.get("body", b"") for message in messages
                            if message["type"] == "http.response.body")))


def sample():
    return {
        "consent": True, "vehicleModel": "tata-nexon-ev-45-india", "routeId": "one-stop-route",
        "departedAt": "2026-11-29T08:00:00+05:30", "arrivedAt": "2026-11-29T11:00:00+05:30",
        "startSoc": 80, "endSoc": 42, "distanceKm": 130,
        "actualDrivingEnergyKwh": 18.3, "drivingEnergyInstrument": "trip_computer", "drivingEnergyUnit": "kWh",
        "energyAddedKwh": 0, "chargingStartedAt": None, "chargingEndedAt": None,
        "waitMinutes": 0, "amountPaidInr": 0, "stationId": None,
        "ambientC": 31, "acOn": True, "passengerCount": 2, "cargoLoadKg": 24,
    }


@pytest.mark.parametrize("vehicle_model", ["tata-nexon-ev-30-india", "tata-nexon-ev-45-india"])
def test_dummy_trip_submit_and_readback_are_isolated(client, monkeypatch, vehicle_model):
    status, submitted = client("POST", "/measured-trips", sample() | {"vehicleModel": vehicle_model})
    assert status == 201, submitted
    record = submitted["data"]
    assert record["source"] == "measured"
    assert record["usable"] is True and record["exclusionReasons"] == []
    assert record["plannedAt"] == "2026-11-29T02:29:59+00:00"
    assert record["routeId"] == "one-stop-route"
    with sqlite3.connect(telemetry._storage_file()) as connection:
        stored, plan_id = connection.execute("""
            SELECT trip_json, recommendations.id
            FROM measured_trips
            JOIN recommendations ON recommendations.id = json_extract(trip_json, '$.recommendationId')
            WHERE measured_trips.id = ?
        """, (record["id"],)).fetchone()
    assert json.loads(stored) == record
    assert record["recommendationId"] == plan_id
    assert record["vehicleModel"] == vehicle_model
    assert record["actualDrivingEnergyKwh"] == 18.3
    assert record["drivingEnergyInstrument"] == "trip_computer"
    assert record["drivingEnergyUnit"] == "kWh"
    assert record["cargoLoadKg"] == 24
    assert record["energyAddedKwh"] == record["waitMinutes"] == record["amountPaidInr"] == 0
    assert record["stationId"] is None
    assert record["departedAt"].endswith("+05:30")
    status, readback = client("GET", f'/measured-trips/{record["id"]}')
    assert status == 200
    assert readback["data"] == record
    assert "name" not in record and "phone" not in record and "numberPlate" not in record
    assert client("GET", "/measured-trips/not-a-record")[0] == 404
    with TemporaryDirectory() as other_storage:
        monkeypatch.setenv("VOLTPATH_TELEMETRY_DIR", other_storage)
        assert client("GET", f'/measured-trips/{record["id"]}')[0] == 404


@pytest.mark.parametrize("changes", [
    {"consent": False}, {"consent": 1}, {"consent": 1.0}, {"startSoc": 101}, {"distanceKm": -1},
    {"cargoLoadKg": -1},
    {"arrivedAt": "2026-11-29T07:00:00+05:30"},
    {"departedAt": "2026-11-29T08:00:00"},
    {"phone": "1234567890"}, {"source": "synthetic"},
    {"chargingStartedAt": "2026-11-29T07:00:00+05:30"},
    {"chargingStartedAt": "2026-11-29T10:00:00+05:30", "chargingEndedAt": "2026-11-29T09:00:00+05:30"},
    {"charged": False, "energyAddedKwh": 3},
    {"startOdometerKm": 100, "endOdometerKm": 50},
    {"drivingEnergyUnit": "Wh"},
    {"drivingEnergyInstrument": "charger_receipt"},
])
def test_missing_consent_invalid_core_and_pii_are_rejected(client, changes):
    payload = deepcopy(sample()) | changes
    status, response = client("POST", "/measured-trips", payload)
    assert status == 400, response


@pytest.mark.parametrize("vehicle_model", ["Example Driver", "Nexon.ev 45", "custom-ccs2", "constructor"])
def test_unsupported_vehicle_model_is_rejected_without_echoing_input(client, vehicle_model):
    payload = sample() | {"vehicleModel": vehicle_model}
    status, response = client("POST", "/measured-trips", payload)
    assert status == 400
    assert response["data"] is None
    assert "Choose a supported pilot vehicle model" in response["error"]
    assert vehicle_model not in response["error"]


def test_unknown_driving_energy_stays_null(client):
    payload = sample() | {"actualDrivingEnergyKwh": None, "drivingEnergyInstrument": None,
                          "drivingEnergyUnit": None, "energyAddedKwh": 12}
    status, response = client("POST", "/measured-trips", payload)
    assert status == 201, response
    record = response["data"]
    assert record["actualDrivingEnergyKwh"] is None
    assert record["drivingEnergyInstrument"] is None
    assert record["drivingEnergyUnit"] is None
    assert record["energyAddedKwh"] == 12
    assert record["usable"] is False
    assert "missingChargingField:stationId" in record["exclusionReasons"]


def test_existing_clients_can_omit_cargo_load(client):
    payload = sample()
    del payload["cargoLoadKg"]
    status, response = client("POST", "/measured-trips", payload)
    assert status == 201, response
    assert response["data"]["cargoLoadKg"] is None


def test_requires_persisted_plan_and_route_membership(client):
    assert request("POST", "/measured-trips", sample())[0] == 400
    assert client("POST", "/measured-trips", sample() | {"recommendationId": "not-a-plan"})[0] == 400
    status, response = client("POST", "/measured-trips", sample() | {"recommendationId": UNKNOWN_PLAN})
    assert status == 404 and response["error"] == "Saved plan not found"
    status, response = client("POST", "/measured-trips", sample() | {"routeId": "other-route"})
    assert status == 400 and response["error"] == "Selected route does not belong to the saved plan"
    assert client("GET", "/analytics")[1]["data"]["measuredTripPilot"] == {"savedTrips": 0, "usableTrips": 0}


@pytest.mark.parametrize("created_at", ["2026-11-29T02:30:00+00:00", "2026-11-29T08:00:01+05:30",
                                       "2026-11-29T12:00:00+05:30"])
def test_rejects_plans_saved_at_or_after_departure(client, monkeypatch, created_at):
    plan_id = save_plan(monkeypatch, created_at)
    status, response = client("POST", "/measured-trips", sample() | {"recommendationId": plan_id})
    assert status == 400 and "created before actual departure" in response["error"]
    assert client("GET", "/analytics")[1]["data"]["measuredTripPilot"] == {"savedTrips": 0, "usableTrips": 0}


def test_pilot_tally_counts_usable_rows_and_retains_partial_and_legacy_rows(client):
    driving_energy_only = sample() | {"startSoc": None, "endSoc": None, "distanceKm": None}
    soc_and_odometer = sample() | {
        "actualDrivingEnergyKwh": None, "drivingEnergyInstrument": None, "drivingEnergyUnit": None,
        "distanceKm": None, "startOdometerKm": 100, "endOdometerKm": 230,
    }
    complete_charging = sample() | {
        "charged": True, "stationId": "station-1", "energyAddedKwh": 12,
        "chargingStartedAt": "2026-11-29T09:00:00+05:30", "chargingEndedAt": "2026-11-29T09:30:00+05:30",
    }
    incomplete = driving_energy_only | {
        "drivingEnergyInstrument": "unknown", "charged": True, "startOdometerKm": 100,
        "chargingStartedAt": "2026-11-29T09:00:00+05:30", "amountPaidInr": None,
    }
    unknown_charging = sample() | {"energyAddedKwh": None}
    for payload, expected_reasons in [
        (driving_energy_only, []), (soc_and_odometer, []), (complete_charging, []),
        (incomplete, ["missingDrivingEnergyOrSocAndDistance", "missingChargingField:stationId",
                      "missingChargingField:chargingEndedAt", "missingChargingField:amountPaidInr"]),
        (unknown_charging, ["unknownChargingStatus"]),
        (unknown_charging | {"charged": False}, []),
    ]:
        status, response = client("POST", "/measured-trips", payload)
        assert status == 201, response
        record = response["data"]
        assert record["exclusionReasons"] == expected_reasons
        assert record["usable"] is (not expected_reasons)
        assert client("GET", f'/measured-trips/{record["id"]}')[1]["data"] == record

    legacy = sample() | {"id": "legacy", "source": "measured"}
    with sqlite3.connect(telemetry._storage_file()) as connection:
        connection.execute("INSERT INTO measured_trips VALUES (?, ?, ?)", ("legacy", "", json.dumps(legacy)))
    assert client("GET", "/measured-trips/legacy")[1]["data"] == legacy
    assert client("GET", "/analytics")[1]["data"]["measuredTripPilot"] == {"savedTrips": 7, "usableTrips": 4}
