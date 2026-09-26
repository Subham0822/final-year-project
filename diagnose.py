#!/usr/bin/env python3
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from datetime import UTC, datetime
from services.platform.forecasting import forecast_station
from services.platform.models import Coordinates, TripRequest, VehicleInput
from services.platform.repository import load_stations
from services.platform.routing import recommend_route
from services.platform.domain import haversine_distance_km, route_waypoints

def _forecast_resolver(stations_by_id):
    def resolve(station_id: str, offset_minutes: float):
        station = stations_by_id.get(station_id)
        if not station:
            return None
        return forecast_station(station, datetime.now(UTC), offset_minutes)
    return resolve

def print_leg_table(request, route, stations_by_id):
    print("\n=== Leg-by-leg battery trace ===")
    stops = route["stops"]
    waypoints = [{"lat": request.origin.lat, "lng": request.origin.lng}] + \
                [stop["station"]["coordinates"] for stop in stops] + \
                [{"lat": request.destination.lat, "lng": request.destination.lng}]
    
    # Compute OSRM distance for each leg
    leg_distances = []
    for i in range(len(waypoints)-1):
        leg_info = route_waypoints([waypoints[i], waypoints[i+1]])
        leg_distances.append(leg_info['distanceKm'])
    
    # Battery parameters
    bat_cap = request.vehicle.batteryCapacityKwh
    eff = request.vehicle.efficiencyKmPerKwh
    reserve = request.reserveSoc
    
    soc = request.startingSoc
    print(f"Leg 0: Origin -> Stop 1 (if exists)")
    print(f"  Start SOC: {soc:.2f}%")
    for i, leg_dist in enumerate(leg_distances):
        # Determine from and to
        if i == 0:
            from_desc = "Origin"
            to_desc = f"Stop {i+1}" if i < len(stops) else "Destination"
        elif i < len(stops):
            from_desc = f"Stop {i}"
            to_desc = f"Stop {i+1}" if i+1 < len(stops) else "Destination"
        else:
            from_desc = f"Stop {i}"
            to_desc = "Destination"
        
        # Energy required for this leg (kWh)
        energy_needed = leg_dist / eff
        soc_after = soc - (energy_needed / bat_cap) * 100
        feasible_leg = soc_after >= reserve
        print(f"Leg {i+1}: {from_desc} -> {to_desc}")
        print(f"  Distance: {leg_dist:.2f} km")
        print(f"  Energy required: {energy_needed:.2f} kWh")
        print(f"  Start SOC: {soc:.2f}%")
        print(f"  End SOC (before charging): {soc_after:.2f}%")
        print(f"  Reserve SOC: {reserve:.2f}%")
        print(f"  Feasible leg? {feasible_leg}")
        if not feasible_leg:
            print(f"  *** NOT FEASIBLE: SOC would drop below reserve ***")
            # We can break or continue to see further
        # If this leg ends at a stop (i.e., we arrive at a charging station)
        if i < len(stops):
            stop_idx = i  # because waypoints index of stop i is i+1, stop index in stops is i
            stop = stops[stop_idx]
            arrival_soc = soc_after
            # Charging logic: compute required departure SOC to reach next leg or destination
            # For simplicity, we use the same logic as in build_stop: 
            #   required_departure_soc = reserve + (next_leg_distance / (bat_cap*eff)) * 100 + 12, clamped
            if i+1 < len(leg_distances):
                next_leg_dist = leg_distances[i+1]
                full_range = bat_cap * eff
                required_departure_soc = reserve + (next_leg_dist / full_range) * 100 + 12
                required_departure_soc = max(reserve + 8, min(required_departure_soc, 92))
            else:
                # last leg after this stop? Actually this stop is not the last if i+1 < len(stops)
                # If this is the last stop, then after charging we go to destination, so next leg is the final leg.
                # We already handled i+1 < len(leg_distances) above.
                # If we are at the last stop, then i+1 == len(stops) and i+1 < len(leg_distances) because leg_distances includes the final leg.
                # So we should be fine.
                pass
            # Clamp
            required_departure_soc = max(reserve + 8, min(required_departure_soc, 92))
            if required_departure_soc > arrival_soc:
                soc_charge_to = required_departure_soc
                energy_added = (soc_charge_to - arrival_soc) / 100 * bat_cap
            else:
                soc_charge_to = arrival_soc
                energy_added = 0
            # Update SOC after charging
            soc = soc_charge_to
            print(f"  Arrival SOC: {arrival_soc:.2f}%")
            print(f"  Energy added: {energy_added:.2f} kWh")
            print(f"  Departure SOC: {soc:.2f}%")
            print(f"  Station: {stop['station']['name']} ({stop['station']['city']})")
        else:
            # Final leg arrived at destination
            soc = soc_after
            print(f"  Arrival SOC at destination: {soc:.2f}%")
    print(f"Final SOC: {soc:.2f}%")
    print(f"Route total distance (OSRM): {route['totalDistanceKm']:.2f} km")
    print(f"Route total drive time: {route['totalDriveMinutes']:.1f} min")
    print(f"Number of charging stops: {len(route['stops'])}")

def test_route(request_label, request):
    print(f"\n{'='*60}")
    print(f"Testing: {request_label}")
    print(f"{'='*60}")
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
        print(f"Total distance (km): {best['totalDistanceKm']:.2f}")
        print(f"Total drive minutes: {best['totalDriveMinutes']:.1f}")
        print(f"Number of charging stops: {len(best['stops'])}")
        if best['stops']:
            print("Stops:")
            for i, stop in enumerate(best['stops']):
                print(f"  {i+1}. {stop['station']['name']} ({stop['station']['city']}) "
                      f"arrival SoC: {stop['arrivalSoc']}%, departure SoC: {stop['departureSoc']}%")
        # Print leg table
        print_leg_table(request, best, stations_by_id)
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    # Set OSRM timeout to avoid immediate failures
    os.environ['OSRM_TIMEOUT_SECONDS'] = '30.0'
    
    # Vehicle configuration: normal medium-range EV
    vehicle_norm = VehicleInput(
        batteryCapacityKwh=60,
        efficiencyKmPerKwh=6.5,
        maxChargingPowerKw=120,
        connectorType="CCS2",
    )
    
    # Test 1: Delhi -> Ahmedabad (long trip)
    request1 = TripRequest(
        origin=Coordinates(lat=28.6139, lng=77.2090),
        destination=Coordinates(lat=23.0225, lng=72.5714),
        departureTime=datetime.now(UTC).isoformat(),
        startingSoc=88,
        reserveSoc=12,
        vehicle=vehicle_norm,
    )
    test_route("Delhi -> Ahmedabad (60 kWh, 6.5 km/kWh)", request1)
    
    # Test 2: Lower range EV (smaller battery)
    vehicle_low = VehicleInput(
        batteryCapacityKwh=40,  # smaller battery
        efficiencyKmPerKwh=6.5,
        maxChargingPowerKw=100,
        connectorType="CCS2",
    )
    request2 = TripRequest(
        origin=Coordinates(lat=28.6139, lng=77.2090),
        destination=Coordinates(lat=23.0225, lng=72.5714),
        departureTime=datetime.now(UTC).isoformat(),
        startingSoc=88,
        reserveSoc=12,
        vehicle=vehicle_low,
    )
    test_route("Delhi -> Ahmedabad (40 kWh, 6.5 km/kWh)", request2)
    
    # Test 3: Higher range EV (larger battery)
    vehicle_high = VehicleInput(
        batteryCapacityKwh=90,  # larger battery
        efficiencyKmPerKwh=6.5,
        maxChargingPowerKw=150,
        connectorType="CCS2",
    )
    request3 = TripRequest(
        origin=Coordinates(lat=28.6139, lng=77.2090),
        destination=Coordinates(lat=23.0225, lng=72.5714),
        departureTime=datetime.now(UTC).isoformat(),
        startingSoc=88,
        reserveSoc=12,
        vehicle=vehicle_high,
    )
    test_route("Delhi -> Ahmedabad (90 kWh, 6.5 km/kWh)", request3)
    
    print("\nDiagnosis completed.")
