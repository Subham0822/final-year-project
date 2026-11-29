"""Compare the station snapshot with fixture roads or a limited public OSRM search."""
import argparse
import json
import time
from unittest.mock import patch

from services.platform import domain, routing
from services.platform.models import TripRequest
from services.platform.repository import load_stations
from services.platform.tests.offline_osrm import offline_osrm


def check(public=False):
    pairs = [("Bengaluru–Bhubaneswar", (12.9716, 77.5946), (20.2961, 85.8245)),
             ("Kolkata–Durgapur", (22.5726, 88.3639), (23.4842, 87.3102))]
    stations = [s.to_dict() for s in load_stations()]
    for name, start, end in pairs[:1] if public else pairs:
        trip = TripRequest(origin=dict(zip(("lat", "lng"), start)), destination=dict(zip(("lat", "lng"), end)),
                           departureTime="2026-11-28T08:00:00+05:30", startingSoc=90, reserveSoc=10,
                           vehicle=dict(batteryCapacityKwh=75, efficiencyKmPerKwh=6.5, maxChargingPowerKw=200, connectorType="CCS2"))
        def paced_segment(*args):
            time.sleep(1)
            return domain.route_segment(*args)
        with (patch.object(routing, "route_segment", paced_segment) if public else offline_osrm(),
              patch.object(routing, "MAX_ROAD_CHECKS", 10 if public else routing.MAX_ROAD_CHECKS)):
            result = routing.recommend_route(trip, stations)
            route = result["bestRoute"]
            print(json.dumps(dict(trip=name, roads="public OSRM" if public else "offline fixture",
                                  feasible=result["feasible"], distance=route["totalDistanceKm"], source=route["routeSource"],
                                  stops=[s["station"]["id"] for s in route["stops"]], minimumSoc=route["minimumArrivalSoc"],
                                  waitMinutes=route["totalWaitMinutes"], chargingCostInr=route["totalChargingCost"],
                                  availability=[stop["availabilityState"] for stop in route["stops"]],
                                  gap=result.get("blockingGap"), calls=domain.get_osrm_diagnostics()["network_calls"])))
            if not public:
                assert result["feasible"]
                assert route["minimumArrivalSoc"] >= trip.reserveSoc
                assert route["providerDriveMinutes"] == sum(leg["providerDriveMinutes"] for leg in route["roadLegs"])
                for index, leg in enumerate(route["roadLegs"]):
                    departure_soc = (trip.startingSoc if index == 0 else route["stops"][index - 1]["departureSoc"])
                    upper_arrival_soc = departure_soc - 100 * leg["energyEstimateKwh"]["high"] / trip.vehicle.batteryCapacityKwh
                    assert upper_arrival_soc >= trip.reserveSoc - 0.01
                    assert leg["arrivalSoc"] == round(upper_arrival_soc, 2)
                if name == "Bengaluru–Bhubaneswar":
                    assert len(route["stops"]) >= 3
                    assert route["totalWaitMinutes"] is route["totalChargingCost"] is None
                    assert all(stop["availabilityState"] == "unknown" for stop in route["stops"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--public", action="store_true")
    check(parser.parse_args().public)
