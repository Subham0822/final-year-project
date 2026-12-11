import hashlib
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi import HTTPException

from services.forecasting_service import main as forecasting
from services.platform import domain, routing
from services.platform.models import TripRequest
from services.platform.repository import load_dataset_payload, load_stations
from services.platform.tests.offline_osrm import offline_osrm
from services.platform.tests.test_ev_offline_regression import _request, _station
from services.routing_service import main as service


@pytest.fixture
def isolate_catalog():
    load_dataset_payload.cache_clear()
    load_stations.cache_clear()
    yield
    load_dataset_payload.cache_clear()
    load_stations.cache_clear()


def test_synthetic_catalog_cannot_pass_as_normal(tmp_path, monkeypatch, isolate_catalog):
    fixture = Path(__file__).resolve().parents[3] / "data" / "stations.synthetic.json"
    renamed = tmp_path / "approved-india.json"
    renamed.write_bytes(fixture.read_bytes())
    monkeypatch.setenv("STATION_DATASET_PATH", str(renamed))
    monkeypatch.delenv("VOLTPATH_ENABLE_STATION_DEMO", raising=False)
    with pytest.raises(ValueError, match="fixtures require"):
        load_dataset_payload()
    monkeypatch.setenv("VOLTPATH_ENABLE_STATION_DEMO", "1")
    assert load_dataset_payload()["metadata"]["isSynthetic"] is True
    assert all(station.dataSource == "synthetic" for station in load_stations())
    with pytest.raises(HTTPException) as exc:
        service.route_recommend(_request())
    assert exc.value.status_code == 400


def test_custom_normal_catalog_requires_matching_digest(tmp_path, monkeypatch, isolate_catalog):
    bundled = Path(__file__).resolve().parents[3] / "data" / "stations.india.json"
    custom = tmp_path / "candidate.json"
    custom.write_bytes(bundled.read_bytes())
    monkeypatch.setenv("STATION_DATASET_PATH", str(custom))
    monkeypatch.delenv("STATION_DATASET_APPROVED_SHA256", raising=False)
    with pytest.raises(ValueError, match="reviewed SHA-256"):
        load_dataset_payload()
    digest = hashlib.sha256(custom.read_bytes()).hexdigest()
    monkeypatch.setenv("STATION_DATASET_APPROVED_SHA256", digest)
    assert load_dataset_payload()["metadata"]["catalogSha256"] == digest
    assert load_stations()


def test_posted_quote_requires_complete_fees_connector_and_session_window():
    request = _request()
    arrival = domain.parse_datetime(request.departureTime)
    station = _station()
    quote = {
        "connectorType": "CCS2", "sourceUrl": "https://operator.example/tariff",
        "paymentPlan": "public", "currency": "INR", "taxTreatment": "included",
        "feeCoverage": "complete", "inrPerKwh": 18, "sessionFeeInr": 25,
        "parkingFeeInr": 10, "idleFeeInrPerMinute": 0, "effectiveFrom": arrival.isoformat(),
        "validUntil": (arrival + timedelta(hours=2)).isoformat(),
    }
    station["postedTariffs"] = [quote]
    stop = routing.charge_for_leg(request, station, 20, 40, None, arrival)
    assert stop["costBasis"] == "posted_quote"
    assert stop["chargingCost"] == round((stop["departureSoc"] - 20) / 100
                                         * request.vehicle.batteryCapacityKwh / .90 * 18 + 35, 2)
    assert stop["waitMinutes"] is None
    for invalid in ({"connectorType": "Type 2"}, {"feeCoverage": "unknown"},
                    {"idleFeeInrPerMinute": 2}, {"validUntil": (arrival + timedelta(minutes=1)).isoformat()},
                    {"validUntil": arrival.isoformat()}):
        station["postedTariffs"] = [{**quote, **invalid}]
        assert routing.charge_for_leg(request, station, 20, 40, None, arrival)["chargingCost"] is None
    request.assumedPriceInrPerKwh = 20
    request.assumedWaitMinutesPerStop = 0
    stop = routing.charge_for_leg(request, station, 20, 40, None, arrival)
    assert stop["costBasis"] == "user_assumption"
    assert stop["waitBasis"] == "user_assumption"
    assert stop["waitMinutes"] == 0


def test_normal_planner_can_show_reproducible_synthetic_wait_and_missing_price():
    request = _request()
    request.syntheticWaitPrice = True
    station = _station()
    arrival = domain.parse_datetime(request.departureTime)
    first = routing.charge_for_leg(request, station, 20, 40, None, arrival)
    second = routing.charge_for_leg(request, station, 20, 40, None, arrival)
    assert first == second
    assert first["waitBasis"] == first["costBasis"] == "simulated"
    assert 0 <= first["waitMinutes"] <= 45
    assert first["chargingCost"] > 0
    assert first["availabilityState"] == "unknown"

    request.syntheticWaitPrice = False
    unknown = routing.charge_for_leg(request, station, 20, 40, None, arrival)
    assert unknown["waitMinutes"] is None
    assert unknown["chargingCost"] is None


def test_public_osrm_is_unpinned_and_offline_cannot_call_network(monkeypatch):
    monkeypatch.setattr(domain, "OSRM_URL", "https://router.project-osrm.org")
    monkeypatch.setattr(domain, "OSRM_DATA_VERSION", "pretend-version")
    assert domain.routing_provenance("osrm")["versionStatus"] == "unpinned"
    assert domain.routing_provenance("osrm")["dataVersion"] is None
    monkeypatch.setattr(domain, "ROUTING_PROVIDER", "offline")
    monkeypatch.setattr(domain.urllib.request, "urlopen", lambda *args, **kw: pytest.fail("Offline called network"))
    origin, end = {"lat": 12.9, "lng": 77.6}, {"lat": 20.3, "lng": 85.8}
    segment = domain.route_segment(origin, end, 12)
    assert segment == domain.route_segment(origin, end, 12)
    assert segment["source"] == "heuristic"
    assert "providerDriveMinutes" not in segment


def test_offline_bengaluru_bhubaneswar_with_explicit_demo(monkeypatch):
    monkeypatch.setattr(domain, "ROUTING_PROVIDER", "osrm")
    monkeypatch.setattr(service.cache, "get_json", lambda _: None)
    monkeypatch.setattr(service.cache, "set_json", lambda *_: None)
    request = TripRequest(
        origin={"lat": 12.9716, "lng": 77.5946},
        destination={"lat": 20.2961, "lng": 85.8245},
        departureTime="2026-11-28T09:00:00+05:30",
        startingSoc=90, reserveSoc=10,
        vehicle={"batteryCapacityKwh": 75, "efficiencyKmPerKwh": 6.5,
                 "maxChargingPowerKw": 200, "connectorType": "CCS2"},
    )
    from services.platform.tests.test_neural_planner import Models
    model = Models()
    model.predict_roads = lambda roads: [dict(
        durationMinutes=leg["durationMinutes"] * 1.05,
        energyKwh=leg["distanceKm"] * .15, source="gnn_synthetic") for start, end, leg in roads]
    monkeypatch.setattr(service, "planner_models", lambda _: model)
    with offline_osrm():
        result = service.route_recommend(request)
        demo = service.route_recommend(request.model_copy(update={"planningMode": "demo"}))
    assert result["feasible"] is True
    route = result["bestRoute"]
    assert len(route["stops"]) >= 2
    departure_soc = [request.startingSoc, *(stop["departureSoc"] for stop in route["stops"])]
    arrivals = [
        start - 100 * leg["energyEstimateKwh"]["high"] / request.vehicle.batteryCapacityKwh
        for start, leg in zip(departure_soc, route["roadLegs"], strict=True)
    ]
    assert min(arrivals) >= request.reserveSoc
    assert route["minimumArrivalSoc"] == pytest.approx(min(arrivals), abs=0.01)
    assert route["finalSoc"] == pytest.approx(arrivals[-1], abs=0.01)
    assert route["roadProvenance"]["source"] == "osrm"
    assert route["providerDriveMinutes"] == sum(leg["providerDriveMinutes"] for leg in route["roadLegs"])
    assert route["totalChargingCost"] > 0
    assert route["totalWaitMinutes"] == 10 * len(route["stops"])
    assert route["totalTravelMinutes"] > 0
    assert result["assumptions"]["modelPlanningDefaults"]["assumedWaitMinutesPerStop"] == 10
    assert result["liveSnapshot"]["isSimulated"] is False
    assert result["catalogProvenance"]["isSynthetic"] is False
    assert demo["feasible"] is True
    assert demo["liveSnapshot"]["isSimulated"] is True
    assert demo["bestRoute"]["totalChargingCost"] > 0
    station = route["stops"][0]["station"]["id"]
    assert forecasting.resolve_forecast(station, request.departureTime, 0)["forecast"] is None
    simulated = forecasting.resolve_forecast(station, request.departureTime, 0, demo=True)
    assert simulated["isSimulated"] is True
    assert simulated["forecast"]["availablePorts"] >= 0
    assert simulated["forecast"]["labelOrigin"] == "synthetic"
    assert simulated["forecast"]["observedPricePerKwh"] is None
