#!/usr/bin/env python3

import unittest
from unittest.mock import patch
from datetime import datetime, timezone

from services.platform.models import Coordinates, TripRequest, VehicleInput
from services.platform.routing import recommend_route
from services.platform.tests.offline_osrm import offline_osrm


class TestGeometryFallback(unittest.TestCase):
    def setUp(self):
        self._offline = offline_osrm()
        self._offline.start()
        self.addCleanup(self._offline.stop)
        self.departure = datetime.now(timezone.utc).isoformat()
        # Create a request that should produce a direct route (no charging needed)
        self.request = TripRequest(
            origin=Coordinates(lat=28.6139, lng=77.209),
            destination=Coordinates(lat=28.6149, lng=77.210),  # very close
            departureTime=self.departure,
            startingSoc=90,
            reserveSoc=12,
            vehicle=VehicleInput(
                batteryCapacityKwh=60,
                efficiencyKmPerKwh=6.5,
                maxChargingPowerKw=120,
                connectorType="CCS2",
            ),
            simulationScenario="baseline",
            simulateAcUsage=False
        )

    def _create_forecast_resolver(self):
        """Returns a forecast_resolver that returns a fixed forecast for any station."""
        def forecast_resolver(station_id: str, offset_minutes: float):
            # Return a fixed forecast
            return {
                "stationId": station_id,
                "availablePorts": 4,
                "availabilityRatio": 0.9,
                "predictedWaitMinutes": 5,
                "currentPricePerKwh": 20.0,
                "predictedPricePerKwh": 20.0,
                "trafficMultiplier": 1.0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "confidence": 0.9,
                "demandIndex": 0.5,
                "isSimulated": True,
                "forecastSource": "mock",
                "priceSource": "mock",
                "dataFreshness": "mock",
            }
        return forecast_resolver

    def _mock_route_waypoints_empty(self, waypoints, fallback_hour=12):
        """Mock route_waypoints to return empty geometry."""
        return {
            "geometry": [],
            "distanceKm": 0,
            "durationMinutes": 0,
            "source": "osrm"
        }

    def test_direct_route_geometry_fallback(self):
        """Test that when OSRM returns empty geometry, we fall back to straight line."""
        forecast_resolver = self._create_forecast_resolver()
        with patch('services.platform.routing.route_waypoints', side_effect=self._mock_route_waypoints_empty):
            result = recommend_route(self.request, [], forecast_resolver)  # No stations, but we expect direct route to be considered
            # Even with no stations, the direct route should be considered if feasible
            self.assertTrue(result["feasible"])
            self.assertIn("bestRoute", result)
            # The geometry should not be empty
            self.assertGreater(len(result["bestRoute"]["geometry"]), 0)
            # The route source should be "fallback" (since we mocked OSRM to return empty)
            self.assertEqual(result["bestRoute"]["routeSource"], "fallback")
            # The geometry should have at least two points (origin and destination)
            self.assertGreaterEqual(len(result["bestRoute"]["geometry"]), 2)

    def test_multistop_route_geometry_fallback(self):
        """Test multi-stop route geometry fallback."""
        # Create a request that requires charging
        request_charge = TripRequest(
            origin=Coordinates(lat=28.6139, lng=77.209),
            destination=Coordinates(lat=31.8139, lng=77.209),  # far enough to need charging
            departureTime=self.departure,
            startingSoc=90,
            reserveSoc=12,
            vehicle=VehicleInput(
                batteryCapacityKwh=60,
                efficiencyKmPerKwh=6.5,
                maxChargingPowerKw=120,
                connectorType="CCS2",
            ),
            simulationScenario="baseline",
            simulateAcUsage=False
        )
        # Create a mock station at the midpoint
        mock_stations = [{
            "id": "mock-station-1",
            "coordinates": {"lat": (28.6139 + 31.8139) / 2, "lng": 77.209},
            "connectorType": "CCS2",
            "totalPorts": 4,
            "reliabilityScore": 0.8,
            "basePricePerKwh": 20.0,
            "priceSensitivity": 1.0,
            "areaType": "urban",
            "demandProfile": "metro_peak",
            "busyFactor": 0.5,
            "amenityScore": 0.7,
            "maxPowerKw": 120
        }]
        stations_by_id = {s["id"]: s for s in mock_stations}
        
        def mock_route_waypoints(waypoints, fallback_hour=12):
            # Return empty geometry to trigger fallback
            return {
                "geometry": [],
                "distanceKm": 0,
                "durationMinutes": 0,
                "source": "osrm"
            }
        
        forecast_resolver = self._create_forecast_resolver()
        with patch('services.platform.routing.route_waypoints', side_effect=mock_route_waypoints):
            result = recommend_route(request_charge, mock_stations, forecast_resolver)
            self.assertTrue(result["feasible"])
            self.assertIn("bestRoute", result)
            # The geometry should not be empty
            self.assertGreater(len(result["bestRoute"]["geometry"]), 0)
            # The route source should be "fallback"
            self.assertEqual(result["bestRoute"]["routeSource"], "fallback")
            # For a multi-stop route, we expect at least 3 points in the geometry (origin, stop, destination)
            # Actually, with interpolation we expect more, but at minimum we should have the waypoints
            self.assertGreaterEqual(len(result["bestRoute"]["geometry"]), 3)

if __name__ == '__main__':
    unittest.main()