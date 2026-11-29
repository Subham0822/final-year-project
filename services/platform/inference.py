"""Load one server-trusted, immutable simulation bundle and constrain its use."""

from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError
from functools import lru_cache
from hashlib import sha256
from importlib import import_module
import json
from math import isclose, isfinite
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Any
from urllib.parse import urlsplit

from .domain import FROZEN_OSRM


class InferenceFallback(ValueError):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@lru_cache(maxsize=1)
def verified_references():
    # References verifies the frozen local input hashes. Importing it does not
    # generate data or import model training.
    from services.ai.simulation.dataset import References

    return References()


def reference_waypoints(route):
    points = urlsplit(route["requestUrl"]).path.rsplit("/", 1)[-1].split(";")
    return {
        point["id"]: tuple(reversed(tuple(map(float, pair.split(",")))))
        for point, pair in zip(route["waypoints"], points, strict=True)
    }


@lru_cache(maxsize=1)
def _references():
    refs = verified_references()
    edges = {}
    for route in refs.routes.values():
        coordinates = reference_waypoints(route)
        for index, leg in enumerate(route["legs"]):
            edges.setdefault((leg["from"], leg["to"]), []).append((
                coordinates[leg["from"]], coordinates[leg["to"]], leg, route["sourceReceipt"], index,
            ))
    return refs.vehicle, {station.station_id: station for station in refs.stations}, edges


def _matches(point, reference):
    return all(abs(point[key] - value) <= 0.0001 for key, value in zip(("lat", "lng"), reference))


def _load(path: str):
    module = import_module("services.ai.simulation.inference")
    predictor = module.load_bundle(Path(path))
    metadata = predictor.metadata
    required = {"version", "schema", "source", "simulation_only", "support", "targets", "created_at", "hashes"}
    if not isinstance(metadata, dict) or not required <= metadata.keys() or metadata["simulation_only"] is not True:
        raise ValueError("Invalid simulation bundle metadata")
    digest = sha256(json.dumps(metadata, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return predictor, digest


# A timed-out cold load can finish on the single worker and be reused on the
# next request. No queue grows with requests, and serving never fits a model.
_loader = ThreadPoolExecutor(max_workers=1, thread_name_prefix="voltpath-simulation-load")
_load_lock = Lock()
_loading: tuple[str, Future] | None = None


def get_bundle(path: str, deadline: float):
    global _loading
    with _load_lock:
        if _loading is None or (_loading[0] != path and _loading[1].done()):
            _loading = path, _loader.submit(_load, path)
        active_path, future = _loading
    if active_path != path:
        raise InferenceFallback("bundle_unavailable")
    try:
        return future.result(timeout=max(0, deadline - monotonic()))
    except TimeoutError as exc:
        raise InferenceFallback("deadline") from exc
    except (ImportError, OSError, EOFError, ValueError, TypeError, AttributeError, KeyError) as exc:
        # Completed failure stays cached for this server-trusted release path.
        raise InferenceFallback("bundle_unavailable") from exc


class SimulationInference:
    def __init__(self, predictor, request, deadline: float):
        self.predictor = predictor
        self.metadata = predictor.metadata
        self.inputs = request.simulationInference
        self.deadline = deadline
        self.memo: dict[tuple[str, tuple], float] = {}
        try:
            vehicle, self.stations, self.edges = _references()
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise InferenceFallback("reference_unavailable") from exc
        assumptions = vehicle["planningAssumptions"]
        self.vehicle_id = vehicle["id"]
        self.capacity = request.vehicle.batteryCapacityKwh
        self.vehicle_kw = assumptions["maxModeledDcInputKw"]
        self.charge_min, self.charge_max = assumptions["chargeEstimationWindowPercent"]
        # The data uses this scenario formula for all HVAC draws.
        expected_hvac = max(0.2, 0.25 + 0.09 * (self.inputs.ambientC - 22)) + 0.25 * self.inputs.rain
        if (self.inputs.vehicleId != self.vehicle_id
                or request.vehicle.connectorType.strip().upper() != vehicle["specifications"]["dcConnector"]
                or self.capacity not in assumptions["usableBatteryKwh"]["sensitivityValues"]
                or not isclose(1000 / request.vehicle.efficiencyKmPerKwh,
                               assumptions["netConsumptionWhPerKm"]["value"], abs_tol=0.01)
                or request.vehicle.maxChargingPowerKw != self.vehicle_kw
                or request.reserveSoc != assumptions["minimumArrivalSocPercent"]
                or not isclose(self.inputs.hvacKw, expected_hvac, abs_tol=0.002)):
            raise InferenceFallback("unsupported_vehicle_or_assumptions")

    def check_deadline(self):
        if monotonic() >= self.deadline:
            raise InferenceFallback("deadline")

    def edge(self, start, end, from_id, to_id, road):
        raw_minutes = road.get("providerDriveMinutes")
        source = road.get("routeSource")
        provenance = road.get("provenance", {})
        if source in {"osrm", FROZEN_OSRM} and raw_minutes is not None:
            for (origin, destination), references in self.edges.items():
                if (from_id is not None and from_id != origin) or (to_id is not None and to_id != destination):
                    continue
                for a, b, leg, receipt, index in references:
                    if source == FROZEN_OSRM and (
                        provenance.get("sourceReceipt"), provenance.get("legIndex")
                    ) != (receipt, index):
                        continue
                    km, minutes = leg["distanceMetres"] / 1000, leg["rawDriveSeconds"] / 60
                    # domain.py rounds road distance to 0.01 km. Half a unit
                    # with a small float allowance covers this display rounding.
                    if (_matches(start, a) and _matches(end, b)
                            and abs(road["distanceKm"] - km) <= 0.0051
                            and abs(raw_minutes - minutes) <= 1 / 60):
                        return dict(leg_from=origin, leg_to=destination, road_source_receipt=receipt,
                                    leg_index=index, distance_km=km, provider_minutes=minutes)
        raise InferenceFallback("unsupported_road_leg")

    def drive_row(self, reference, when):
        return dict(reference, vehicle_id=self.vehicle_id, hour_ist=when.hour,
                    weekend=when.weekday() >= 5, rain_scenario=self.inputs.rain,
                    ambient_c=self.inputs.ambientC, payload_kg=self.inputs.payloadKg, hvac_kw=self.inputs.hvacKw)

    def reference_station_id(self, listing):
        station_id = listing["id"]
        if station_id in self.stations:
            return station_id
        # The reviewed catalog can merge a frozen listing under another ID.
        # Directed edge matching still verifies both coordinates and road facts.
        aliases = self.stations.keys() & (listing.get("sourceIds") or ())
        if len(aliases) > 1:
            raise InferenceFallback("unsupported_station")
        return next(iter(aliases), station_id)

    def station_row(self, stop, station_id, when):
        station = self.stations.get(station_id)
        if station is None or stop["station"].get("dataSource") == "synthetic" or stop["chargingPowerKw"] <= 0:
            raise InferenceFallback("unsupported_station")
        return dict(vehicle_id=self.vehicle_id, station_id=station.station_id,
                    listed_ccs2_plugs=station.listed_ports, modeled_nameplate_kw_assumption=station.modeled_nameplate_kw,
                    arrival_hour_ist=when.hour, weekend=when.weekday() >= 5)

    def predict(self, target: str, row: dict[str, Any], *, low: float = 0, high: float):
        self.check_deadline()
        key = target, tuple(sorted(row.items()))
        if key not in self.memo:
            try:
                value, = self.predictor.predict("synthetic_" + target, [row])
            except (TypeError, ValueError, OverflowError) as exc:
                raise InferenceFallback("prediction_unavailable") from exc
            self.check_deadline()
            if type(value) not in (int, float) or not isfinite(value) or not low <= value <= high:
                raise InferenceFallback("invalid_prediction")
            self.memo[key] = float(value)
        return self.memo[key]
