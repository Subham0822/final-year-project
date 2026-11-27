#!/usr/bin/env python3
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import UTC, datetime
from services.platform.forecasting import forecast_station
from services.platform.models import Coordinates, TripRequest, VehicleInput
from services.platform.repository import load_stations
from services.platform.routing import recommend_route

def _forecast_resolver(stations_by_id):
    def resolve(station_id: str, offset_minutes: float):
        station = stations_by_id.get(station_id)
        if not station:
            return None
        return forecast_station(station, datetime.now(UTC), offset_minutes)
    return resolve

def test_multi_route():
    print("\n=== Testing Multi-stop Route (Delhi to Ahmedabad) ===")
    # Set OSRM timeout to 60 seconds
    os.environ['OSRM_TIMEOUT_SECONDS'] = '60.0'
    # Longer trip: Delhi to Ahmedabad (~800 km)
    request = TripRequest(
        origin=Coordinates(lat=28.6139, lng=77.2090),
        destination=Coordinates(lat=23.0225, lng=72.5714),
        departureTime=datetime.now(UTC).isoformat(),
        startingSoc=88,
        reserveSoc=12,
        vehicle=VehicleInput(
            batteryCapacityKwh=60,
            efficiencyKmPerKwh=6.5,
            maxChargingPowerKw=120,
            connectorType="CCS2",
        ),
    )
    station_objects = list(load_stations())
    stations = [station.to_dict() for station in station_objects]
    stations_by_id = {station.id: station for station in station_objects}
    forecast_resolver = _forecast_resolver(stations_by_id)
    
    try:
        result = recommend_route(request, stations, forecast_resolver)
        print(f"Feasible: {result['feasible']}")
        print(f"Fallback: {result.get('fallback', False)}")
        if result.get('fallback'):
            print(f"Reason: {result.get('reason')}")
        best = result['bestRoute']
        print(f"Best route ID: {best['id']}")
        print(f"Label: {best['label']}")
        print(f"Number of coordinates in geometry: {len(best['geometry'])}")
        print(f"Route source: {best['routeSource']}")
        print(f"Total distance (km): {best['totalDistanceKm']}")
        print(f"Total drive minutes: {best['totalDriveMinutes']}")
        print(f"Number of charging stops: {len(best['stops'])}")
        if best['stops']:
            print("Stops:")
            for i, stop in enumerate(best['stops']):
                print(f"  {i+1}. {stop['station']['name']} (arrival SoC: {stop['arrivalSoc']}%, departure SoC: {stop['departureSoc']}%)")
        # Check that geometry has more than just origin and destination (should have many points if OSRM succeeded)
        if len(best['geometry']) > 2:
            print("SUCCESS: Geometry contains detailed road coordinates (more than just endpoints).")
        else:
            print("WARNING: Geometry only contains endpoints (possibly fallback or very short route).")
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    # Ensure we have stations
    try:
        station_objects = list(load_stations())
        print(f"Loaded {len(station_objects)} stations from repository.")
    except Exception as e:
        print(f"Failed to load stations: {e}")
        sys.exit(1)
    
    from services.platform.tests.offline_osrm import offline_osrm

    with offline_osrm():
        test_multi_route()
    print("\nTest completed.")
