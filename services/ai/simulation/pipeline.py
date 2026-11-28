"""Generate, validate, and train offline models on the India simulation."""

import argparse
import json
import math
import platform
from itertools import zip_longest
from pathlib import Path
from tempfile import TemporaryDirectory

from . import dataset as sim

DEFAULT_OUTPUT = sim.ROOT / ".voltpath" / sim.SCHEMA


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8")


def generate(output, config, refs):
    config.validate()
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "run"
        stage.mkdir()
        manifest = {
            "schema_version": sim.SCHEMA, "label_source": sim.LABEL_SOURCE,
            "assumptions": vars(config), "input_sha256": refs.hashes,
            "split_protocol": sim.split_protocol(config),
            "generator_sha256": sim.sha256(Path(sim.__file__)),
            "python_version": platform.python_version(), "datasets": {},
        }
        for kind in sim.DATASETS:
            path = stage / f"{kind}.jsonl"
            count = 0
            with path.open("w", encoding="utf-8", newline="\n") as stream:
                for row in sim.rows(config, refs, kind):
                    stream.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
                    count += 1
            manifest["datasets"][kind] = {"rows": count, "sha256": sim.sha256(path)}
        write_json(stage / "manifest.json", manifest)
        validate(stage, refs)
        stage.rename(output)


def validate_drive(row):
    time = row["synthetic_drive_minutes"]
    battery = row["usable_battery_kwh_assumption"]
    start = row["departure_soc_pct"]
    required = row["synthetic_required_pack_kwh"]
    arrival = row["synthetic_arrival_soc_pct"]
    remaining = start - 100 * required / battery
    sim.require(time > 0 and 0 < row["distance_km"] <= 115 * time / 60 + 1e-9,
                "Drive time implies an invalid speed")
    sim.require(0 <= row["reserve_soc_pct"] <= start <= 100 and battery > 0 and required > 0,
                "Invalid SOC or pack demand")
    sim.require(row["synthetic_completed"] == (remaining >= 0), "Incorrect trip completion")
    if remaining >= 0:
        sim.require(0 <= arrival <= start and math.isclose(arrival, remaining),
                    "Arrival SOC violates energy balance")
    else:
        sim.require(arrival is None, "Trip with insufficient energy has an arrival SOC")
    sim.require(row["synthetic_meets_reserve"] == (remaining >= row["reserve_soc_pct"]),
                "Incorrect reserve outcome")


def validate_station(row):
    residual = row["synthetic_residual_service_minutes"]
    queued = row["synthetic_queue_service_minutes"]
    unavailable = row["synthetic_unavailable_plugs"]
    occupied = row["synthetic_occupied_plugs"]
    free = row["synthetic_free_plugs"]
    ports = row["listed_ccs2_plugs"]
    sim.require(0 <= unavailable < ports and 0 <= occupied <= ports and 0 <= free <= ports
                and unavailable + occupied + free == ports, "Port counts do not balance")
    sim.require(len(residual) == ports - unavailable and all(t >= 0 for t in residual)
                and sum(t > 0 for t in residual) == occupied, "Invalid residual service time")
    sim.require(len(queued) == row["synthetic_queue_length"] and all(t > 0 for t in queued)
                and (free == 0 or not queued), "Invalid FCFS queue length")
    wait = row["synthetic_wait_minutes"]
    sim.require(math.isclose(wait, sim.queue_wait(residual, queued)) and (wait == 0) == (free > 0),
                "Wait contradicts port and queue state")
    start = row["charge_start_soc_pct"]
    target = row["charge_target_soc_pct"]
    battery = row["usable_battery_kwh_assumption"]
    pack = row["synthetic_pack_added_kwh"]
    metered = row["synthetic_billed_kwh"]
    efficiency = row["synthetic_efficiency"]
    rate = row["synthetic_tariff_paise_per_kwh"]
    fee = row["synthetic_session_fee_paise"]
    tax = row["synthetic_tax_fraction"]
    shared = row["synthetic_power_share_fraction"]
    low = row["synthetic_low_soc_taper_fraction"]
    high = row["synthetic_high_soc_taper_fraction"]
    available = min(row["modeled_nameplate_kw_assumption"], row["vehicle_cap_kw_assumption"]) * shared
    active = row["synthetic_active_charge_minutes"]
    sim.require(0 < battery and 10 <= start < target <= 80 and 0 < efficiency <= 1,
                "Charging SOC or efficiency out of bounds")
    sim.require(math.isclose(pack, battery * (target - start) / 100)
                and math.isclose(pack, metered * efficiency), "Charging energy does not balance")
    sim.require(0 < high <= low <= 1 and 0 < shared <= 1 and available > 0 and active > 0,
                "Charging power or time out of bounds")
    low_gain = battery * max(0, min(target, 60) - start) / 100
    expected = 60 * (low_gain / low + (pack - low_gain) / high) / available / efficiency
    sim.require(math.isclose(active, expected) and metered * 60 / active <= available + 1e-9,
                "Active charging time exceeds power envelope or disagrees with taper")
    sim.require(rate > 0 and fee >= 0 and 0 <= tax <= 1
                and row["synthetic_bill_paise"] == sim.bill_paise(metered, rate, fee, tax),
                "Bill does not match metered kWh, tariff, fee and tax")


def validate(output, refs):
    manifest = sim.read_json(output / "manifest.json")
    sim.require(manifest["schema_version"] == sim.SCHEMA and manifest["label_source"] == sim.LABEL_SOURCE,
                "Expected a synthetic dataset manifest")
    sim.require(manifest["input_sha256"] == refs.hashes, "Reference files differ from manifest")
    sim.require(manifest["generator_sha256"] == sim.sha256(Path(sim.__file__)),
                "Generator differs from manifest")
    config = sim.Assumptions(**manifest["assumptions"])
    config.validate()
    sim.require(manifest["split_protocol"] == sim.split_protocol(config), "Split protocol differs from manifest")
    scenario_splits = {}
    scenario_batteries = {}
    row_ids = set()
    counts = {}
    for kind, check in (("drive", validate_drive), ("station", validate_station)):
        path = output / f"{kind}.jsonl"
        dataset = manifest["datasets"][kind]
        sim.require(dataset["sha256"] == sim.sha256(path), f"{kind} hash mismatch")
        counts[kind] = dict.fromkeys(sim.SPLITS, 0)
        with path.open(encoding="utf-8") as stream:
            for line_no, (line, expected) in enumerate(
                zip_longest(stream, sim.rows(config, refs, kind)), 1,
            ):
                where = f"{path.name}:{line_no}"
                sim.require(line is not None and expected is not None, f"{where}: row count mismatch")
                row = json.loads(line)
                # Compare canonical JSON to catch type drift (including true vs 1) and extra fields.
                sim.require(json.dumps(row, sort_keys=True, allow_nan=False) ==
                            json.dumps(expected, sort_keys=True, allow_nan=False),
                            f"{where}: row differs from schema, reference or seeded replay")
                check(row)
                row_id = row["row_id"]
                scenario = row["scenario_id"]
                split = row["split"]
                battery = row["usable_battery_kwh_assumption"]
                sim.require(row_id not in row_ids, f"{where}: duplicate row")
                sim.require(scenario_splits.setdefault(scenario, split) == split,
                            f"{where}: scenario crosses holdout")
                sim.require(scenario_batteries.setdefault(scenario, battery) == battery,
                            f"{where}: scenario changes usable capacity")
                row_ids.add(row_id)
                counts[kind][split] += 1
        sim.require(sum(counts[kind].values()) == dataset["rows"], f"{kind} manifest count mismatch")
    return {
        "checks": ["pinned_reference_hashes", "artifact_hashes", "exact_schema_and_seeded_replay",
                   "unique_row_ids", "grouped_split", "drive_speed_and_pack_balance",
                   "charger_capacity_and_fcfs_wait", "charging_soc_energy_power_time", "bill_balance"],
        "rows": counts,
        "scenarios": {split: list(scenario_splits.values()).count(split) for split in sim.SPLITS},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("generate", "validate", "train", "run"))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--config", type=Path, help="JSON overrides for generation assumptions")
    args = parser.parse_args()
    output = args.output.resolve()
    generating = args.action in ("generate", "run")
    try:
        refs = sim.References()
        sim.require(generating or args.config is None, "--config applies only when generating")
        if generating:
            sim.require(not output.exists(), f"Output already exists: {output}")
            overrides = sim.read_json(args.config) if args.config else {}
            output.parent.mkdir(parents=True, exist_ok=True)
            generate(output, sim.Assumptions(**overrides), refs)
        if args.action != "generate":
            validation = validate(output, refs)
            print(json.dumps(validation, sort_keys=True))
        if args.action in ("train", "run"):
            from .training import train
            print(json.dumps(train(output, validation)["targets"], sort_keys=True))
        print(output)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
