"""Shared, estimator-independent schema for VoltPath simulation bundles."""

from dataclasses import dataclass
from hashlib import sha256
from math import isfinite
from pathlib import Path

BUNDLE_VERSION = 1
SCHEMA = "india-simulation-v2"
SOURCE = "synthetic_simulation"
RELEASE = "2026-11-28.1"
DRIVE = ("distance_km", "provider_minutes", "hour_ist", "weekend", "rain_scenario",
         "ambient_c", "payload_kg", "hvac_kw")
STATION = ("listed_ccs2_plugs", "modeled_nameplate_kw_assumption", "arrival_hour_ist", "weekend")
CHARGE = STATION + ("usable_battery_kwh_assumption", "charge_start_soc_pct",
                    "charge_target_soc_pct", "vehicle_cap_kw_assumption")
SOC = ("departure_soc_pct", "usable_battery_kwh_assumption")
BOOL_FIELDS = {"weekend", "rain_scenario"}
INTEGER_FIELDS = {"hour_ist", "arrival_hour_ist", "listed_ccs2_plugs"}
AVAILABILITY = "synthetic_available_probability"
ENERGY = "synthetic_required_pack_kwh"
ARRIVAL_SOC = "synthetic_arrival_soc_pct"
DRIVE_TIME = "synthetic_drive_minutes"
PORT_TARGETS = {"synthetic_free_plugs", "synthetic_occupied_plugs"}
SOURCE_FILES = {
    "v1": {
        "manifest.json": "cc4be6022388d2348b4230537f144bcbbcaeed1bad097c4fc4e976d615ef5cea",
        "drive.jsonl": "ddedf0406074250e1a1c4791980829150f2adc5deda4f94a13eaf01109cc56c1",
        "station.jsonl": "7f2e3ee4b18e03651dee1fa84638301f2e793bd8d29790e7c62a479c28fff39b",
    },
    "v2": {
        "manifest.json": "8b3ff547ac068b76aecc3c413a1681672c6f44f50e69f608aa336aec2092b1f3",
        "drive.jsonl": "36a0650a648272e8ec6ed5ffdc09f05543d095cc2cecbb52eed042c4453f61ff",
        "station.jsonl": "2376edad654d3e3ca8be380715b697d80daa674ed97064ff2129b85ffd56278b",
    },
}


@dataclass(frozen=True)
class Target:
    kind: str
    features: tuple[str, ...]
    unit: str
    transform: str = "identity"
    divisor: int = 1


TARGETS = {
    DRIVE_TIME: Target("drive", DRIVE, "minutes", "provider_minutes"),
    ENERGY: Target("drive", DRIVE, "kWh", "nominal_pack_kwh"),
    ARRIVAL_SOC: Target("drive", DRIVE + SOC, "percentage points", "derived_soc"),
    "synthetic_occupied_plugs": Target("station", STATION, "plugs"),
    "synthetic_free_plugs": Target("station", STATION, "plugs"),
    "synthetic_queue_length": Target("station", STATION, "vehicles"),
    "synthetic_wait_minutes": Target("station", STATION, "minutes"),
    "synthetic_active_charge_minutes": Target("station", CHARGE, "minutes"),
    "synthetic_tariff_paise_per_kwh": Target("station", STATION, "INR/kWh", divisor=100),
    "synthetic_bill_paise": Target("station", CHARGE, "INR", divisor=100),
    AVAILABILITY: Target("station", STATION, "probability"),
}


def file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def finite_number(value):
    """Reject booleans and non-JSON numeric types for numeric features."""
    return type(value) in (int, float) and isfinite(value)
