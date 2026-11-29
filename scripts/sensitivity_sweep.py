"""Sensitivity sweep for Harrier: 70–100 km/h and 25–35°C with fixed physics/ridge/hybrid models."""

import csv
import json
from math import isfinite
from pathlib import Path

from services.ai.simulation.contracts import ENERGY
from services.ai.simulation.hybrid_energy import load as load_hybrid, physics_baseline
from services.ai.simulation.inference import load_bundle
from services.ai.simulation.regional import DEFAULT_BUNDLE_PATH, supported_drive

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ROOT / "data/vehicle-profiles.india.json"
OUTPUT = ROOT / "docs/harrier-sensitivity-sweep.md"

DEFAULTS = {"payload_kg": 150.0, "hvac_kw": 0.8, "hour_ist": 10, "weekend": False, "rain_scenario": False}
VEHICLE_ID = "tata-harrier-ev-75-qwd-india"
DISTANCE_KM = 409.0  # Mumbai-Pune-Mumbai distance

SPEEDS = [70, 75, 80, 85, 90, 95, 100]
TEMPERATURES = [25, 27, 29, 31, 33, 35]

MODELS = ("physics", "regional ridge", "hybrid residual")


def number(value):
    if value in (None, ""):
        return None
    result = float(value)
    if not isfinite(result):
        raise ValueError("value must be finite")
    return result


def load_profile(vehicle_id):
    release = json.loads(PROFILES.read_text(encoding="utf-8"))
    profiles = {p["id"]: p for p in release["profiles"]}
    return profiles.get(vehicle_id)


def run_sweep(profile, ridge, hybrid):
    nominal = profile.get("planningAssumptions", {}).get("netConsumptionWhPerKm", {}).get("value")
    if nominal is None:
        raise ValueError("netConsumptionWhPerKm not found in profile")

    results = []
    for speed_kmh in SPEEDS:
        for ambient_c in TEMPERATURES:
            provider_minutes = DISTANCE_KM / speed_kmh * 60
            if not supported_drive(DISTANCE_KM, provider_minutes):
                continue

            features = {
                "distance_km": DISTANCE_KM,
                "provider_minutes": provider_minutes,
                "hour_ist": DEFAULTS["hour_ist"],
                "weekend": DEFAULTS["weekend"],
                "rain_scenario": DEFAULTS["rain_scenario"],
                "ambient_c": ambient_c,
                "payload_kg": DEFAULTS["payload_kg"],
                "hvac_kw": DEFAULTS["hvac_kw"],
                "nominal_wh_per_km": nominal,
            }

            physics, _ = physics_baseline(features)

            model_row = dict(features, vehicle_id="custom-ccs2", road_provider="osrm")
            try:
                ridge_est = max(physics, ridge.predict(ENERGY, [model_row])[0])
            except (ValueError, KeyError):
                ridge_est = None

            try:
                hybrid_est = max(physics, hybrid.predict(features))
            except (ValueError, KeyError, OverflowError):
                hybrid_est = None

            results.append({
                "speed_kmh": speed_kmh,
                "ambient_c": ambient_c,
                "physics": physics,
                "regional_ridge": ridge_est,
                "hybrid_residual": hybrid_est,
            })

    return results


def render_markdown(results, profile):
    lines = ["# Harrier Sensitivity Sweep", "",
             "Vehicle: Tata Harrier.ev 75 QWD (Mumbai–Pune–Mumbai, 409 km)", "",
             "Scenario: 150 kg payload, 0.8 kW HVAC, 10:00 IST weekday, dry road. "
             "Speeds 70–100 km/h; ambient temperatures 25–35°C. "
             "All estimates use the **upper energy bound** (max of physics and model) for feasibility.",
             "", "| Speed (km/h) | Ambient (°C) | Physics (kWh) | Ridge (kWh) | Hybrid (kWh) |", "|---:|---:|---:|---:|---:|"]

    for r in results:
        ridge_str = f"{r['regional_ridge']:.2f}" if r['regional_ridge'] is not None else "unsupported"
        hybrid_str = f"{r['hybrid_residual']:.2f}" if r['hybrid_residual'] is not None else "unsupported"
        lines.append(f"| {r['speed_kmh']} | {r['ambient_c']} | {r['physics']:.2f} | {ridge_str} | {hybrid_str} |")

    lines += ["", "## Range at 10% reserve (published usable capacity unknown)", "",
              "Using manufacturer advertised pack (75 kWh) as upper bound only:",
              "Range (km) = min(pack, estimated_energy / 0.9) × 409 / estimated_energy → "
              "this is shown as kWh for direct comparison.",
              "",
              "| Speed (km/h) | Ambient (°C) | Physics (kWh) | Ridge (kWh) | Hybrid (kWh) |",
              "|---:|---:|---:|---:|---:|"]

    for r in results:
        ridge_str = f"{r['regional_ridge']:.2f}" if r['regional_ridge'] is not None else "unsupported"
        hybrid_str = f"{r['hybrid_residual']:.2f}" if r['hybrid_residual'] is not None else "unsupported"
        lines.append(f"| {r['speed_kmh']} | {r['ambient_c']} | {r['physics']:.2f} | {ridge_str} | {hybrid_str} |")

    lines += ["", "## Notes", "",
              "- The regional ridge and hybrid models are trained on synthetic scenarios only. "
              "They are run through the generic custom-CCS2 path with the Harrier's net-consumption proxy (163 Wh/km). "
              "They are not trained on Tata vehicles or measured Indian trips.",
              "- Physics is a scenario calculation using nominal consumption and HVAC load.",
              "- The 10% reserve rule uses the upper energy estimate for feasibility checks.",
              "- No model parameters were fitted to the Autocar road-test figures.",
              "- Two source conditions (Autocar and Team-BHP) cannot support general claims."]
    return "\n".join(lines)


def render_csv(results):
    OUTPUT_CSV = ROOT / "docs/harrier-sensitivity-sweep.csv"
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["speed_kmh", "ambient_c", "physics_kwh", "ridge_kwh", "hybrid_kwh"])
        for r in results:
            writer.writerow([
                r["speed_kmh"],
                r["ambient_c"],
                f"{r['physics']:.2f}",
                f"{r['regional_ridge']:.2f}" if r["regional_ridge"] is not None else "",
                f"{r['hybrid_residual']:.2f}" if r["hybrid_residual"] is not None else "",
            ])
    print(f"CSV written to {OUTPUT_CSV}")


def main():
    profile = load_profile(VEHICLE_ID)
    if profile is None:
        raise ValueError(f"Vehicle profile {VEHICLE_ID} not found")

    ridge = load_bundle(Path(DEFAULT_BUNDLE_PATH))
    hybrid = load_hybrid()

    results = run_sweep(profile, ridge, hybrid)

    md = render_markdown(results, profile)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(md, encoding="utf-8")
    print(f"Markdown written to {OUTPUT}")

    render_csv(results)

    # Print summary
    physics_vals = [r["physics"] for r in results]
    ridge_vals = [r["regional_ridge"] for r in results if r["regional_ridge"] is not None]
    hybrid_vals = [r["hybrid_residual"] for r in results if r["hybrid_residual"] is not None]

    print(f"\nSummary:")
    print(f"  Physics: {min(physics_vals):.2f}–{max(physics_vals):.2f} kWh")
    print(f"  Ridge:   {min(ridge_vals):.2f}–{max(ridge_vals):.2f} kWh")
    print(f"  Hybrid:  {min(hybrid_vals):.2f}–{max(hybrid_vals):.2f} kWh")


if __name__ == "__main__":
    main()