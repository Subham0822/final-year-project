#!/usr/bin/env python3
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.platform.domain import haversine_distance_km, road_distance_km, route_segment

def test_leg_comparison():
    print("Comparing heuristic leg distance vs OSRM leg distance for several pairs:")
    pairs = [
        # (origin, destination, label)
        ({'lat': 28.6139, 'lng': 77.2090}, {'lat': 28.4595, 'lng': 77.0266}, "Delhi to Gurgaon"),
        ({'lat': 28.6139, 'lng': 77.2090}, {'lat': 27.1767, 'lng': 78.0081}, "Delhi to Agra"),
        ({'lat': 28.6139, 'lng': 77.2090}, {'lat': 23.0225, 'lng': 72.5714}, "Delhi to Ahmedabad"),
        ({'lat': 28.6139, 'lng': 77.2090}, {'lat': 19.0760, 'lng': 72.8777}, "Delhi to Mumbai"),
        ({'lat': 28.6139, 'lng': 77.2090}, {'lat': 12.9716, 'lng': 77.5946}, "Delhi to Bangalore"),
    ]
    for origin, dest, label in pairs:
        # heuristic distance (road distance as used in heuristic_segment)
        heuristic_dist = road_distance_km(origin, dest)
        # OSRM distance
        osrm_result = route_segment(origin, dest, 12)
        osrm_dist = osrm_result['distanceKm']
        diff = osrm_dist - heuristic_dist
        pct = (diff / heuristic_dist * 100) if heuristic_dist != 0 else 0
        print(f"{label}:")
        print(f"  Heuristic distance: {heuristic_dist:.2f} km")
        print(f"  OSRM distance:      {osrm_dist:.2f} km")
        print(f"  Difference (OSRM - Heuristic): {diff:.2f} km ({pct:.1f}%)")
        if diff > 0:
            print("  => OSRM distance is longer than heuristic (underestimation of energy needed if heuristic used)")
        else:
            print("  => OSRM distance is shorter than heuristic (overestimation of energy needed if heuristic used)")
        print()

if __name__ == '__main__':
    test_leg_comparison()