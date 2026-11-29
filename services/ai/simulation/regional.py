"""Portable inference for the India-wide synthetic scenario release."""

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
from math import exp, fsum, log2
from pathlib import Path

from .contracts import ARRIVAL_SOC, AVAILABILITY, DRIVE_TIME, ENERGY, SOURCE, TARGETS, finite_number

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_BUNDLE_PATH = str(ROOT / "services/ai/data/simulation-india-v3")
SCHEMA = "india-simulation-v3"
VERSION = 3
CATALOG = ROOT / "data/stations.india.json"
VEHICLE_IDS = ("tata-nexon-ev-45-india", "custom-ccs2")
ROAD_PROVIDERS = ("osrm", "mapbox", "frozen_osrm")
CHARGE_WINDOW = (10, 80)
BOUNDS = {
    "distance_km": (0.1, 1000),
    "provider_minutes": (0.05, 960),
    "nominal_wh_per_km": (1000 / 12, 1000 / 3),
    "usable_battery_kwh_assumption": (10, 160),
    "vehicle_cap_kw_assumption": (15, 350),
    "ambient_c": (21, 40),
    "payload_kg": (70, 330),
    "hvac_kw": (0.2, 2.12),
    "listed_ccs2_plugs": (1, 32),
    "modeled_nameplate_kw_assumption": (15, 500),
    "effective_charge_kw": (15, 350),
    "departure_soc_pct": (0, 100),
    "charge_start_soc_pct": (10, 70),
    "charge_target_soc_pct": (15, 80),
    "hour_ist": (0, 23),
    "arrival_hour_ist": (0, 23),
}
SPEED_RANGE = (3, 130)
PORT_TARGETS = ("synthetic_free_plugs", "synthetic_occupied_plugs")
QUEUE = "synthetic_queue_length"
WAIT = "synthetic_wait_minutes"
ACTIVE = "synthetic_active_charge_minutes"
TARIFF = "synthetic_tariff_paise_per_kwh"
BILL = "synthetic_bill_paise"
KINDS = {
    DRIVE_TIME: "drive_time",
    ENERGY: "drive_energy",
    AVAILABILITY: "availability",
    PORT_TARGETS[0]: "station",
    PORT_TARGETS[1]: "station",
    QUEUE: "station",
    WAIT: "station",
    TARIFF: "tariff",
    ACTIVE: "charge",
    BILL: "bill",
}
FEATURES = {
    "drive_time": ("peak", "rain", "weekend"),
    "drive_energy": ("speed_squared", "peak", "rain", "weekend", "payload_fraction",
                     "speed_squared_peak", "speed_squared_rain", "speed_squared_weekend",
                     "speed_squared_payload"),
    "availability": ("station_peak", "weekend", "log_ports", "peak_log_ports", "weekend_log_ports"),
    "station": ("ports", "peak_ports", "weekend_ports", "all_busy_index"),
    "tariff": ("station_peak", "station_power_fraction"),
    "charge": ("high_soc_energy_fraction",),
    "bill": ("metered_pack_kwh", "peak_metered_pack_kwh", "power_metered_pack_kwh"),
}


@dataclass(frozen=True)
class CatalogStation:
    coordinates: tuple[float, float]
    data_source: str
    source_url: str
    listed_ports: int
    modeled_nameplate_kw: float


def in_india_envelope(point):
    lat, lng = point.get("lat"), point.get("lng")
    return finite_number(lat) and finite_number(lng) and 6 <= lat <= 38 and 67 <= lng <= 98


def india_catalog(content=None):
    """Return equipment evidence from the bundled historical catalog."""
    payload = json.loads(CATALOG.read_bytes() if content is None else content)
    if payload["metadata"].get("isSynthetic", False) is not False:
        raise ValueError("Expected public India station catalog")
    stations = {}
    for station in payload["stations"]:
        if (station["dataSource"] not in {"openchargemap", "public_station_listing"}
                or station["stationType"] == "mobile"
                or station.get("sourceAccessTypeId") == 2
                or station["catalogStatus"] not in {"operational", "partly_operational", "listed"}
                or not station.get("sourceUrl") or not in_india_envelope(station["coordinates"])):
            continue
        equipment = ccs2_equipment(station)
        if equipment is not None:
            point = station["coordinates"]
            stations[station["id"]] = CatalogStation(
                (point["lat"], point["lng"]), station["dataSource"], station["sourceUrl"], *equipment,
            )
    return stations


def ccs2_equipment(station):
    equipment = [item for item in (station.get("equipment") or ()) if item.get("connectorType") == "CCS2"]
    if not equipment or any(
        type(item.get("sourceQuantity")) is not int or item["sourceQuantity"] <= 0
        or not finite_number(item.get("sourcePowerKw")) or item["sourcePowerKw"] <= 0
        for item in equipment
    ):
        return None
    ports = sum(item["sourceQuantity"] for item in equipment)
    power = max(item["sourcePowerKw"] for item in equipment)
    if in_bounds("listed_ccs2_plugs", ports) and in_bounds("modeled_nameplate_kw_assumption", power):
        return ports, power
    return None


def in_bounds(field, value):
    low, high = BOUNDS[field]
    return finite_number(value) and low <= value <= high


def supported_drive(distance, minutes):
    if not in_bounds("distance_km", distance) or not in_bounds("provider_minutes", minutes):
        return False
    speed = distance * 60 / minutes
    return SPEED_RANGE[0] <= speed <= SPEED_RANGE[1]


def drive_peak(hour):
    return int(hour in (8, 9, 10, 17, 18, 19, 20))


def station_peak(hour):
    return int(hour in (8, 9, 10, 16, 17, 18, 19, 20))


def pack_split(row):
    start = row["charge_start_soc_pct"]
    target = row["charge_target_soc_pct"]
    total = row["usable_battery_kwh_assumption"] * (target - start) / 100
    high_fraction = min(target - start, max(0, target - 60)) / (target - start)
    return total, high_fraction


def features(kind, row):
    if kind in {"drive_time", "drive_energy"}:
        peak = drive_peak(row["hour_ist"])
        rain, weekend = row["rain_scenario"], row["weekend"]
        if kind == "drive_time":
            return peak, rain, weekend
        speed_squared = (row["distance_km"] * 60 / row["provider_minutes"] / 76) ** 2
        payload_fraction = row["payload_kg"] / 330
        return (speed_squared, peak, rain, weekend, payload_fraction, speed_squared * peak,
                speed_squared * rain, speed_squared * weekend, speed_squared * payload_fraction)
    peak = station_peak(row["arrival_hour_ist"])
    power_fraction = row["modeled_nameplate_kw_assumption"] / 100
    if kind == "tariff":
        return peak, power_fraction
    if kind == "charge":
        _, high_fraction = pack_split(row)
        return (high_fraction,)
    if kind == "bill":
        pack, _ = pack_split(row)
        return pack, peak * pack, power_fraction * pack
    ports, weekend = row["listed_ccs2_plugs"], row["weekend"]
    if kind == "availability":
        log_ports = log2(ports)
        return peak, weekend, log_ports, peak * log_ports, weekend * log_ports
    return ports, peak * ports, weekend * ports, (0.37 + 0.25 * peak + 0.13 * weekend) ** ports


def target_context(name, row):
    """Return scale, additive context and output limits in public units."""
    if name == DRIVE_TIME:
        return row["provider_minutes"], 0, row["distance_km"] * 60 / 115, 1440
    if name == ENERGY:
        return (row["distance_km"] * row["nominal_wh_per_km"] / 1000,
                row["hvac_kw"] * row["provider_minutes"] / 60, 0.000001, float("inf"))
    if name == ACTIVE:
        pack, _ = pack_split(row)
        ideal = 60 * pack / row["effective_charge_kw"]
        return ideal, 0, ideal, float("inf")
    if name == AVAILABILITY:
        return 1, 0, 0, 1
    if name in PORT_TARGETS:
        return 1, 0, 0, row["listed_ccs2_plugs"]
    return 1, 0, 0, float("inf")


def apply_model(name, row, coefficients):
    vector = features(KINDS[name], row)
    intercept, *weights = coefficients
    estimate = fsum((intercept, *(weight * value for weight, value in zip(weights, vector, strict=True))))
    if name == AVAILABILITY:
        estimate = 1 / (1 + exp(-max(-50, min(50, estimate))))
    scale, offset, low, high = target_context(name, row)
    return min(high, max(low, scale * estimate + offset))


def support_metadata(station_count):
    return {
        "connector": "CCS2", "vehicle_ids": list(VEHICLE_IDS),
        "road_providers": list(ROAD_PROVIDERS), "station_count": station_count,
        "latitude": [6, 38], "longitude": [67, 98],
        "provider_speed_kmh": list(SPEED_RANGE),
        "bounds": {field: list(span) for field, span in BOUNDS.items()},
    }


def target_metadata():
    return {
        name: {
            "selected": ("derived_from_energy" if name == ARRIVAL_SOC else
                         "logistic_regression" if name == AVAILABILITY else "ridge_regression"),
            "unit": spec.unit,
            "model_features": list(FEATURES[KINDS[name]]) if name in KINDS else [],
        }
        for name, spec in TARGETS.items()
    }


class RegionalPredictor:
    def __init__(self, metadata, coefficients, stations):
        self._metadata = metadata
        self._coefficients = coefficients
        self._stations = stations

    @property
    def metadata(self):
        return json.loads(json.dumps(self._metadata))

    def station(self, station_id):
        return self._stations.get(station_id)

    def _validate_row(self, name, row):
        if not isinstance(row, dict) or row.get("vehicle_id") not in VEHICLE_IDS:
            raise ValueError("Unsupported simulation vehicle")
        spec = TARGETS[name]
        if spec.kind == "drive":
            if row.get("road_provider") not in ROAD_PROVIDERS or not supported_drive(
                row.get("distance_km"), row.get("provider_minutes")
            ):
                raise ValueError("Unsupported road features")
            fields = (*spec.features, "nominal_wh_per_km")
        else:
            station = self.station(row.get("station_id"))
            if station is None or (row.get("listed_ccs2_plugs"), row.get("modeled_nameplate_kw_assumption")) != (
                station.listed_ports, station.modeled_nameplate_kw
            ):
                raise ValueError("Unsupported station identity or equipment")
            fields = spec.features
            if name in (ACTIVE, BILL):
                fields = (*fields, "effective_charge_kw")
        for field in fields:
            value = row.get(field)
            if field in {"weekend", "rain_scenario"}:
                valid = type(value) is bool
            else:
                valid = in_bounds(field, value)
                if field in {"hour_ist", "arrival_hour_ist", "listed_ccs2_plugs"}:
                    valid = valid and type(value) is int
            if not valid:
                raise ValueError(f"Invalid simulation feature: {field}")
        if name in (ACTIVE, BILL) and (
            row["charge_target_soc_pct"] - row["charge_start_soc_pct"] < 5
            or row["effective_charge_kw"] > min(row["vehicle_cap_kw_assumption"],
                                               row["modeled_nameplate_kw_assumption"])
        ):
            raise ValueError("Unsupported charging inputs")

    def predict(self, name, rows):
        if name not in TARGETS or not isinstance(rows, list):
            raise ValueError("Invalid simulation prediction request")
        values = []
        for row in rows:
            self._validate_row(name, row)
            if name == ARRIVAL_SOC:
                energy = apply_model(ENERGY, row, self._coefficients[ENERGY])
                value = max(0, row["departure_soc_pct"] - 100 * energy / row["usable_battery_kwh_assumption"])
            else:
                value = apply_model(name, row, self._coefficients[name])
            if not finite_number(value):
                raise ValueError("Invalid simulation model output")
            values.append(float(value))
        return values


def load_regional_bundle(path, metadata):
    path = Path(path)
    if (type(metadata["version"]) is not int or metadata["version"] != VERSION
            or metadata["schema"] != SCHEMA or metadata["source"] != SOURCE
            or metadata["simulation_only"] is not True
            or datetime.fromisoformat(metadata["created_at"]).utcoffset() is None
            or metadata["targets"] != target_metadata()):
        raise ValueError("Unsupported regional simulation release")
    hashes = metadata["hashes"]
    contents = {
        "station_catalog": CATALOG.read_bytes(),
        "coefficients.json": (path / "coefficients.json").read_bytes(),
        "evaluation.json": (path / "evaluation.json").read_bytes(),
    }
    if hashes != {name: sha256(raw).hexdigest() for name, raw in contents.items()}:
        raise ValueError("Regional simulation release checksum mismatch")
    stations = india_catalog(contents["station_catalog"])
    if metadata["support"] != support_metadata(len(stations)):
        raise ValueError("Regional simulation support mismatch")
    coefficients = json.loads(contents["coefficients.json"])
    if type(coefficients) is not dict or set(coefficients) != set(KINDS):
        raise ValueError("Regional simulation model registry mismatch")
    for name, weights in coefficients.items():
        if not (type(weights) is list and len(weights) == len(FEATURES[KINDS[name]]) + 1
                and all(finite_number(value) and abs(value) <= 1e4 for value in weights)):
            raise ValueError(f"Invalid regional simulation coefficients: {name}")
    return RegionalPredictor(metadata, coefficients, stations)
