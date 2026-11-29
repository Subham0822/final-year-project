"""Offline, fixed-scenario comparison with published Indian EV road tests.

Defaults were fixed before the first run: 80 km/h average, 150 kg payload when
load is unknown (75 kg/person when a count is published), 30 C ambient, 0.8 kW
HVAC, 10:00 IST weekday, dry road. These are scenario inputs, not test facts.
No model parameter or energy multiplier is fitted to the road-test figures.
"""

import argparse
import csv
import json
from math import isfinite
from pathlib import Path
from urllib.parse import urlparse

from services.ai.simulation.contracts import ENERGY
from services.ai.simulation.hybrid_energy import load as load_hybrid, physics_baseline
from services.ai.simulation.inference import load_bundle
from services.ai.simulation.regional import DEFAULT_BUNDLE_PATH, supported_drive

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "data/reference_trips.csv"
PROFILES = ROOT / "data/vehicle-profiles.india.json"
REPORT = ROOT / "docs/comparison-against-published-road-tests.md"
REQUIRED = {"trip_id", "vehicle_profile_id", "route", "published_date", "source_url",
            "distance_km", "battery_used_percent", "energy_kwh", "reported_wh_per_km",
            "reported_km_per_kwh", "passengers", "ac_setpoint_c", "source_conditions", "missing_notes"}
DEFAULTS = {"speed_kmh": 80.0, "payload_kg": 150.0, "ambient_c": 30.0,
            "hvac_kw": 0.8, "hour_ist": 10, "weekend": False, "rain_scenario": False}
MODELS = ("physics", "regional ridge", "hybrid residual")


def load_rows(path=CSV):
    with Path(path).open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        missing = REQUIRED - set(reader.fieldnames or ())
        if missing:
            raise ValueError("reference CSV missing required columns: " + ", ".join(sorted(missing)))
        rows = list(reader)
    if not rows:
        raise ValueError("reference CSV has no rows")
    for number, row in enumerate(rows, 2):
        url = urlparse(row["source_url"])
        if url.scheme != "https" or not url.netloc:
            raise ValueError(f"reference CSV row {number} needs a published https source URL")
        try:
            distance = float(row["distance_km"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"reference CSV row {number} needs distance_km") from exc
        if not isfinite(distance) or distance <= 0:
            raise ValueError(f"reference CSV row {number} needs positive distance_km")
    return rows


def number(value):
    if value in (None, ""):
        return None
    result = float(value)
    if not isfinite(result):
        raise ValueError("reference figure must be finite")
    return result


def published_energy(row, profile):
    distance = number(row["distance_km"])
    if number(row["energy_kwh"]) is not None:
        return number(row["energy_kwh"]), "published total kWh"
    if number(row["reported_wh_per_km"]) is not None:
        return distance * number(row["reported_wh_per_km"]) / 1000, "published Wh/km × distance"
    if number(row["reported_km_per_kwh"]) is not None:
        return distance / number(row["reported_km_per_kwh"]), "published km/kWh × distance"
    if number(row["battery_used_percent"]) is not None:
        usable = profile["specifications"]["manufacturerUsableBatteryKwh"]["value"]
        if usable is not None:
            return usable * number(row["battery_used_percent"]) / 100, "published battery % × manufacturer usable kWh"
    return None, "usable battery kWh and direct energy figure unpublished"


def compare(rows, profiles, ridge=None, hybrid=None):
    output = []
    for row in rows:
        profile = profiles.get(row["vehicle_profile_id"])
        item = {"row": row, "models": {}}
        output.append(item)
        if profile is None:
            item["skip"] = "vehicle profile absent"
            continue
        nominal = profile.get("planningAssumptions", {}).get("netConsumptionWhPerKm", {}).get("value")
        if nominal is None:
            item["skip"] = "required vehicle net-consumption specification unknown"
            continue
        published, basis = published_energy(row, profile)
        if published is None:
            item["skip"] = basis
            continue
        distance = number(row["distance_km"])
        passengers = number(row["passengers"])
        payload = passengers * 75 if passengers is not None else DEFAULTS["payload_kg"]
        features = {"distance_km": distance, "provider_minutes": distance / DEFAULTS["speed_kmh"] * 60,
                    "hour_ist": DEFAULTS["hour_ist"], "weekend": DEFAULTS["weekend"],
                    "rain_scenario": DEFAULTS["rain_scenario"], "ambient_c": DEFAULTS["ambient_c"],
                    "payload_kg": payload, "hvac_kw": DEFAULTS["hvac_kw"],
                    "nominal_wh_per_km": nominal}
        item["published_kwh"] = published
        item["published_basis"] = basis
        item["features"] = features
        physics, _ = physics_baseline(features)
        item["models"]["physics"] = physics
        if not supported_drive(distance, features["provider_minutes"]):
            item["models"]["regional ridge"] = "unsupported road distance/speed"
            item["models"]["hybrid residual"] = "unsupported road distance/speed"
            continue
        if ridge is None:
            ridge = load_bundle(Path(DEFAULT_BUNDLE_PATH))
        if hybrid is None:
            hybrid = load_hybrid()
        model_row = dict(features, vehicle_id="custom-ccs2", road_provider="osrm")
        try:
            item["models"]["regional ridge"] = max(physics, ridge.predict(ENERGY, [model_row])[0])
        except (ValueError, KeyError) as exc:
            item["models"]["regional ridge"] = "unsupported: " + str(exc)
        try:
            item["models"]["hybrid residual"] = max(physics, hybrid.predict(features))
        except (ValueError, KeyError, OverflowError) as exc:
            item["models"]["hybrid residual"] = "unsupported: " + str(exc)
    return output


def render(results):
    lines = ["# Comparison against published road tests", "",
             "All source numbers below are **published figures (not our measurements)**. "
             "The 20-trip pilot was canceled before participant trips; its protocol is designed, not executed.", "",
             "Scenario defaults fixed before the first run: 80 km/h average speed; 75 kg per reported "
             "passenger, otherwise 150 kg payload; 30°C ambient; 0.8 kW HVAC; 10:00 IST weekday; dry road. "
             "Reported AC setpoints and drive modes are recorded but cannot be mapped to measured HVAC load "
             "or a model mode coefficient. These defaults are not claims about the tests.", "",
             "| Published road test and source | Published figures (not our measurements) | Model | Estimate (kWh) | Published (kWh) | Absolute difference (kWh) | Difference (%) |",
             "|---|---|---|---:|---:|---:|---:|"]
    for item in results:
        row = item["row"]
        source = f"[{row['trip_id']}]({row['source_url']})"
        figures = f"{row['distance_km']} km; {row['battery_used_percent'] or 'unknown'}% battery used"
        if row["reported_wh_per_km"]:
            figures += f"; {row['reported_wh_per_km']} Wh/km"
        if row["reported_km_per_kwh"]:
            figures += f"; {row['reported_km_per_kwh']} km/kWh"
        if "skip" in item:
            lines.append(f"| {source} | {figures} | skipped: {item['skip']} | — | — | — | — |")
            continue
        for model in MODELS:
            estimate = item["models"].get(model, "unsupported")
            if isinstance(estimate, str):
                lines.append(f"| {source} | {figures} | {model}: {estimate} | — | {item['published_kwh']:.2f} | — | — |")
            else:
                difference = abs(estimate - item["published_kwh"])
                lines.append(f"| {source} | {figures} | {model} | {estimate:.2f} | {item['published_kwh']:.2f} | {difference:.2f} | {difference / item['published_kwh'] * 100:.1f}% |")
    lines += ["", "## Conditions and limits", ""]
    for item in results:
        row = item["row"]
        lines.append(f"- [{row['trip_id']}]({row['source_url']}), published {row['published_date']}: "
                     f"route {row['route'] or 'not specified'}; passengers {row['passengers'] or 'not specified'}; "
                     f"AC setpoint {row['ac_setpoint_c'] + '°C' if row['ac_setpoint_c'] else 'not specified'}; "
                     f"drive setting {row.get('drive_setting') or 'not specified'}; "
                     f"regen {row.get('regen_levels') or 'not specified'}. "
                     f"Source conditions: {row.get('source_conditions') or 'not detailed'}. "
                     f"Missing: {row.get('missing_notes') or 'not detailed'}. "
                     f"{'Comparison skipped: ' + item['skip'] + '. ' if 'skip' in item else ''}"
                     "Speed profile, ambient temperature, actual payload and HVAC draw are partially or wholly unknown.")
    lines += ["", "For the Harrier, Autocar's 167 Wh/km and 5.89 km/kWh figures do not convert "
              "to exactly the same energy per km (5.89 km/kWh is about 169.8 Wh/km). The table "
              "uses the directly reported 167 Wh/km; the difference may reflect rounding or separate "
              "calculations and is not resolved here.", "",
              "The ridge and hybrid releases were trained on synthetic scenarios. The regional ridge "
              "is run through the generic custom-CCS2 path using the sourced vehicle consumption proxy; "
              "it is not trained on either Tata variant. The physics figure is a scenario calculation. "
              "Battery percentage is not converted to kWh without manufacturer usable capacity. "
              "Autocar's Sierra city and highway article reports extrapolated ranges, with no published "
              "distance and energy or battery use per loop, so those loops have no CSV rows. "
              "Two source trips and partial test conditions cannot support general claims. "
              "No pooled average is calculated; no models were retrained or tuned for this comparison.", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=CSV)
    parser.add_argument("--profiles", type=Path, default=PROFILES)
    parser.add_argument("--output", type=Path, default=REPORT)
    args = parser.parse_args(argv)
    rows = load_rows(args.csv)
    release = json.loads(args.profiles.read_text(encoding="utf-8"))
    profiles = {p["id"]: p for p in release["profiles"]}
    result = render(compare(rows, profiles))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(result, encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
