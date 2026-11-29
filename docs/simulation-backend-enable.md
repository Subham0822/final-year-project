# Enable VoltPath simulation inference locally

Set these variables in the **routing service process** environment for the local demo:

```sh
export VOLTPATH_ENABLE_SIMULATION_INFERENCE=1
export VOLTPATH_SIMULATION_BUNDLE=/Users/subhamrakshit/voltpath-ml-phase-artifacts
export VOLTPATH_SIMULATION_FROZEN_ROADS=1
```

Use the same Python interpreter for Uvicorn and the dependencies in
`services/requirements.txt`. On the verified Mac, `python3` had the required
versions, including scikit-learn 1.5.2, NumPy 2.1.3 and Joblib 1.4.2. The
repository's existing `.venv` lacked scikit-learn when checked. The bundle
directory must be readable by the routing process and contain `bundle.json`,
`selection.json` and `models.joblib`. Use only a trusted local release because
Joblib deserialization executes code.

Leave FastAPI lifespan enabled. When opted in, each routing worker checks and
warms the bundle at startup with a five-second wait budget. A missing or invalid
bundle produces a startup warning and leaves deterministic routing available.
A timed-out load can finish in the background for subsequent requests. If a
load fails, start a new worker after correcting the environment or release path.
`/health` reports service dependency health. The route response's
`prediction.basis` confirms whether a particular trip used the bundle.

Send this request to the app's existing route recommendation endpoint. Repeat
with `2026-11-29T18:00:00+05:30` for the second run.

```json
{
  "origin": {"lat": 13.656372, "lng": 79.435998},
  "destination": {"lat": 14.912063, "lng": 79.980796},
  "departureTime": "2026-11-29T05:00:00+05:30",
  "planningMode": "demo",
  "mode": "cheapest",
  "startingSoc": 65,
  "reserveSoc": 15,
  "vehicle": {
    "batteryCapacityKwh": 42,
    "efficiencyKmPerKwh": 6.666666666666667,
    "maxChargingPowerKw": 60,
    "connectorType": "CCS2"
  },
  "simulationInference": {
    "vehicleId": "tata-nexon-ev-45-india",
    "rain": false,
    "ambientC": 30,
    "payloadKg": 100,
    "hvacKw": 0.97
  }
}
```

With the reviewed catalog and frozen OSRM legs, this request used the bundle
and charged at `statiq-8337` at both times. Modeled driving took 150 and
170 minutes, and minimum modeled arrival SOC was 27% for both.

The frozen-road switch applies only to requests with `simulationInference`.
It serves the eastbound Tirupati–Kavali preset from the two verified legs of
the `osrm-eastbound` receipt and restricts the reviewed catalog to the preset's
charging stop. The comparison pool contains at most one feasible candidate.
`frozenRoadScenario` reports the receipt URL, capture time and restricted pool.
`roadLegs[].provenance` identifies the receipt and leg index and records the
original metres and seconds. `providerDriveMinutes` is the historical OSRM
estimate, 146.61 minutes for this preset. `directDistanceKm` is the sum of the
two frozen legs. The map connects the receipt waypoints with approximate lines
because the receipt lacks road geometry.

Other trips in frozen mode receive an infeasible preview and
`prediction.reason: unsupported_frozen_trip`. Missing reference data or a
missing preset station also yields a labeled preview. For a route within the
preset, model unavailability can fall back to a complete deterministic demo
plan over the same frozen roads. Frozen requests perform zero road-provider
calls, including when they fall back. Leave the frozen switch unset to try
the regular road provider for simulation requests. Its candidate pool is
evaluated as a unit and can fall back if any leg falls outside model support.

Bundle responses use `prediction.basis: simulation_bundle` and identify
`synthetic_simulation` as their source. Drive time, SOC, availability, tariff
and charging cost describe the modeled scenario. The selected wait model returns
a zero training median in this release. The planner uses the deterministic demo
wait estimate and labels that basis. Omit the inference fields for standard
planning and leave the server flag unset to disable bundle loading.

Run the focused regression from the repository root. It reads the reviewed
catalog and saved bundle without calling a road provider.

```sh
VOLTPATH_VERIFIED_BUNDLE=/Users/subhamrakshit/voltpath-ml-phase-artifacts \
  python3 -m pytest -q services/platform/tests/test_frozen_simulation.py
```
