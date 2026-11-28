from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit

import pytest

from services.platform import domain, routing
from services.platform.tests.offline_osrm import _FakeResponse, clear_route_cache, fake_osrm_payload
from services.platform.tests.test_ev_offline_regression import _request


@pytest.fixture(autouse=True)
def provider_state(monkeypatch):
    clear_route_cache()
    monkeypatch.setattr(domain, "ROUTING_PROVIDER", "osrm")
    monkeypatch.setattr(domain, "MAPBOX_ACCESS_TOKEN", "test-token")
    yield
    clear_route_cache()


def test_osrm_first_and_raw_eta_survives_adjustment(monkeypatch):
    urls = []

    def fetch(url, timeout):
        urls.append(url)
        return _FakeResponse(fake_osrm_payload(url))

    monkeypatch.setattr(domain.urllib.request, "urlopen", fetch)
    request = _request()
    trip = routing.recommend_route(request, [])
    route = trip["bestRoute"]
    assert route["routeSource"] == "osrm"
    assert route["providerDriveMinutes"] == route["roadLegs"][0]["providerDriveMinutes"]
    assert route["totalDriveMinutes"] != round(route["providerDriveMinutes"])
    assert len(urls) == 1 and "/route/v1/driving/" in urls[0]
    assert "test-token" not in urls[0]


def test_mapbox_after_malformed_osrm_and_primary_retries(monkeypatch):
    urls = []

    def fetch(url, timeout):
        urls.append(url)
        payload = fake_osrm_payload(url)
        if len(urls) == 1:
            payload["routes"][0]["geometry"]["coordinates"] = []
        return _FakeResponse(payload)

    monkeypatch.setattr(domain.urllib.request, "urlopen", fetch)
    points = [{"lat": 12.9, "lng": 77.6}, {"lat": 13.1, "lng": 78.2}, {"lat": 13.4, "lng": 79.1}]
    fallback = domain.route_waypoints(points, 8)
    assert fallback["source"] == "mapbox"
    mapbox = urlsplit(urls[1])
    assert mapbox.hostname == "api.mapbox.com"
    assert parse_qs(mapbox.query)["access_token"] == ["test-token"]
    legs = routing._extract_leg_infos(fallback, points, 8)
    assert len(legs) == 2 and all(leg["source"] == "mapbox" for leg in legs)
    assert sum(leg["providerDriveMinutes"] for leg in legs) == pytest.approx(fallback["providerDriveMinutes"])
    assert domain.route_waypoints(points, 8)["source"] == "osrm"
    assert len(urls) == 3


@pytest.mark.parametrize("token, calls", [("test-token", 2), ("", 1)])
def test_provider_failure_returns_preview_without_raw_eta(monkeypatch, token, calls):
    urls = []

    def unavailable(url, timeout):
        urls.append(url)
        raise URLError("offline")

    monkeypatch.setattr(domain, "MAPBOX_ACCESS_TOKEN", token)
    monkeypatch.setattr(domain.urllib.request, "urlopen", unavailable)
    result = routing.recommend_route(_request(), [])
    assert len(urls) == calls
    assert result["feasible"] is False
    assert result["bestRoute"]["routeSource"] == "heuristic"
    assert result["bestRoute"]["providerDriveMinutes"] is None
