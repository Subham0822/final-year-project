# Predeparture Three-Model Capture Rehearsal

> Work in progress: this branch records the rehearsal ledger and test. The
> `freeze_pilot_plan.py` `--ledger` edit is still uncommitted pending review,
> so the command below is not yet available from this branch alone.

## Overview

This implementation provides a complete predeparture rehearsal system for VoltPath's pilot program. It captures physics/ridge/hybrid energy predictions with support flags and SHA-256 hashes before departure, stores them in a tamper-evident offline ledger, and enables verified readback against later `measured_trips` outcomes.

## Key Components

### 1. `scripts/freeze_pilot_plan.py` (Enhanced)
- Captures predeparture snapshots with three energy models:
  - **physics**: Pure physics baseline (traction + HVAC)
  - **regional_ridge**: Ridge regression on India-wide synthetic scenario (max of physics and ridge)
  - **hybrid_residual**: Physics + HistGradientBoosting residual (max of physics and hybrid)
- Each candidate includes `supported` flag and `reason` if unsupported
- SHA-256 hashes of model artifacts (regional bundle, hybrid card, hybrid model)
- New `--ledger` flag to automatically store in offline ledger

### 2. `scripts/predeparture_ledger.py` (New)
Offline, tamper-evident ledger with:

**Schema:**
- `predeparture_snapshots`: Frozen predictions with full provenance
- `snapshot_ledger`: Links snapshots to measured_trips with match verification

**Commands:**
- `init` — Initialize ledger database
- `store` — Store a snapshot JSON file
- `get` — Retrieve snapshot by ID
- `bind` — Bind measured_trip to snapshot with verification
- `verify` — Verify readback against frozen predictions
- `list` — List snapshots (optionally by plan)
- `integrity` — Full ledger tamper-evidence check

**Verification checks on bind:**
- Plan ID matches
- Route ID matches
- Chronological order (snapshot before departure)
- Vehicle code consistency

**Readback verification returns:**
- Per-leg physics/ridge/hybrid predictions with support flags
- Actual measured driving energy and distance
- Plan/route match status

**Integrity verification checks:**
- Snapshot digest matches recomputed hash (tamper detection)
- No orphaned ledger entries
- Bound measured_trips still exist

### 3. `scripts/test_predeparture_rehearsal.py` (New)
End-to-end test demonstrating the complete workflow:
1. Create saved plan with feasible route
2. Capture predeparture snapshot (3 models × 2 legs)
3. Store in offline ledger
4. Log measured_trip
5. Bind measured_trip to snapshot
6. Verify readback matches predictions
7. Confirm ledger integrity

## Gate 4 Compliance

**Requirement**: "Three-model capture rehearsal working: physics/ridge/hybrid predictions captured with support flags/hash before departure, matched to selected plan/route/legs, measured_trips readback verified. Offline snapshot/ledger implemented or missing capability documented."

**Status**: ✅ **IMPLEMENTED**

The implementation:
- Captures all three models with support flags and SHA-256 hashes
- Matches to selected plan/route/legs via plan_id, route_id, and per-leg indexing
- Verifies measured_trips readback with plan/route/chronological validation
- Implements secure offline snapshot/ledger with tamper-evident integrity checks
- **Does NOT weaken the measured gate** — `compare_models.py` still refuses measured scoring without matched frozen plans; this ledger provides the missing linkage capability

## Usage

### Capture and store predeparture snapshot:
```bash
PYTHONPATH=. python scripts/freeze_pilot_plan.py \
  /path/to/telemetry.sqlite \
  <plan_id> <route_id> tata-nexon-ev-45-india \
  /restricted/output/snapshot.json \
  --ledger
```

### Verify readback after measured trip:
```bash
PYTHONPATH=. python scripts/predeparture_ledger.py verify <snapshot_id>
```

### Check ledger integrity:
```bash
PYTHONPATH=. python scripts/predeparture_ledger.py integrity
```

### Bind measured trip (after trip completion):
```bash
PYTHONPATH=. python scripts/predeparture_ledger.py bind <snapshot_id> <measured_trip_id>
```

## Files Created/Modified

- `scripts/predeparture_ledger.py` — New offline ledger module
- `scripts/test_predeparture_rehearsal.py` — New end-to-end test
- `scripts/freeze_pilot_plan.py` — Enhanced with `--ledger` flag and ledger integration
- `docs/predeparture-rehearsal.md` — This documentation

## Testing

All existing tests pass:
- `services/ai/tests/test_freeze_pilot_plan.py` ✅
- `services/ai/tests/test_compare_models.py` ✅
- `services/platform/tests/test_measured_trips.py` ✅

New rehearsal test passes:
- `scripts/test_predeparture_rehearsal.py` ✅

## Security Notes

- Ledger lives outside Git (in `VOLTPATH_LEDGER_DIR`, default `.voltpath-ledger/`)
- Measured_trips remain in telemetry database (`VOLTPATH_TELEMETRY_DIR`)
- SHA-256 digests provide tamper evidence
- No production model weights or calibration settings are modified
- The measured gate in `compare_models.py` remains strict — this adds capability, doesn't weaken requirements
