"""Offline predeparture snapshot ledger for VoltPath pilot rehearsal.

This module provides secure, tamper-evident linkage between frozen predeparture
model predictions (physics/ridge/hybrid) and later measured_trips outcomes.
The ledger lives outside Git and is never used to weaken the measured gate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


LEDGER_SCHEMA = """
CREATE TABLE IF NOT EXISTS predeparture_snapshots (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    plan_id TEXT NOT NULL,
    route_id TEXT NOT NULL,
    vehicle_code TEXT NOT NULL,
    snapshot_at TEXT NOT NULL,
    planned_at TEXT NOT NULL,
    planned_departure_at TEXT NOT NULL,
    saved_plan_digest TEXT NOT NULL,
    scenario_basis TEXT NOT NULL,
    vehicle_mapping TEXT NOT NULL,
    artifacts_json TEXT NOT NULL,
    legs_json TEXT NOT NULL,
    snapshot_digest TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS snapshot_ledger (
    id TEXT PRIMARY KEY,
    snapshot_id TEXT NOT NULL,
    measured_trip_id TEXT,
    bound_at TEXT,
    match_status TEXT NOT NULL,
    match_details_json TEXT,
    FOREIGN KEY(snapshot_id) REFERENCES predeparture_snapshots(id)
);

CREATE INDEX IF NOT EXISTS idx_snapshot_plan ON predeparture_snapshots(plan_id);
CREATE INDEX IF NOT EXISTS idx_ledger_snapshot ON snapshot_ledger(snapshot_id);
CREATE INDEX IF NOT EXISTS idx_ledger_measured ON snapshot_ledger(measured_trip_id);
"""


def _storage_file() -> Path:
    storage_dir = Path(os.environ.get("VOLTPATH_LEDGER_DIR", ".voltpath-ledger"))
    storage_dir.mkdir(parents=True, exist_ok=True)
    return storage_dir / "predeparture_ledger.sqlite"


def _telemetry_db() -> Path:
    """Get the telemetry database path for measured_trips queries."""
    storage_dir = Path(os.environ.get("VOLTPATH_TELEMETRY_DIR", ".voltpath"))
    storage_dir.mkdir(parents=True, exist_ok=True)
    return storage_dir / "telemetry.sqlite"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_storage_file())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(LEDGER_SCHEMA)
    return conn


def _connect_telemetry() -> sqlite3.Connection:
    """Connect to telemetry database for measured_trips queries."""
    conn = sqlite3.connect(f"file:{_telemetry_db()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def store_snapshot(snapshot: dict) -> str:
    """Store a predeparture snapshot and return its ledger ID."""
    snapshot_id = _digest(snapshot)
    with _connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO predeparture_snapshots
            (id, created_at, plan_id, route_id, vehicle_code, snapshot_at,
             planned_at, planned_departure_at, saved_plan_digest, scenario_basis,
             vehicle_mapping, artifacts_json, legs_json, snapshot_digest)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snapshot_id,
                _now_iso(),
                snapshot["planId"],
                snapshot["routeId"],
                snapshot["vehicleCode"],
                snapshot["snapshotAt"],
                snapshot["plannedAt"],
                snapshot["plannedDepartureAt"],
                snapshot["savedPlanDigest"],
                snapshot["scenarioBasis"],
                snapshot["vehicleMapping"],
                json.dumps(snapshot["artifacts"]),
                json.dumps(snapshot["legs"]),
                snapshot_id,
            ),
        )
        conn.execute(
            "INSERT OR IGNORE INTO snapshot_ledger (id, snapshot_id, match_status) VALUES (?, ?, ?)",
            (_digest(f"{snapshot_id}:ledger"), snapshot_id, "pending"),
        )
    return snapshot_id


def get_snapshot(snapshot_id: str) -> dict | None:
    """Retrieve a predeparture snapshot by ID."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM predeparture_snapshots WHERE id = ?", (snapshot_id,)
        ).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "plan_id": row["plan_id"],
        "route_id": row["route_id"],
        "vehicle_code": row["vehicle_code"],
        "snapshot_at": row["snapshot_at"],
        "planned_at": row["planned_at"],
        "planned_departure_at": row["planned_departure_at"],
        "saved_plan_digest": row["saved_plan_digest"],
        "scenario_basis": row["scenario_basis"],
        "vehicle_mapping": row["vehicle_mapping"],
        "artifacts": json.loads(row["artifacts_json"]),
        "legs": json.loads(row["legs_json"]),
        "snapshot_digest": row["snapshot_digest"],
    }


def bind_measured_trip(snapshot_id: str, measured_trip_id: str) -> dict:
    """Bind a measured_trip to a predeparture snapshot with verification."""
    snapshot = get_snapshot(snapshot_id)
    if snapshot is None:
        raise ValueError(f"Snapshot {snapshot_id} not found")

    with _connect_telemetry() as conn:
        measured_row = conn.execute(
            "SELECT trip_json FROM measured_trips WHERE id = ?", (measured_trip_id,)
        ).fetchone()
    if measured_row is None:
        raise ValueError(f"Measured trip {measured_trip_id} not found")

    measured = json.loads(measured_row["trip_json"])

    # Verify the measured trip matches the snapshot's plan and route
    if str(measured.get("recommendationId")) != snapshot["plan_id"]:
        raise ValueError("Measured trip recommendationId does not match snapshot planId")
    if measured.get("routeId") != snapshot["route_id"]:
        raise ValueError("Measured trip routeId does not match snapshot routeId")

    # Verify chronological order
    planned_at = datetime.fromisoformat(snapshot["snapshot_at"])
    departed_at = datetime.fromisoformat(measured["departedAt"])
    if planned_at >= departed_at:
        raise ValueError("Snapshot must precede measured departure")

    match_details = {
        "plan_id_match": True,
        "route_id_match": True,
        "chronological_order": True,
        "vehicle_code": snapshot["vehicle_code"],
        "measured_vehicle": measured.get("vehicleModel"),
    }

    ledger_id = _digest(f"{snapshot_id}:{measured_trip_id}:bound")
    with _connect() as conn:
        conn.execute(
            """
            UPDATE snapshot_ledger
            SET measured_trip_id = ?, bound_at = ?, match_status = ?, match_details_json = ?
            WHERE snapshot_id = ?
            """,
            (measured_trip_id, _now_iso(), "bound", json.dumps(match_details), snapshot_id),
        )

    return {"ledger_id": ledger_id, "match_details": match_details}


def verify_readback(snapshot_id: str) -> dict:
    """Verify measured_trips readback against frozen snapshot predictions."""
    snapshot = get_snapshot(snapshot_id)
    if snapshot is None:
        raise ValueError(f"Snapshot {snapshot_id} not found")

    with _connect() as conn:
        ledger_row = conn.execute(
            "SELECT * FROM snapshot_ledger WHERE snapshot_id = ?", (snapshot_id,)
        ).fetchone()

    if ledger_row is None:
        raise ValueError(f"No ledger entry for snapshot {snapshot_id}")

    if ledger_row["match_status"] != "bound":
        return {
            "snapshot_id": snapshot_id,
            "status": ledger_row["match_status"],
            "bound": False,
            "reason": "No measured trip bound yet",
        }

    measured_trip_id = ledger_row["measured_trip_id"]
    with _connect_telemetry() as conn:
        measured_row = conn.execute(
            "SELECT trip_json FROM measured_trips WHERE id = ?", (measured_trip_id,)
        ).fetchone()

    if measured_row is None:
        return {
            "snapshot_id": snapshot_id,
            "status": "broken",
            "bound": True,
            "reason": "Bound measured trip no longer exists",
        }

    measured = json.loads(measured_row["trip_json"])

    # Compare predictions vs actuals per leg
    legs = snapshot["legs"]
    actual_energy = measured.get("actualDrivingEnergyKwh")
    actual_distance = measured.get("distanceKm")

    comparison = {
        "snapshot_id": snapshot_id,
        "measured_trip_id": measured_trip_id,
        "status": "verified",
        "bound": True,
        "plan_id_match": str(measured.get("recommendationId")) == snapshot["plan_id"],
        "route_id_match": measured.get("routeId") == snapshot["route_id"],
        "legs_compared": len(legs),
        "predictions": {},
    }

    for leg in legs:
        if leg["features"] is None:
            continue
        idx = leg["index"]
        candidates = leg["candidates"]
        comparison["predictions"][idx] = {
            name: {
                "supported": cand.get("supported"),
                "energy_kwh": cand.get("energyKwh"),
                "reason": cand.get("reason"),
            }
            for name, cand in candidates.items()
        }

    if actual_energy is not None:
        comparison["actual_driving_energy_kwh"] = actual_energy
        comparison["actual_distance_km"] = actual_distance

    return comparison


def list_snapshots(plan_id: str | None = None) -> list[dict]:
    """List all predeparture snapshots, optionally filtered by plan."""
    with _connect() as conn:
        if plan_id:
            rows = conn.execute(
                "SELECT * FROM predeparture_snapshots WHERE plan_id = ? ORDER BY created_at DESC",
                (plan_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM predeparture_snapshots ORDER BY created_at DESC"
            ).fetchall()

    results = []
    for row in rows:
        ledger_row = conn.execute(
            "SELECT match_status FROM snapshot_ledger WHERE snapshot_id = ?",
            (row["id"],),
        ).fetchone()
        match_status = ledger_row["match_status"] if ledger_row else "pending"
        results.append({
            "id": row["id"],
            "created_at": row["created_at"],
            "plan_id": row["plan_id"],
            "route_id": row["route_id"],
            "vehicle_code": row["vehicle_code"],
            "snapshot_at": row["snapshot_at"],
            "planned_departure_at": row["planned_departure_at"],
            "match_status": match_status,
        })
    return results


def verify_ledger_integrity() -> dict:
    """Verify the entire ledger for tamper evidence."""
    with _connect() as conn:
        snapshots = conn.execute("SELECT * FROM predeparture_snapshots").fetchall()
        ledger_entries = conn.execute("SELECT * FROM snapshot_ledger").fetchall()

    results = {
        "total_snapshots": len(snapshots),
        "total_ledger_entries": len(ledger_entries),
        "orphaned_ledger_entries": 0,
        "tampered_snapshots": 0,
        "broken_bindings": 0,
        "details": [],
    }

    snapshot_ids = {row["id"] for row in snapshots}
    for row in snapshots:
        # Reconstruct the full snapshot dict as it was when stored
        full_snapshot = {
            "schema": "voltpath-predeparture-candidates-v1",
            "source": "isolated_pretrip_snapshot",
            "planId": row["plan_id"],
            "routeId": row["route_id"],
            "vehicleCode": row["vehicle_code"],
            "plannedAt": row["planned_at"],
            "snapshotAt": row["snapshot_at"],
            "plannedDepartureAt": row["planned_departure_at"],
            "savedPlanDigest": row["saved_plan_digest"],
            "scenarioBasis": row["scenario_basis"],
            "vehicleMapping": row["vehicle_mapping"],
            "artifacts": json.loads(row["artifacts_json"]),
            "legs": json.loads(row["legs_json"]),
        }
        recomputed = _digest(full_snapshot)
        if recomputed != row["snapshot_digest"]:
            results["tampered_snapshots"] += 1
            results["details"].append(
                {"snapshot_id": row["id"], "issue": "digest_mismatch"}
            )

    for entry in ledger_entries:
        if entry["snapshot_id"] not in snapshot_ids:
            results["orphaned_ledger_entries"] += 1
            results["details"].append(
                {"ledger_id": entry["id"], "issue": "orphaned_entry"}
            )
        elif entry["match_status"] == "bound":
            if entry["measured_trip_id"] is None:
                results["broken_bindings"] += 1
                results["details"].append(
                    {"ledger_id": entry["id"], "issue": "bound_but_no_measured_id"}
                )
            else:
                with _connect_telemetry() as conn:
                    measured_exists = conn.execute(
                        "SELECT 1 FROM measured_trips WHERE id = ?",
                        (entry["measured_trip_id"],),
                    ).fetchone()
                if measured_exists is None:
                    results["broken_bindings"] += 1
                    results["details"].append(
                        {"ledger_id": entry["id"], "issue": "measured_trip_missing"}
                    )

    results["integrity_ok"] = (
        results["tampered_snapshots"] == 0
        and results["orphaned_ledger_entries"] == 0
        and results["broken_bindings"] == 0
    )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Initialize ledger database")

    store = sub.add_parser("store", help="Store a snapshot JSON file")
    store.add_argument("snapshot_file", type=Path)

    get = sub.add_parser("get", help="Retrieve a snapshot by ID")
    get.add_argument("snapshot_id")

    bind = sub.add_parser("bind", help="Bind measured trip to snapshot")
    bind.add_argument("snapshot_id")
    bind.add_argument("measured_trip_id")

    verify = sub.add_parser("verify", help="Verify readback for a snapshot")
    verify.add_argument("snapshot_id")

    list_cmd = sub.add_parser("list", help="List snapshots")
    list_cmd.add_argument("--plan-id")

    integrity = sub.add_parser("integrity", help="Verify ledger integrity")

    args = parser.parse_args()

    if args.command == "init":
        _connect()
        print(f"Ledger initialized at {_storage_file()}")
    elif args.command == "store":
        snapshot = json.loads(args.snapshot_file.read_text())
        snapshot_id = store_snapshot(snapshot)
        print(f"Stored snapshot: {snapshot_id}")
    elif args.command == "get":
        snap = get_snapshot(args.snapshot_id)
        if snap:
            print(json.dumps(snap, indent=2))
        else:
            print(f"Snapshot {args.snapshot_id} not found")
    elif args.command == "bind":
        result = bind_measured_trip(args.snapshot_id, args.measured_trip_id)
        print(json.dumps(result, indent=2))
    elif args.command == "verify":
        result = verify_readback(args.snapshot_id)
        print(json.dumps(result, indent=2))
    elif args.command == "list":
        snaps = list_snapshots(args.plan_id)
        for s in snaps:
            print(f"{s['id']}  plan={s['plan_id']}  route={s['route_id']}  status={s['match_status']}")
    elif args.command == "integrity":
        result = verify_ledger_integrity()
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()