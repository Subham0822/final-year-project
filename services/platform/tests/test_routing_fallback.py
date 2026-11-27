import unittest
from datetime import UTC, datetime

from services.platform.forecasting import forecast_station
from services.platform.models import Coordinates, TripRequest, VehicleInput
from services.platform.repository import load_stations
from services.platform.routing import FALLBACK_EXPLANATION, recommend_route
from services.platform.tests.offline_osrm import offline_osrm


def _forecast_resolver(stations_by_id):
    def resolve(station_id: str, offset_minutes: float):
        station = stations_by_id.get(station_id)
        if not station:
            return None
        return forecast_station(station, datetime.now(UTC), offset_minutes)

    return resolve


class RoutingFallbackTests(unittest.TestCase):
    def setUp(self):
        self._offline = offline_osrm()
        self._offline.start()
        self.addCleanup(self._offline.stop)
        self.stations = [station.to_dict() for station in load_stations()]
        self.stations_by_id = {station["id"]: station for station in self.stations}
        self.forecast_resolver = _forecast_resolver(
            {station.id: station for station in load_stations()}
        )

    def _trip(self, origin_lat, origin_lng, dest_lat, dest_lng, starting_soc=88):
        return TripRequest(
            origin=Coordinates(lat=origin_lat, lng=origin_lng),
            destination=Coordinates(lat=dest_lat, lng=dest_lng),
            departureTime=datetime.now(UTC).isoformat(),
            startingSoc=starting_soc,
            reserveSoc=12,
            vehicle=VehicleInput(
                batteryCapacityKwh=60,
                efficiencyKmPerKwh=6.5,
                maxChargingPowerKw=120,
                connectorType="CCS2",
            ),
        )

    def test_long_trip_uses_fallback_when_primary_routing_fails(self):
        request = self._trip(28.6139, 77.209, 18.5204, 73.8567, starting_soc=82)
        result = recommend_route(request, self.stations, self.forecast_resolver)

        self.assertTrue(result["feasible"])
        self.assertTrue(result.get("fallback"))
        self.assertEqual(result.get("reason"), FALLBACK_EXPLANATION)
        self.assertIsNotNone(result["bestRoute"])
        self.assertGreaterEqual(len(result["bestRoute"]["stops"]), 1)
        stop_ids = [stop["station"]["id"] for stop in result["bestRoute"]["stops"]]
        self.assertEqual(len(stop_ids), len(set(stop_ids)))

    def test_short_direct_trip_keeps_primary_routing(self):
        request = self._trip(28.6139, 77.209, 26.9124, 75.7873, starting_soc=90)
        result = recommend_route(request, self.stations, self.forecast_resolver)

        self.assertTrue(result["feasible"])
        self.assertFalse(result.get("fallback"))
        self.assertIsNotNone(result["bestRoute"])

    def test_fallback_route_has_expected_shape(self):
        request = self._trip(23.0225, 72.5714, 13.0827, 80.2707, starting_soc=75)
        result = recommend_route(request, self.stations, self.forecast_resolver)

        self.assertTrue(result["feasible"])
        route = result["bestRoute"]
        self.assertIn("geometry", route)
        self.assertIn("stops", route)
        self.assertIn("totalDistanceKm", route)
        self.assertIn("explanation", route)
        if result.get("fallback"):
            self.assertGreater(len(route["geometry"]), 1)


if __name__ == "__main__":
    unittest.main()
