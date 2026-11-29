from copy import deepcopy
import asyncio
import json
from tempfile import TemporaryDirectory

import pytest

from services.api_gateway.main import app


@pytest.fixture
def client(monkeypatch):
    with TemporaryDirectory() as folder:
        monkeypatch.setenv("VOLTPATH_TELEMETRY_DIR", folder)
        yield request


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
    {"consent": False}, {"consent": 1}, {"consent": 1.0}, {"startSoc": 101}, {"distanceKm": None},
    {"cargoLoadKg": -1},
    {"arrivedAt": "2026-11-29T07:00:00+05:30"},
    {"departedAt": "2026-11-29T08:00:00"},
    {"phone": "1234567890"}, {"source": "synthetic"},
    {"chargingStartedAt": "2026-11-29T09:00:00+05:30"},
    {"actualDrivingEnergyKwh": 12, "drivingEnergyInstrument": None},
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


def test_existing_clients_can_omit_cargo_load(client):
    payload = sample()
    del payload["cargoLoadKg"]
    status, response = client("POST", "/measured-trips", payload)
    assert status == 201, response
    assert response["data"]["cargoLoadKg"] is None
