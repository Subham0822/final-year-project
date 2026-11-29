"""Capture frozen predeparture energy candidates for one issued pilot slot.

This writes a restricted snapshot only; it never reads outcomes or scores a trip.
The custodian keeps the output outside Git and links its digest to the later
measured_trips record in the restricted issuance ledger.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import sys

from services.ai.simulation.contracts import ENERGY
from services.ai.simulation.hybrid_energy import load as load_hybrid, physics_baseline
from services.ai.simulation.inference import load_bundle
from services.ai.simulation.regional import DEFAULT_BUNDLE_PATH, supported_drive

# Add scripts directory to path for predeparture_ledger import
sys.path.insert(0, str(Path(__file__).resolve().parent))
from predeparture_ledger import store_snapshot


ROOT = Path(__file__).resolve().parents[1]
CAPACITY = {"tata-nexon-ev-30-india": 30, "tata-nexon-ev-45-india": 45}


def _instant(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("Timestamp lacks a UTC offset")
    return parsed


def _digest(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def capture(database: Path, plan_id: str, route_id: str, vehicle_code: str,
            snapshot_at: datetime | None = None) -> dict:
    if vehicle_code not in CAPACITY:
        raise ValueError("Unsupported pilot vehicle code")
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
        row = connection.execute(
            "SELECT created_at, payload_json, response_json FROM recommendations WHERE id = ?", (plan_id,)
        ).fetchone()
    if row is None:
        raise ValueError("Saved plan not found")
    planned_at, payload, response = _instant(row[0]), json.loads(row[1]), json.loads(row[2])
    snapshot_at = snapshot_at or datetime.now(UTC)
    departure_at = _instant(payload["departureTime"])
    if planned_at >= snapshot_at or snapshot_at >= departure_at:
        raise ValueError("Plan and snapshot must both precede planned departure")
    if payload["vehicle"]["batteryCapacityKwh"] != CAPACITY[vehicle_code]:
        raise ValueError("Saved plan battery capacity does not match declared pilot trim")
    routes = [response.get("bestRoute"), *(response.get("alternatives") or []), *(response.get("paretoRoutes") or [])]
    route = next((item for item in routes if item and item.get("id") == route_id), None)
    if route is None or route.get("feasible") is not True or not route.get("roadLegs"):
        raise ValueError("Selected feasible saved route with ordered road legs is required")

    predictor = load_bundle(DEFAULT_BUNDLE_PATH)
    hybrid = load_hybrid()
    vehicle = payload["vehicle"]
    nominal_wh = 1000 / vehicle["efficiencyKmPerKwh"]
    # The normal planner's server-owned scenario is pinned in routing_service.main.
    scenario = {"rain_scenario": False, "ambient_c": 30, "payload_kg": 100, "hvac_kw": 0.97}
    legs = []
    for index, leg in enumerate(route["roadLegs"]):
        departure_stamp = leg.get("expectedDepartureAt")
        if departure_stamp is None:
            legs.append({
                "index": index, "routeLeg": leg, "features": None,
                "candidates": {name: {"supported": False, "reason": "missing_frozen_departure_time"}
                               for name in ("physics", "regional_ridge", "hybrid_residual")},
            })
            continue
        when = _instant(departure_stamp)
        features = {
            "distance_km": leg["distanceKm"], "provider_minutes": leg.get("providerDriveMinutes"),
            "hour_ist": when.hour, "weekend": when.weekday() >= 5,
            "nominal_wh_per_km": nominal_wh, **scenario,
        }
        support = supported_drive(features["distance_km"], features["provider_minutes"])
        candidates: dict[str, dict] = {}
        if support:
            physics, _ = physics_baseline(features)
            candidates["physics"] = {"supported": True, "energyKwh": physics}
            try:
                # The MR capture code has no direct regional-model category;
                # this declared custom CCS2 mapping uses its saved plan inputs.
                model_row = {**features, "vehicle_id": "custom-ccs2", "road_provider": leg["routeSource"]}
                ridge, = predictor.predict(ENERGY, [model_row])
                candidates["regional_ridge"] = {"supported": True, "energyKwh": max(physics, ridge)}
            except (ValueError, TypeError, KeyError) as exc:
                candidates["regional_ridge"] = {"supported": False, "reason": type(exc).__name__}
            try:
                candidates["hybrid_residual"] = {
                    "supported": True, "energyKwh": max(physics, hybrid.predict(features)),
                }
            except (ValueError, TypeError, KeyError) as exc:
                candidates["hybrid_residual"] = {"supported": False, "reason": type(exc).__name__}
        else:
            candidates = {name: {"supported": False, "reason": "unsupported_road_leg"}
                          for name in ("physics", "regional_ridge", "hybrid_residual")}
        legs.append({"index": index, "routeLeg": leg, "features": features, "candidates": candidates})
    frozen = {
        "schema": "voltpath-predeparture-candidates-v1", "source": "isolated_pretrip_snapshot",
        "planId": plan_id, "routeId": route_id, "vehicleCode": vehicle_code,
        "plannedAt": planned_at.isoformat(), "snapshotAt": snapshot_at.isoformat(),
        "plannedDepartureAt": departure_at.isoformat(),
        "savedPlanDigest": _digest({"payload": payload, "response": response}),
        "scenarioBasis": "normal_planner_automatic_model_inputs_v1",
        "vehicleMapping": "custom-ccs2 with saved capacity and efficiency; MR has no dedicated regional category",
        "artifacts": {
            "regionalBundleSha256": sha256((Path(DEFAULT_BUNDLE_PATH) / "bundle.json").read_bytes()).hexdigest(),
            "hybridCardSha256": sha256((ROOT / "services/ai/data/hybrid-energy-v1/card.json").read_bytes()).hexdigest(),
            "hybridModelSha256": sha256((ROOT / "services/ai/data/hybrid-energy-v1/model.joblib").read_bytes()).hexdigest(),
        },
        "legs": legs,
    }
    return frozen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("plan_id")
    parser.add_argument("route_id")
    parser.add_argument("vehicle_code", choices=CAPACITY)
    parser.add_argument("output", type=Path, help="Restricted output outside the repository")
    parser.add_argument("--ledger", action="store_true", help="Also store in predeparture ledger")
    args = parser.parse_args()
    snapshot = capture(args.database, args.plan_id, args.route_id, args.vehicle_code)
    content = json.dumps(snapshot, sort_keys=True, indent=2, allow_nan=False).encode() + b"\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(content)
    print(f"Predeparture snapshot SHA-256: {sha256(content).hexdigest()}")

    if args.ledger:
        ledger_id = store_snapshot(snapshot)
        print(f"Ledger entry created: {ledger_id}")


if __name__ == "__main__":
    main()
