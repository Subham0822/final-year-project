# VoltPath AI ML phase — integrated simulation release

29 November 2026, India time. Supported implementation: tabular synthetic models, guarded inference, bounded journey timelines and transparent candidate ranking. This release does not establish measured Indian accuracy or live charger availability.

## Data and architecture

The existing v2 dataset has 10,200 drive and 25,200 station snapshots: 800 train, 200 validation and 200 previously exposed test scenarios. Drive rows split 6,722/1,778/1,700; station rows 16,800/4,200/4,200. Scenario membership is shared across tables and disjoint between splits. V1 overlaps v2 development and is verified but not pooled. There are no dated longitudinal histories, matched real trip outcomes or supervised route relevance labels.

```mermaid
flowchart LR
    DATA[Existing synthetic snapshots] --> TRAIN[Train-only transforms and model fits]
    TRAIN --> VAL[Grouped validation selection]
    VAL --> BUNDLE[Versioned trusted local bundle]
    REQUEST[Explicit demo request] --> ROAD[Existing road candidate engine]
    ROAD --> SAFE[Existing feasibility admission]
    SAFE --> TIMELINE[At most 3 timeline passes]
    BUNDLE --> INFER[Cached schema-validated predictor]
    INFER --> TIMELINE
    TIMELINE --> GUARD[Physics floor and reserve checks]
    GUARD --> RANK[Existing multiobjective ranking]
    INFER -. failure or unsupported scope .-> FALLBACK[Whole deterministic demo pool]
```

| Data | Models / consumers | Boundary |
| --- | --- | --- |
| Synthetic drive snapshots | Provider ETA and nominal pack baselines; histogram boosting; train-scaled two-layer MLP | One vehicle, 34 directed frozen OSRM legs, hour/weekend and explicit simulated weather/payload/HVAC |
| Synthetic station snapshots | Train median comparators, boosting regression, availability boosting classification versus prevalence | 21 station identities/equipment; at least one modeled slot remains online; no total outage or live evidence |
| Physics and original route candidates | Guarded battery balance, charge constraints and existing weighted preference ranking | Model ranking never revives an infeasible candidate |
| Minnesota traffic counts | Legacy quarantined research/demo | Not used to validate India ETA |

GRU/LSTM/TFT, seasons, forecast horizons, measured weather effects, learned preference ranking and statistically calibrated measured intervals remain unsupported. `docs/ml-phase-model-cards.md` describes purposes, ordered features, targets, transforms, hyperparameters, failures, scope, metrics and versioning. Existing `docs/india-simulation-ml.md` includes the reproducible training command.

## Actual model comparison

Twelve candidate estimators were fitted, serialized and reloaded. Eleven served targets include derived SOC. Validation alone selected winners; no new untouched final test exists. Once-selected winners were scored on the already exposed test only as exploratory evidence. Train/validation gaps, fit warnings, all regression/classification metrics and timing samples are recorded in the artifact `evaluation.json`.

| Validation target | Baseline | Selected result |
| --- | ---: | ---: |
| Drive MAE / RMSE | 10.3921 min MAE | 6.7586 / 9.1255 min, boosting |
| Energy MAE / RMSE / R² | 2.6102 kWh MAE | 0.9020 / 1.2544 kWh / 0.9795, boosting |
| Availability Brier | 0.2119 | 0.1859, boosting |
| Availability precision / recall / F1 | See evaluation report | 0.7452 / 0.8962 / 0.8137 at 0.5 |
| Availability AP / ROC AUC | 0.6952 / 0.5 | 0.8545 / 0.7251 |
| Wait MAE | 17.6131 min | Median retained; boosting loses at 21.8368 min |

Drive MLP lost (9.4525 min MAE) and hit its iteration limit. Energy MLP also lost (1.0616 kWh MAE). Energy boosting falsely classified 38/432 below-reserve validation legs as safe. Runtime therefore uses `max(modelEnergyKwh, physicsEnergyFloorKwh)` for SOC and charge-target checks, retaining both values separately. This floor is an engineering rule, not a statistically calibrated confidence bound.

The median wait is zero and misses every positive validation wait. Runtime exposes `modelWaitMinutes: 0` but uses the original deterministic demo stop wait for timing/ranking, labeled `waitEstimateBasis: deterministic_demo_baseline_stop`. It does not represent zero as an arrival-specific no-queue prediction. Standard planning continues to preserve unknown wait/cost. Free and occupied counts are independent bounded estimates, not a jointly reconciled live state.

## Artifact storage and reproducibility

New artifacts are stored outside tracked source at `/Users/subhamrakshit/voltpath-ml-phase-artifacts`. Original designated datasets and packages were not overwritten. The bundle is not enabled in running services by this change. No packages were installed.

| Artifact | SHA-256 |
| --- | --- |
| `bundle.json` | `bdc134a8d43ff68dca49c82d7cdac526db896cff26e99408d916468fa328d958` |
| `models.joblib` | `3e19443067744a67c2e57eba9cf75b76602a7da854e79a738a3a4c4f8f8a3eb2` |
| `selection.json` | `dcabf5ffa00bae5361de4f4806b7cd1978de0a7e90182df9b7a88c0befd53b3f` |
| `evaluation.json` | `9e93fac3e653578a662203d9a005fa2bad607fa9eac937d4ad2a80f7c35f592b` |

Reproduce training into a NEW output directory, with existing data only (do not invoke the generator):

```sh
python3 -B -m services.ai.simulation.evaluation \
  --v2 /Users/subhamrakshit/voltpath-ml-provenance-integration/.voltpath/india-simulation-v2 \
  --v1 /Users/subhamrakshit/voltpath-simulation-ml/.voltpath/india-simulation-20261129 \
  --output /path/to/new-model-release
```

Omit `--score-exposed-test` for normal reproduction. Original fitting used that flag once after freezing selection; its scores remain exploratory. Dataset manifests are checked against pinned hashes. Evaluation's inference source hash is historical: subsequent serving thread/timestamp hardening intentionally changed code, without rewriting training evidence or retraining. Model cards record both hashes.

Offline inference, with no API/provider call:

```sh
python3 -B - <<'PY'
from services.ai.simulation.inference import load_bundle
p = load_bundle('/Users/subhamrakshit/voltpath-ml-phase-artifacts')
leg = p.metadata['support']['directed_legs'][0]
row = leg | dict(vehicle_id='tata-nexon-ev-45-india', hour_ist=18,
                 weekend=False, rain_scenario=False, ambient_c=30,
                 payload_kg=100, hvac_kw=0.97)
print(p.predict('synthetic_drive_minutes', [row]))
print(p.predict('synthetic_required_pack_kwh', [row]))
PY
```

Only load independently trusted local Joblib bundles. Checksums validate consistency, not authenticity. Serving imports no trainer/evaluation module. Native estimator calls use a shared lock and one scoped native thread, restoring prior settings afterward. Model loading is cached per immutable release path. Missing/malformed/out-of-scope requests fail to a labeled deterministic plan; predictions and transient failures bypass shared route-response caching.

## API and timeline

The additive request schema is in `docs/openapi.gateway.json`, including a full valid request/response example. It requires `planningMode: demo`, baseline scenario, an offset-aware `departureTime` and explicit `simulationInference` inputs:

```json
{
  "planningMode": "demo",
  "departureTime": "2026-11-29T05:00:00+05:30",
  "simulationInference": {
    "vehicleId": "tata-nexon-ev-45-india",
    "rain": false,
    "ambientC": 30,
    "payloadKg": 100,
    "hvacKw": 0.97
  }
}
```

This is an excerpt; origin, destination and vehicle fields are still required. Runtime vehicle assumptions require one of 40/42/44 usable kWh, 150 Wh/km nominal consumption, 60 kW vehicle input cap, CCS2 and 15% reserve. The supplied HVAC value must match the documented synthetic scenario formula. Unsupported context falls back rather than generalizing silently.

Server opt-in requires both `VOLTPATH_ENABLE_SIMULATION_INFERENCE=1` and `VOLTPATH_SIMULATION_BUNDLE=/Users/subhamrakshit/voltpath-ml-phase-artifacts` in the routing process environment. These are instructions for an intentional simulation run, not configuration changed by this implementation. No service was started or restarted.

Response `prediction` includes schema/model version, simulation flag, source, creation timestamp, requested inputs, canonical metadata digest and energy basis. `bundleSha256` is the adapter's canonical metadata digest; the raw manifest file digest is separately listed above. Accepted routes carry expected arrival/departure timestamps on legs/stops and `simulationTimelinePasses`; provider ETA remains separate. Fallback uses `basis: deterministic_demo` with a reason such as `deadline`, `unsupported_road_leg` or `bundle_unavailable`. Normal requests omit this experimental object.

The timeline recalculates each next departure and arrival in India time over existing provider facts, with at most three passes. Charge, wait and energy updates must stabilize within one minute and 0.5 SOC percentage point with stable hour buckets/actions. No provider calls occur inside iteration. Tight reference matching tolerates existing 0.01 km planner rounding, then uses exact frozen features while preserving original provider fields. Nonconvergence, unsupported legs, invalid predictions or insufficient reserve revert the complete comparison pool. Ranking retains existing fastest/cheapest/balanced objectives, comparable dimensions and explanations; no invented relevance labels, routes or accuracy claims.

## Independent integration verification

All executed checks used a network-denied sandbox. The combined worktree passed:

- 134 Python tests and 22 subtests, with one explicitly deselected dataset-generating test and two existing Pydantic deprecation warnings.
- 10 frontend tests, TypeScript no-emit checking and request/response OpenAPI example validation.
- Bengaluru–Bhubaneswar offline regression: 1,468.89 km, three stops, 16.02% minimum modeled SOC, unknown wait and cost.
- Kolkata–Durgapur offline regression: 174.63 km, no stops, 54.18% minimum modeled SOC.
- Actual saved bundle tests: missing/corrupt metadata/packages, timezones/ranges, safe fallback/cache, native thread restoration, physics underprediction guard, reference rounding, complete-timeline reserve, mocked gateway forwarding and unsupported-road atomic fallback.

Commands from repository root:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' env PYTHONDONTWRITEBYTECODE=1 VOLTPATH_VERIFIED_BUNDLE=/Users/subhamrakshit/voltpath-ml-phase-artifacts python3 -m pytest -q -p no:cacheprovider services/platform/tests services/ai/tests tests --deselect=services/ai/tests/test_india_simulation.py::IndiaSimulationTest::test_validator_rejects_rehashed_split_or_label_drift
sandbox-exec -p '(version 1) (allow default) (deny network*)' env PYTHONDONTWRITEBYTECODE=1 python3 -m scripts.check_multistop
sandbox-exec -p '(version 1) (allow default) (deny network*)' node --experimental-strip-types --test tests/*.test.mjs
sandbox-exec -p '(version 1) (allow default) (deny network*)' node_modules/.bin/tsc --noEmit --incremental false
```

Actual-bundle road-fixture smoke at 05:00 versus 18:00 converged in two passes, with 144 versus 164 modeled driving minutes, the same 141.6333 raw provider minutes, and 18.02% versus 19.78% minimum modeled SOC. Predicted modeled free-slot probability at the selected stop changed from 0.5835 to 0.1939. This demonstrates time-dependent mechanics on existing simulated inputs, not field forecasting skill. Timed preloaded-predictor fixture calls were 17.72/6.94 ms; separate local cold loading was 742.35 ms. A cold request can exceed the 250 ms incremental budget and fall back; its one in-flight load is cached for later requests. Native calls cannot be forcibly interrupted mid-call, so this is a soft deadline rather than a hard latency guarantee.

Wren independently replayed the validation drive/energy/availability predictions and matched the saved MAE/Brier values to 1e-12. No additional exposed-test scoring or training occurred during integration review. Evidence is saved at `/Users/subhamrakshit/voltpath-ml-phase-integration-evidence-2026-11-29.json`.

## Limitations and provenance

No live stack, real provider request, measured outcome, season/horizon model, sequential DL model, interval calibration, learned ranking utility or complete-corridor simulation support rate was verified. Endpoint paths were tested in process with mocked service/network boundaries, not over a running HTTP stack. Do not interpret per-target improvements as end-to-end route-ranking gains. Original deterministic provider order/configuration, normal evidence policy and protected untracked files are preserved.

The audit checkpoint documented a prior disposable generation deviation. Implementation/rework/integration performed no dataset generation; the one generator-calling test was explicitly excluded. Full dataset profiling and service audit remain in the attached checkpoint reports. This work used Sunny's actual training/evaluation evidence, Turnip's runtime implementation, and Wren's independent integrated review and checks.
