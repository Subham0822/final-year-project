#!/usr/bin/env python3

import unittest
from unittest.mock import patch
from datetime import datetime, timezone

from services.platform.models import Coordinates, TripRequest, VehicleInput
from services.platform.routing import recommend_route
from services.platform.tests.offline_osrm import offline_osrm

# We will mock the forecast_resolver and the route_waypoints function to avoid external calls

class TestACUsage(unittest.TestCase):
    def setUp(self):
        self._offline = offline_osrm()
        self._offline.start()
        self.addCleanup(self._offline.stop)
        # Use a fixed departure time
        self.departure = datetime.now(timezone.utc).isoformat()
        # Create a trip request that requires one charging stop
        # We'll set the destination far enough to require charging
        self.request_base = TripRequest(
            origin=Coordinates(lat=28.6139, lng=77.209),
            destination=Coordinates(lat=31.8139, lng=77.209),  # about 350 km north
            departureTime=self.departure,
            startingSoc=90,
            reserveSoc=12,
            safetyBufferSoc=None,
            vehicle=VehicleInput(
                batteryCapacityKwh=60,
                efficiencyKmPerKwh=6.5,
                maxChargingPowerKw=120,
                connectorType="CCS2",
            ),
            simulationScenario="baseline",  # we are not testing scenario here
            simulateAcUsage=False  # will be changed in the test
        )

    def _create_mock_stations(self):
        # Create a mock station at the midpoint
        return [{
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

    def _create_forecast_resolver(self, simulate_ac_usage):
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

    def _mock_route_segment(self, a, b, fallback_hour=12):
        """Mock route_segment to avoid OSRM calls and return a simple heuristic route."""
        from services.platform.domain import road_distance_km, average_speed
        distance_km = road_distance_km(a, b)
        duration_minutes = (distance_km / average_speed(fallback_hour)) * 60 if average_speed(fallback_hour) > 0 else 0
        return {
            "geometry": [a, b],
            "distanceKm": round(distance_km, 2),
            "durationMinutes": round(duration_minutes, 2),
            "providerDriveMinutes": duration_minutes,
            "source": "mock",
        }

    def _mock_route_waypoints(self, waypoints, fallback_hour=12):
        """Mock route_waypoints to avoid OSRM calls and return a simple heuristic route."""
        # We'll compute the straight line distance and duration using the heuristic from domain
        from services.platform.domain import road_distance_km, average_speed
        if not waypoints:
            return {"geometry": [], "distanceKm": 0, "durationMinutes": 0, "source": "mock"}
        if len(waypoints) == 1:
            return {
                "geometry": [waypoints[0]],
                "distanceKm": 0,
                "durationMinutes": 0,
                "source": "mock",
            }
        # For simplicity, we assume we are only interested in the distance and time
        # We'll compute the total distance and time as the sum of the legs
        total_distance_km = 0.0
        total_duration_minutes = 0.0
        for i in range(len(waypoints) - 1):
            total_distance_km += road_distance_km(waypoints[i], waypoints[i + 1])
        # We don't have the hour for each leg, so we use the fallback_hour for speed
        speed = average_speed(fallback_hour)
        total_duration_minutes = (total_distance_km / speed) * 60 if speed > 0 else 0
        # We return the same for each leg? Actually, we are called per leg in the validation loop.
        # But note: we are also called for the overall route.
        # We'll return the same values for simplicity, but note that the validation loop uses the leg info for each leg.
        # We'll return the distance and time for the entire set of waypoints? 
        # But the function is called with two waypoints at a time in the validation loop.
        # So we'll compute the distance and time for the two waypoints.
        # We'll break the waypoints into legs and compute for each leg? 
        # Actually, the function is called with a list of waypoints (which in the validation loop is two waypoints: [A, B] for a leg).
        # So we can compute the distance and time for the two waypoints.
        # We'll do:
        #   distance = road_distance_km(waypoints[0], waypoints[-1])
        #   duration = (distance / average_speed(fallback_hour)) * 60
        # But note: the waypoints passed in the validation loop are exactly two points for a leg.
        # So we can do:
        if len(waypoints) == 2:
            distance_km = road_distance_km(waypoints[0], waypoints[1])
            duration_minutes = (distance_km / average_speed(fallback_hour)) * 60 if average_speed(fallback_hour) > 0 else 0
            return {
                "geometry": waypoints,  # just the two points
                "distanceKm": round(distance_km, 2),
                "durationMinutes": round(duration_minutes, 2),
                "source": "mock",
            }
        else:
            # This is for the overall route call (which we don't use in the validation loop for leg info, but we do use it for the overall route)
            # We'll compute the total distance and time as the sum of the legs
            total_distance_km = 0.0
            for i in range(len(waypoints) - 1):
                total_distance_km += road_distance_km(waypoints[i], waypoints[i + 1])
            total_duration_minutes = (total_distance_km / average_speed(fallback_hour)) * 60 if average_speed(fallback_hour) > 0 else 0
            return {
                "geometry": waypoints,
                "distanceKm": round(total_distance_km, 2),
                "durationMinutes": round(total_duration_minutes, 2),
                "source": "mock",
            }

    def test_ac_off_vs_on(self):
        # Test AC OFF
        request_off = self.request_base.copy(update={"simulateAcUsage": False})
        mock_stations = self._create_mock_stations()
        stations_by_id = {s["id"]: s for s in mock_stations}
        
        with patch('services.platform.routing.route_segment', side_effect=self._mock_route_segment):
            forecast_resolver_off = self._create_forecast_resolver(simulate_ac_usage=False)
            result_off = recommend_route(request_off, mock_stations, forecast_resolver_off)
            self.assertTrue(result_off["feasible"])
            self.assertIn("bestRoute", result_off)
            # We expect at least one stop
            self.assertGreaterEqual(len(result_off["bestRoute"]["stops"]), 1)
            off_stop = result_off["bestRoute"]["stops"][0]
            off_energy_used = off_stop["chargedEnergyKwh"]  # energy charged at the stop
            off_arrival_soc = off_stop["arrivalSoc"]
            off_departure_soc = off_stop["departureSoc"]

        # Test AC ON
        request_on = self.request_base.copy(update={"simulateAcUsage": True})
        with patch('services.platform.routing.route_segment', side_effect=self._mock_route_segment):
            forecast_resolver_on = self._create_forecast_resolver(simulate_ac_usage=True)
            result_on = recommend_route(request_on, mock_stations, forecast_resolver_on)
            self.assertTrue(result_on["feasible"])
            self.assertIn("bestRoute", result_on)
            self.assertGreaterEqual(len(result_on["bestRoute"]["stops"]), 1)
            on_stop = result_on["bestRoute"]["stops"][0]
            on_energy_used = on_stop["chargedEnergyKwh"]
            on_arrival_soc = on_stop["arrivalSoc"]
            on_departure_soc = on_stop["departureSoc"]

        # AC ON should use more energy to cover the same distance, so we expect more charging
        self.assertGreater(on_energy_used, off_energy_used, 
                           "AC ON should require more charging energy than AC OFF")
        # The arrival SOC at the stop should be lower for AC ON because we used more energy to get there
        self.assertLess(on_arrival_soc, off_arrival_soc,
                        "AC ON should result in lower arrival SOC at the stop due to higher energy consumption")
        # With AC ON, the required departure SOC is higher because we need to charge for AC consumption
        # during the next leg. So the departure SOC should be higher (or at least not lower) for AC ON.
        self.assertGreaterEqual(on_departure_soc, off_departure_soc,
                                "AC ON should result in higher or equal departure SOC due to AC charging needs")

if __name__ == '__main__':
    unittest.main()