#!/usr/bin/env python3
"""
VoltPath AI - OCM Integration Verification & Corridor Benchmark Script
Runs sanity verification and compares synthetic vs real OCM data for:
- Test A: Delhi -> Jaipur
- Test B: Delhi -> Ahmedabad
"""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_dir))

from services.platform.forecasting import forecast_station
from services.platform.models import Coordinates, TripRequest, VehicleInput
from services.platform.repository import get_dataset_metadata, load_stations
from services.platform.routing import recommend_route


def create_forecast_resolver(stations_by_id):
    def resolve(station_id: str, offset_minutes: float):
        station = stations_by_id.get(station_id)
        if not station:
            return None
        return forecast_station(station, datetime.now(UTC), offset_minutes)

    return resolve


def run_corridor_test(
    label: str,
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    starting_soc: float,
    dataset_path: Path,
) -> dict:
    # Set env to dataset path
    os.environ["STATION_DATASET_PATH"] = str(dataset_path)
    # Clear lru_cache
    from services.platform.repository import load_dataset_payload, load_stations
    load_dataset_payload.cache_clear()
    load_stations.cache_clear()

    stations_list = list(load_stations())
    stations_dicts = [s.to_dict() for s in stations_list]
    stations_by_id = {s.id: s for s in stations_list}
    resolver = create_forecast_resolver(stations_by_id)

    request = TripRequest(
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

    result = recommend_route(request, stations_dicts, resolver)
    best = result.get("bestRoute") or {}
    stops = best.get("stops") or []

    stop_details = []
    for s in stops:
        st = s.get("station") or {}
        stop_details.append({
            "id": st.get("id"),
            "name": st.get("name"),
            "operator": st.get("operator"),
            "city": st.get("city"),
            "maxPowerKw": st.get("maxPowerKw"),
            "arrivalSoc": s.get("arrivalSoc"),
            "departureSoc": s.get("departureSoc"),
            "chargingCost": s.get("chargingCost"),
            "priceSource": st.get("priceSource"),
            "basePricePerKwh": st.get("basePricePerKwh"),
        })

    return {
        "label": label,
        "dataset": dataset_path.name,
        "stationCount": len(stations_list),
        "feasible": result.get("feasible", False),
        "fallback": result.get("fallback", False),
        "routeLabel": best.get("label"),
        "totalDistanceKm": best.get("totalDistanceKm"),
        "totalTravelMinutes": best.get("totalTravelMinutes"),
        "totalChargingCost": best.get("totalChargingCost"),
        "stopCount": len(stops),
        "stops": stop_details,
    }


def main():
    data_dir = backend_dir / "data"
    synthetic_file = data_dir / "stations.synthetic.json"
    ocm_file = data_dir / "stations.india.json"

    print("==================================================================")
    print("      VOLTPATH AI - REAL OCM DATASET VERIFICATION & BENCHMARK      ")
    print("==================================================================")

    # 1. Dataset Metadata Verification
    os.environ["STATION_DATASET_PATH"] = str(ocm_file)
    from services.platform.repository import load_dataset_payload, load_stations
    load_dataset_payload.cache_clear()
    load_stations.cache_clear()

    metadata = get_dataset_metadata()
    print("\n[1] DATASET METADATA:")
    for k, v in metadata.items():
        print(f"    {k:26}: {v}")

    # 2. Corridor Tests
    print("\n[2] RUNNING CORRIDOR SANITY TESTS...")

    # Delhi -> Jaipur
    print("\n--- Test A: Delhi -> Jaipur (Approx 280-310 km) ---")
    jaipur_synth = run_corridor_test("Delhi -> Jaipur", 28.6139, 77.2090, 26.9124, 75.7873, 50.0, synthetic_file)
    jaipur_ocm = run_corridor_test("Delhi -> Jaipur", 28.6139, 77.2090, 26.9124, 75.7873, 50.0, ocm_file)

    print(f"  Synthetic ({jaipur_synth['stationCount']} stations): Feasible={jaipur_synth['feasible']}, Stops={jaipur_synth['stopCount']}, Dist={jaipur_synth['totalDistanceKm']} km")
    for s in jaipur_synth['stops']:
        print(f"     * {s['name']} ({s['operator']}) | {s['maxPowerKw']} kW | Arr: {s['arrivalSoc']}% -> Dep: {s['departureSoc']}% | Price: INR {s['basePricePerKwh']}/kWh ({s['priceSource']})")

    print(f"  Catalog ({jaipur_ocm['stationCount']} stations): Feasible={jaipur_ocm['feasible']}, Stops={jaipur_ocm['stopCount']}, Dist={jaipur_ocm['totalDistanceKm']} km")
    for s in jaipur_ocm['stops']:
        print(f"     * {s['name']} ({s['operator']}) | {s['maxPowerKw']} kW | Arr: {s['arrivalSoc']}% -> Dep: {s['departureSoc']}% | Price: INR {s['basePricePerKwh']}/kWh ({s['priceSource']})")

    # Delhi -> Ahmedabad
    print("\n--- Test B: Delhi -> Ahmedabad (Approx 940-980 km) ---")
    ahmedabad_synth = run_corridor_test("Delhi -> Ahmedabad", 28.6139, 77.2090, 23.0225, 72.5714, 85.0, synthetic_file)
    ahmedabad_ocm = run_corridor_test("Delhi -> Ahmedabad", 28.6139, 77.2090, 23.0225, 72.5714, 85.0, ocm_file)

    print(f"  Synthetic ({ahmedabad_synth['stationCount']} stations): Feasible={ahmedabad_synth['feasible']}, Stops={ahmedabad_synth['stopCount']}, Dist={ahmedabad_synth['totalDistanceKm']} km")
    for s in ahmedabad_synth['stops']:
        print(f"     * {s['name']} ({s['operator']}) | {s['maxPowerKw']} kW | Arr: {s['arrivalSoc']}% -> Dep: {s['departureSoc']}% | Price: INR {s['basePricePerKwh']}/kWh ({s['priceSource']})")

    print(f"  Catalog ({ahmedabad_ocm['stationCount']} stations): Feasible={ahmedabad_ocm['feasible']}, Stops={ahmedabad_ocm['stopCount']}, Dist={ahmedabad_ocm['totalDistanceKm']} km")
    for s in ahmedabad_ocm['stops']:
        print(f"     * {s['name']} ({s['operator']}) | {s['maxPowerKw']} kW | Arr: {s['arrivalSoc']}% -> Dep: {s['departureSoc']}% | Price: INR {s['basePricePerKwh']}/kWh ({s['priceSource']})")

    # Reset env to active dataset
    if "STATION_DATASET_PATH" in os.environ:
        del os.environ["STATION_DATASET_PATH"]
    load_dataset_payload.cache_clear()
    load_stations.cache_clear()

    print("\n[✓] Verification completed successfully.")


if __name__ == "__main__":
    main()
