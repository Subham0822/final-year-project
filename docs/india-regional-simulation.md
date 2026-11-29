# VoltPath India regional simulation models

The repository includes the `india-simulation-v3` release in
`services/ai/data/simulation-india-v3/`. Routing can warm it with
`services.platform.inference.get_bundle(DEFAULT_BUNDLE_PATH, deadline)`.
`deadline` is a Python monotonic timestamp. The default path is resolved from
the repository layout and works from a different working directory. Serving
loads JSON coefficients and verifies the artifact and station catalog hashes.
Training runs offline. The earlier frozen-reference bundle remains available
through an explicitly configured trusted release directory.

Simulation routes can also use the checked-in synthetic hybrid energy residual.
Its artifact, calibration and scope are recorded in
[the hybrid model card](model-cards/hybrid-energy-v1.md). Normal routes retain
the regional ridge energy model until measured validation supports a change.

## Model inputs and coverage

| Input | Supported values |
|---|---|
| Road data | Server-resolved OSRM or Mapbox legs, plus frozen OSRM legs verified against their directed receipts. The model uses raw provider minutes and distance. Legs cover 0.1–1,000 km, 0.05–960 provider minutes and 3–130 km/h implied provider speed. Both endpoints must lie within 6–38° N and 67–98° E, and the reported distance must pass a straight-line sanity check. The coordinate envelope includes areas outside India. |
| Vehicle assumptions | CCS2 profiles with 10–160 kWh usable battery, 3–12 km/kWh efficiency and 15–350 kW declared maximum charging input. `custom-ccs2` identifies a generic profile. `tata-nexon-ev-45-india` preserves the existing preset identifier. Both use the request's declared numeric inputs. The only reviewed named vehicle preset remains Nexon.ev 45. |
| Scenario | India-local hour and weekday, dry or rain, 21–40 °C, 70–330 kg payload and 0.2–2.12 kW HVAC. Energy uses the supplied HVAC draw explicitly. Temperature carries scenario context. |
| Station listings | 1,442 entries from the committed India snapshot, including 1,426 OCM and 16 supplemental listings. Each has explicitly listed CCS2 power and connector count, a source URL, and an eligible historical listing status. Covered equipment spans 1–32 listed plugs and 15–360 kW listed maximum. A stop must match the bundled catalog's identity, near-exact coordinates, source and CCS2 equipment. A catalog update requires rebuilding the bundle. |
| Charging | Starts at 10–70% SOC, ends at 15–80%, adds at least five percentage points and uses effective power of at least 15 kW. Effective power is capped by the listed CCS2 rating, declared vehicle limit and planner limit. The planner owns feasibility, SOC reserve, timeline convergence and the physics floors. |

The existing planner interface uses `vehicle.batteryCapacityKwh`,
`vehicle.efficiencyKmPerKwh`, `vehicle.maxChargingPowerKw` and
`vehicle.connectorType`. The simulation evaluator also needs an internal
`simulationInference` object with `vehicleId`, `rain`, `ambientC`,
`payloadKg` and `hvacKw`. Requests to the normal planner can supply their
vehicle inputs through the existing vehicle fields. Routing can attach the
scenario internally. Legacy explicit simulation requests remain governed by
their public request validator.

The regional adapter uses `unsupported_road_leg` for an unsupported provider,
road measurement or coordinate envelope, `unsupported_station` for an
out-of-scope or changed listing, `unsupported_vehicle_or_assumptions` for an
unsupported vehicle profile, and `unsupported_scenario_features` for invalid
scenario parameters. It also preserves `reference_unavailable`,
`prediction_unavailable`, `invalid_prediction`, and `deadline` when those
checks fail. Each evaluated route carries `prediction` in `bestRoute`,
`alternatives` and `paretoRoutes`. A modeled route uses
`basis: "simulation_bundle"` and identifies the bundle. A deterministic route
uses `basis: "deterministic_demo"` and carries a specific `reason`.
In normal planning, a deterministic route also carries
`fallbackBasis: "deterministic_planner"`. Its wait and tariff values retain
their original evidence or user assumptions.

A mixed pool uses root `prediction.basis: "mixed"` with
`modeledRouteCount` and `fallbackRouteCount`. Read each route's prediction
for its estimates and reason. A uniform pool retains its original root basis.
If every evaluated route falls back for different reasons, the root reason is
`candidate_fallbacks`. An infeasible preview carries
`no_feasible_candidates` without loading the model, unless a more specific
request-wide scope failure already applies.

## Normal Find Routes coverage replay

Normal planning calls the bundle for road time, road energy and active charging
duration. It advances the charging timeline with the user's wait assumption
when supplied. With an unknown wait, the model evaluates later driving with
zero provisional delay and the response omits downstream arrival and departure
times. Availability stays unknown. Tariff and cost use a valid posted quote or
the user's assumption when available. Explicit Simulation mode still evaluates
the synthetic station targets.

These checks replay two directed legs at a time from the checked-in OSRM
receipts through normal planning, with the named catalog stop as the only
candidate charger. Departures use 29 November 2026 India time. Vehicle
inputs and resulting SOC are simulation assumptions and estimates. The table
uses zero energy spread to isolate the timeline change against `66e2b66`.

| Route and stop | Declared vehicle and SOC | Receipt legs, km / raw min | Before → after |
|---|---|---|---|
| Tirupati–Kavali via Chillakur (`statiq-8337`), 05:00, 10-minute assumed wait | 42 kWh, 6.67 km/kWh, 60 kW, 65% start, 15% reserve | 90.18 / 68.00 + 105.22 / 78.61 | Modeled → modeled, with the 10-minute assumption in place of a 2.98-minute synthetic queue and 27.00% minimum SOC |
| Chillakur–Ongole via Kavali (`statiq-8800`), 18:00 | 56 kWh, 4 km/kWh, 60 kW, 80% start, 25% reserve | 105.22 / 78.61 + 66.63 / 48.88 | `nonconvergence` → modeled, 29.58% minimum SOC, wait unknown |
| Ongole–Kovvur via Vijayawada (`statiq-12187`), 05:00 | 75 kWh, 5 km/kWh, 60 kW, 95% start, 15% reserve | 170.06 / 127.60 + 137.50 / 101.17 | `nonconvergence` → modeled, 27.00% minimum SOC, wait unknown |
| Ichchapuram–Uttarmundamuhan via Brahmapur (`statiq-4164`), 05:00 | 75 kWh, 4 km/kWh, 60 kW, 100% start, 25% reserve | 43.96 / 32.51 + 153.32 / 109.12 | `unsupported_charge_window` → modeled road legs, zero charging at 83.88% stop SOC, 26.80% minimum SOC |
| Ichchapuram–Uttarmundamuhan via Balugaon (`ocm-479129`), 10:00 | 38 kWh, 5.5 km/kWh, 40 kW, 80% start, 12% reserve | 112.22 / 82.52 + 79.63 / 60.47 outbound, 79.15 / 60.08 + 111.06 / 81.00 reverse | Modeled in both directions before and after, 21.14% and 20.29% minimum SOC, wait unknown |
| Bengaluru–Tirupati via Kolar (`ocm-308879`), 09:00 | 75 kWh, 3 km/kWh, 60 kW, 70% start, 15% reserve | 74.98 / 65.85 + 173.52 / 140.19 | `unsupported_charge_window` in both runs. The next leg needs a departure above 80% and the simulated arrival charge is insufficient. |

Two additional replays use the default 10% energy spread and compare against
`b922d54`, which already includes the upper-bound reserve check.

- Ongole–Kovvur via Vijayawada at 05:00, 56 kWh, 6.5 km/kWh, 60 kW,
  95% start and 10% reserve. `nonconvergence` became modeled with 22.00%
  minimum SOC and unknown wait.
- Bhubaneswar–Brahmapur via Uttarmundamuhan (`ocm-479253`) at 18:00,
  42 kWh, 6.5 km/kWh, 60 kW, 95% start and 15% reserve. The legs were
  17.67 km / 13.51 min and 152.25 km / 107.76 min. An
  `unsupported_charge_window` fallback became modeled with zero charging at
  87.11% stop SOC and 18.43% minimum SOC.

A trip can continue past a verified stop on its existing charge even when
the next leg needs more than 80% departure SOC. Charging above the model's
window still falls back. The bundle and its 1,442-station snapshot are unchanged.
A missing or changed listing still yields `unsupported_station`. Unsupported
vehicle inputs and road measurements still fall back. If the road provider
cannot verify a feasible route, normal planning reports
`no_feasible_candidates` with the provider gap. The replays do not measure live
provider availability, all-catalog candidate selection, real-world energy
accuracy, or charging performance.

## Training and evaluation

The training command fits nine ridge regressions and one logistic regression.
Modeled arrival SOC is derived from predicted energy. The release estimates
drive time, required pack energy, serviceable-scenario free and occupied ports,
availability probability, queue length, wait, active charging, tariff and bill.
Road distance and raw time provide the scale for road targets. Station models
use listed equipment and sampled demand, outages, queue service, charging taper
and losses. Port and demand assumptions are shared across sites. Charging
tariff and bill outputs are in INR per kWh and INR respectively.

All labels come from simulation. The release has no measured Indian trip or
charging-session labels, live charger observations or verified current tariffs.
The evaluation uses 6,000 independent held-out road scenarios and 6,936
scenarios over 289 held-out station IDs. Training used 18,000 road scenarios
and 27,672 station scenarios over 1,153 station IDs. See
`services/ai/data/simulation-india-v3/evaluation.json` for the seed, baseline
definition, and synthetic holdout errors. These errors measure how closely the
models reproduce the scenario assumptions.

Rebuild in a fresh directory using the pinned Python training dependencies.

```sh
python3 -m services.ai.simulation.train_regional /tmp/voltpath-india-v3 \
  --created-at 2026-11-29T10:19:00+05:30
python3 -m pytest -q services/platform/tests/test_regional_simulation.py
```
