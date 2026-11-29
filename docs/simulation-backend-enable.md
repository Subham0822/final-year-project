# Enable VoltPath simulation inference locally

Set these variables in the **routing service process** environment for the local demo:

```sh
export VOLTPATH_ENABLE_SIMULATION_INFERENCE=1
export VOLTPATH_SIMULATION_BUNDLE=/Users/subhamrakshit/voltpath-ml-phase-artifacts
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

With the reviewed catalog and frozen OSRM legs, this request charged at
`statiq-8337` and used the bundle at both times. Modeled driving took 150 and
170 minutes, and minimum modeled arrival SOC was 27% for both. A live provider
can return different legs or a different comparison pool. The whole pool falls
back to `deterministic_demo` if any candidate falls outside the frozen road,
station or charging support. Inspect `prediction.reason` in that case.

Bundle responses use `prediction.basis: simulation_bundle` and identify
`synthetic_simulation` as their source. Drive time, SOC, availability, tariff
and charging cost describe the modeled scenario. The selected wait model returns
a zero training median in this release. The planner uses the deterministic demo
wait estimate and labels that basis. Omit the inference fields for standard
planning and leave the server flag unset to disable bundle loading.
