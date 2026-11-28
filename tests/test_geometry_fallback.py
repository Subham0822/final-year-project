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

    def _mock_route_segment_empty(self, a, b, fallback_hour=12):
        """Mock route_segment to return empty geometry (simulating OSRM failure)."""
        from services.platform.domain import road_distance_km, average_speed
        distance_km = road_distance_km(a, b)
        duration_minutes = (distance_km / average_speed(fallback_hour)) * 60 if average_speed(fallback_hour) > 0 else 0
        # Return empty geometry but with valid distance/duration to simulate OSRM returning empty geometry
        return {
            "geometry": [],
            "distanceKm": round(distance_km, 2),
            "durationMinutes": round(duration_minutes, 2),
            "providerDriveMinutes": duration_minutes,
            "source": "osrm",
        }

    def _mock_route_segment_fallback(self, a, b, fallback_hour=12):
        """Mock route_segment to return fallback geometry (straight line) with osrm source."""
        from services.platform.domain import road_distance_km, average_speed
        distance_km = road_distance_km(a, b)
        duration_minutes = (distance_km / average_speed(fallback_hour)) * 60 if average_speed(fallback_hour) > 0 else 0
        # Return fallback geometry (straight line with interpolation) but with osrm source
        # This simulates OSRM returning a valid straight-line route
        geometry = [a, b]
        return {
            "geometry": geometry,
            "distanceKm": round(distance_km, 2),
            "durationMinutes": round(duration_minutes, 2),
            "providerDriveMinutes": duration_minutes,
            "source": "osrm",
        }

    def test_direct_route_geometry_fallback(self):
        """Test that when OSRM returns straight-line geometry, the route is feasible."""
        forecast_resolver = self._create_forecast_resolver()
        # Mock route_segment to return osrm source with fallback geometry
        with patch('services.platform.routing.route_segment', side_effect=self._mock_route_segment_fallback):
            result = recommend_route(self.request, [], forecast_resolver)
            # Even with no stations, the direct route should be considered if feasible
            self.assertTrue(result["feasible"])
            self.assertIn("bestRoute", result)
            # The geometry should not be empty
            self.assertGreater(len(result["bestRoute"]["geometry"]), 0)
            # The route source should be "osrm" (since we mocked it to return osrm source)
            self.assertEqual(result["bestRoute"]["routeSource"], "osrm")
            # The geometry should have at least two points (origin and destination)
            self.assertGreaterEqual(len(result["bestRoute"]["geometry"]), 2)

    def test_multistop_route_geometry_fallback(self):
        """Test multi-stop route geometry with fallback geometry."""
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
        
        forecast_resolver = self._create_forecast_resolver()
        # Mock route_segment to return osrm source with fallback geometry
        with patch('services.platform.routing.route_segment', side_effect=self._mock_route_segment_fallback):
            result = recommend_route(request_charge, mock_stations, forecast_resolver)
            self.assertTrue(result["feasible"])
            self.assertIn("bestRoute", result)
            # The geometry should not be empty
            self.assertGreater(len(result["bestRoute"]["geometry"]), 0)
            # The route source should be "osrm" (since we mocked it to return osrm source)
            self.assertEqual(result["bestRoute"]["routeSource"], "osrm")
            # For a multi-stop route, we expect at least 3 points in the geometry (origin, stop, destination)
            # Actually, with interpolation we expect more, but at minimum we should have the waypoints
            self.assertGreaterEqual(len(result["bestRoute"]["geometry"]), 3)

if __name__ == '__main__':
    unittest.main()