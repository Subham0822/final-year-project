"""Offline simulation inputs and deterministic, provenance-bearing labels."""

import hashlib
import heapq
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RELEASE = "2026-11-28.1"
REGISTER = f"data/india-source-register.{RELEASE}.json"
EVIDENCE = f"data/india-reference-evidence.{RELEASE}.json"
VEHICLE = f"data/vehicle-presets.india.{RELEASE}.json"
CORRIDOR = "data/corridor.bengaluru-bhubaneswar.json"
SCHEMA = "india-simulation-v2"
SPLITS = ("train", "validation", "test")
EXPLORATORY_SCENARIOS = 1000
LABEL_SOURCE = "synthetic_simulation"
DATASETS = ("drive", "station")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class Assumptions:
    seed: int = 20261129
    scenarios: int = 1000
    test_scenarios: int = 200
    split_seed: int = 2901
    tariff_base_inr_per_kwh: tuple = (12.0, 21.0)
    session_fee_inr: tuple = (0.0, 20.0)
    tax_fraction: float = 0.18
    port_outage_probability: float = 0.08
    demand_probability: tuple = (0.12, 0.42)
    remaining_service_minutes: tuple = (5.0, 45.0)
    queued_service_minutes: tuple = (18.0, 55.0)
    traffic_multiplier: tuple = (0.90, 1.16)
    energy_multiplier: tuple = (0.92, 1.08)

    def validate(self):
        for name in ("seed", "split_seed", "scenarios", "test_scenarios"):
            require(type(getattr(self, name)) is int, f"{name} must be an integer")
        require(self.scenarios >= 20 and self.test_scenarios >= 1,
                "Use at least 20 development scenarios and one final test scenario")
        for name in (
            "tariff_base_inr_per_kwh", "session_fee_inr", "demand_probability",
            "remaining_service_minutes", "queued_service_minutes", "traffic_multiplier",
            "energy_multiplier",
        ):
            low, high = getattr(self, name)
            require(0 <= low <= high < math.inf, f"Invalid range for {name}")
        for name in (
            "tariff_base_inr_per_kwh", "remaining_service_minutes", "queued_service_minutes",
            "traffic_multiplier", "energy_multiplier",
        ):
            require(getattr(self, name)[0] > 0, f"{name} must be positive")
        for value in (self.tax_fraction, self.port_outage_probability, *self.demand_probability):
            require(0 <= value <= 1, "Fractions must be between 0 and 1")


@dataclass(frozen=True)
class Station:
    station_id: str
    listed_ports: int
    listed_kw: float
    modeled_nameplate_kw: float
    disposition: str
    listing_receipts: tuple
    original_refs: tuple


def station_references(register, evidence):
    rows = {row["id"]: row for row in evidence["stations"]}
    decisions = register["corridorAdjudication"]["perSite"]
    corpus = read_json(ROOT / CORRIDOR)
    stations = []
    for row in corpus["stations"]:
        station_id = row["id"]
        audited = rows[station_id]
        require(audited["baselineDisposition"] == "listing_reference", f"Excluded station {station_id}")
        ccs2 = [item for item in row["equipment"] if item["connectorType"] == "CCS2"]
        listed_kw = max(item["sourcePowerKw"] for item in ccs2)
        listed_ports = sum(item["sourceQuantity"] for item in ccs2)
        receipts = [audited["sourceReceipt"]]
        urls = [row["sourceUrl"]]
        modeled_kw = listed_kw
        decision = decisions[station_id]
        if decision == "matching_pin_disputed_rating":
            candidates = [
                float(candidate["ratingsAndCountAsPrinted"][0])
                for candidate in audited["beeNearbyCandidates"]
                if candidate["distanceMetres"] == 0 and candidate["connectorLabel"] == "CCS"
            ]
            require(candidates, f"No shared-pin rating for {station_id}")
            modeled_kw = min(listed_kw, *candidates)
            receipts.append("bee-29277")
        if row["locationSource"] == "bee_registry_coordinates":
            receipts.append("bee-29277")
            urls.extend(item["sourceUrl"] for item in row.get("additionalSources", []))
        require(set(receipts) <= register["requests"].keys(), f"Unregistered receipt for {station_id}")
        stations.append(Station(station_id, listed_ports, listed_kw, modeled_kw, decision,
                                tuple(sorted(set(receipts))), tuple(sorted(set(urls)))))

    require(len({station.station_id for station in stations}) == len(stations), "Duplicate station ID")
    return sorted(stations, key=lambda station: station.station_id)


class References:
    def __init__(self):
        self.register = read_json(ROOT / REGISTER)
        hashes = self.register["localInputsSha256"] | self.register["publishedArtifactsSha256"]
        self.hashes = {path: sha256(ROOT / path) for path in (REGISTER, CORRIDOR, EVIDENCE, VEHICLE)}
        for path in (CORRIDOR, EVIDENCE, VEHICLE):
            require(self.hashes[path] == hashes[path], f"Reference hash mismatch for {path}")
        evidence = read_json(ROOT / EVIDENCE)
        self.routes = evidence["routes"]
        self.stations = station_references(self.register, evidence)
        vehicle, = read_json(ROOT / VEHICLE)["presets"]
        self.vehicle = vehicle
        self.vehicle_assumptions = vehicle["planningAssumptions"]

    def vehicle_fields(self, rng):
        choices = self.vehicle_assumptions["usableBatteryKwh"]["sensitivityValues"]
        return {
            "vehicle_id": self.vehicle["id"],
            "vehicle_source_receipt": self.vehicle["sourceReceipt"],
            "usable_battery_kwh_assumption": rng.choice(choices),
        }


def drive_rows(rng, route, common, refs, config):
    hour = rng.randrange(24)
    weekend = rng.randrange(7) >= 5
    rain = rng.random() < 0.24
    ambient = round(rng.uniform(21, 40), 2)
    payload_kg = rng.randrange(70, 331, 10)
    hvac = round(max(0.2, 0.25 + 0.09 * (ambient - 22)) + 0.25 * rain, 4)
    # One shared traffic shock per sampled scenario, plus independent leg variation.
    traffic = rng.uniform(*config.traffic_multiplier)
    energy = rng.uniform(*config.energy_multiplier)
    battery = common["usable_battery_kwh_assumption"]
    reference = refs.routes[route]
    for index, leg in enumerate(reference["legs"]):
        distance = leg["distanceMetres"] / 1000
        provider_minutes = leg["rawDriveSeconds"] / 60
        reserve = refs.vehicle_assumptions["minimumArrivalSocPercent"]
        departure = rng.randint(50, 100)
        peak = hour in (8, 9, 10, 17, 18, 19, 20)
        drive_minutes = provider_minutes * traffic * rng.uniform(0.93, 1.10)
        drive_minutes *= 1 + 0.13 * peak + 0.11 * rain - 0.04 * weekend
        drive_minutes = max(drive_minutes, distance / 115 * 60)
        speed = distance / (drive_minutes / 60)
        base_wh_per_km = refs.vehicle_assumptions["netConsumptionWhPerKm"]["value"]
        wh_per_km = base_wh_per_km * (0.78 + 0.22 * (speed / 76) ** 2)
        wh_per_km *= energy * rng.uniform(0.95, 1.07) * (1 + 0.00022 * payload_kg + 0.07 * rain)
        required = distance * wh_per_km / 1000 + hvac * drive_minutes / 60
        remaining_soc = departure - 100 * required / battery
        yield common | {
            "row_id": f"{common['scenario_id']}:drive:{index}",
            "road_source_receipt": reference["sourceReceipt"],
            "road_source_url": reference["requestUrl"],
            "road_field_class": "provider_estimate",
            "leg_index": index, "leg_from": leg["from"], "leg_to": leg["to"],
            "distance_km": distance, "provider_minutes": provider_minutes,
            "hour_ist": hour, "weekend": weekend, "rain_scenario": rain,
            "ambient_c": ambient, "payload_kg": payload_kg, "hvac_kw": hvac,
            "departure_soc_pct": departure, "reserve_soc_pct": reserve,
            "synthetic_drive_minutes": drive_minutes,
            "synthetic_required_pack_kwh": required,
            "synthetic_completed": remaining_soc >= 0,
            "synthetic_arrival_soc_pct": remaining_soc if remaining_soc >= 0 else None,
            "synthetic_meets_reserve": remaining_soc >= reserve,
        }


def charge_energy_and_minutes(battery, start, target, available_kw, low_taper, high_taper, efficiency):
    low_soc_gain = max(0, min(target, 60) - start)
    high_soc_gain = target - start - low_soc_gain
    low_kwh = battery * low_soc_gain / 100
    high_kwh = battery * high_soc_gain / 100
    pack_kwh = low_kwh + high_kwh
    metered_kwh = pack_kwh / efficiency
    minutes = 60 / (available_kw * efficiency) * (low_kwh / low_taper + high_kwh / high_taper)
    return pack_kwh, metered_kwh, minutes


def queue_wait(residual_minutes, queued_service):
    work = list(residual_minutes)
    heapq.heapify(work)
    for minutes in queued_service:
        heapq.heapreplace(work, work[0] + minutes)
    return work[0]


def bill_paise(metered_kwh, rate_paise, fee_paise, tax_fraction):
    return round((metered_kwh * rate_paise + fee_paise) * (1 + tax_fraction))


def station_rows(rng, common, refs, config):
    hour = rng.randrange(24)
    weekend = rng.randrange(7) >= 5
    peak = hour in (8, 9, 10, 16, 17, 18, 19, 20)
    demand = rng.uniform(*config.demand_probability)
    charge = refs.vehicle_assumptions
    taper = charge["chargeTransferScenario"]
    start_min, target_max = charge["chargeEstimationWindowPercent"]
    vehicle_cap = charge["maxModeledDcInputKw"]

    for station in refs.stations:
        # Serviceable snapshots only. Published plugs bound modeled simultaneous slots.
        offline = sum(rng.random() < config.port_outage_probability for _ in range(station.listed_ports))
        offline = min(offline, station.listed_ports - 1)
        online = station.listed_ports - offline
        busy_probability = min(0.97, demand + 0.29 * peak + 0.16 * weekend + rng.uniform(0, 0.14))
        residuals = [
            rng.uniform(*config.remaining_service_minutes) if rng.random() < busy_probability else 0.0
            for _ in range(online)
        ]
        occupied = sum(minutes > 0 for minutes in residuals)
        queue_size = rng.randrange(1, 5) if occupied == online and rng.random() < busy_probability else 0
        queued = [rng.uniform(*config.queued_service_minutes) for _ in range(queue_size)]
        start = rng.randint(start_min, target_max - 10)
        target = rng.randint(max(start + 5, target_max - 14), target_max)
        shared = rng.uniform(*taper["sharedPowerFactor"])
        low_taper = rng.uniform(*taper["below60PercentNameplateFactor"])
        high_taper = rng.uniform(*taper["from60To80PercentNameplateFactor"])
        efficiency = rng.uniform(*taper["chargerToBatteryEfficiency"])
        available_kw = min(vehicle_cap, station.modeled_nameplate_kw) * shared
        pack, metered, minutes = charge_energy_and_minutes(
            common["usable_battery_kwh_assumption"], start, target, available_kw, low_taper, high_taper, efficiency,
        )
        rate = round(100 * rng.uniform(*config.tariff_base_inr_per_kwh)
                     * (1 + 0.16 * peak + 0.0016 * station.modeled_nameplate_kw))
        fee = round(100 * rng.uniform(*config.session_fee_inr))
        yield common | {
            "row_id": f"{common['scenario_id']}:station:{station.station_id}",
            "station_id": station.station_id,
            "station_listing_receipts": list(station.listing_receipts),
            "station_listing_urls": list(station.original_refs),
            "station_listing_disposition": station.disposition,
            "station_field_class": "dated_listing",
            "listed_ccs2_plugs": station.listed_ports,
            "listed_nameplate_kw": station.listed_kw,
            "modeled_nameplate_kw_assumption": station.modeled_nameplate_kw,
            "vehicle_cap_kw_assumption": vehicle_cap,
            "arrival_hour_ist": hour, "weekend": weekend,
            "charge_start_soc_pct": start, "charge_target_soc_pct": target,
            "synthetic_unavailable_plugs": offline,
            "synthetic_occupied_plugs": occupied,
            "synthetic_free_plugs": online - occupied,
            "synthetic_queue_length": queue_size,
            "synthetic_residual_service_minutes": residuals,
            "synthetic_queue_service_minutes": queued,
            "synthetic_wait_minutes": queue_wait(residuals, queued),
            "synthetic_power_share_fraction": shared,
            "synthetic_low_soc_taper_fraction": low_taper,
            "synthetic_high_soc_taper_fraction": high_taper,
            "synthetic_efficiency": efficiency,
            "synthetic_pack_added_kwh": pack,
            "synthetic_billed_kwh": metered,
            "synthetic_active_charge_minutes": minutes,
            "synthetic_tariff_paise_per_kwh": rate,
            "synthetic_session_fee_paise": fee,
            "synthetic_tax_fraction": config.tax_fraction,
            "synthetic_bill_paise": bill_paise(metered, rate, fee, config.tax_fraction),
        }


def split_protocol(config):
    first_test_index = max(config.scenarios, EXPLORATORY_SCENARIOS)
    return {
        "development_index_range": [0, config.scenarios],
        "final_test_index_range": [first_test_index, first_test_index + config.test_scenarios],
        "index_ranges_end_exclusive": True,
        "validation_rule": "first fifth of development IDs shuffled by split_seed",
        "previously_inspected_index_range": [0, EXPLORATORY_SCENARIOS],
    }


def split_scenarios(config):
    indices = list(range(config.scenarios))
    random.Random(config.split_seed).shuffle(indices)
    validation = set(indices[:config.scenarios // 5])
    groups = {index: "validation" if index in validation else "train" for index in range(config.scenarios)}
    test_start, test_end = split_protocol(config)["final_test_index_range"]
    groups.update(dict.fromkeys(range(test_start, test_end), "test"))
    return groups


def rows(config, refs, kind):
    route_ids = sorted(refs.routes)
    for index, split in split_scenarios(config).items():
        rng = random.Random(f"{config.seed}:{index}:vehicle")
        common = refs.vehicle_fields(rng) | {
            "schema_version": SCHEMA, "label_source": LABEL_SOURCE,
            "reference_release": RELEASE, "generator_seed": config.seed,
            "scenario_id": f"sim-{config.seed}-{index:06d}",
            "split": split,
        }
        rng = random.Random(f"{config.seed}:{index}:{kind}")
        if kind == "drive":
            yield from drive_rows(rng, route_ids[index % len(route_ids)], common, refs, config)
        else:
            yield from station_rows(rng, common, refs, config)
