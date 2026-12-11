# Callable GNN + LSTM runtime

`services.ai.deep_routes.runtime` removes the named-corridor restriction for
model inference. This is the interface for the normal Trip Planner integration.
The research API remains a separate frozen-corridor experiment.

## Serving interface

1. `predict_segments(segments, *, hour, weekend, rain, ambient_c, wind_kmh,
   payload_kg=150, artifact_dir=ARTIFACTS)` returns an input-ordered list of
   `{id, predictedDriveMinutes, predictedEnergyKwh, predictionSource:
   "trained_gnn", evidence: "synthetic_training_only"}`.
   Each input has `id`, `start`, `end` (nonempty strings), `distanceKm`,
   `providerMinutes` (raw road-provider ETA, before any old traffic factor),
   `ports`, `powerKw` (equipment at the end node, explicit zero if absent).
   Shared start/end IDs define graph adjacency; no corridor ID or coordinates
   are needed. IDs must uniquely identify road segments. Same end node must
   have consistent equipment. Do not duplicate a shared road segment across
   route candidates: reference its returned prediction in each candidate.
2. Planner uses these predicted time/energy values to construct candidates and
   enforce battery, connector, reserve, charge power and charging constraints.
   The runtime neither assumes a feasible vehicle nor overrides planner vetoes.
   All planner energy lookahead/reserve calculations must use these predictions;
   a legacy physics estimate must not silently replace a failed prediction.
3. `rank_candidates(candidates, *, hour, rain, time_weight, wait_weight,
   cost_weight, artifact_dir=ARTIFACTS)` returns `{bestRouteId,
   rankedCandidates: [{id, selectorScore}], model: "trained_gnn+lstm",
   evidence: "synthetic_training_only"}`. Scores ascend; lower wins.
   A candidate has `id`, `feasible` (strict bool), and ordered `segments`.
   Each segment has `predictedDriveMinutes`, `predictedEnergyKwh`, `distanceKm`,
   `ports`, `powerKw`, `waitMinutes`, `pricePerKwh`, `chargeKwh`, `chargeMinutes`,
   and `chargeTargetSoc` (fraction 0..1). At a charging step, ports/power
   describe that charging site. All values must be supplied; no queue, tariff,
   charging or energy assumptions are generated here. Explicit zero is valid
   for noncharging fields. Unknown queue/cost requires an explicit caller
   assumption with visible provenance, or an input error, never silent zero.
   The LSTM has no unknown-value mask.

Example integration (caller supplies weather, equipment and charging details):

```python
from services.ai.deep_routes.runtime import predict_segments, rank_candidates

predictions = predict_segments(
    [{"id": "ab", "start": "A", "end": "B", "distanceKm": 80,
      "providerMinutes": 70, "ports": 0, "powerKw": 0}],
    hour=18, weekend=False, rain=False, ambient_c=28, wind_kmh=12)
p = predictions[0]
result = rank_candidates(
    [{"id": "direct", "feasible": True, "segments": [{
        "predictedDriveMinutes": p["predictedDriveMinutes"],
        "predictedEnergyKwh": p["predictedEnergyKwh"], "distanceKm": 80,
        "ports": 0, "powerKw": 0, "waitMinutes": 0, "pricePerKwh": 0,
        "chargeKwh": 0, "chargeMinutes": 0, "chargeTargetSoc": .8}]}],
    hour=18, rain=False, time_weight=.5, wait_weight=.2, cost_weight=.3)
```

`ModelUnavailableError` means unavailable/corrupt/checksum-mismatched artifacts,
feature-schema mismatch, or invalid model outputs. `ModelInputError` means bad
inputs. Neither produces a fallback. The caller must expose an explicit model
error. No feasible candidates yields `bestRouteId=None` and an empty ranking,
provided the release is available. Models are CPU-loaded and cached; restart
serving or call `load_models.cache_clear()` after replacing a release.

## Exact limits and evidence

- 1..512 directed graph segments; 0..64 candidates; 1..64 ordered steps per
  feasible candidate. Larger inputs fail explicitly; caller must not truncate
  roads/candidates silently. `hour` integer 0..23, caller's local departure hour.
- Each road distance 0.001..2000 km, provider ETA 0.001..3000 minutes;
  ports integer 0..1000, power 0..2000 kW. Weather: -60..65 C,
  wind 0..300 km/h; payload 0..2000 kg, default **assumed 150 kg**.
  These are input bounds, **not validated generalization ranges**.
- Nonnegative finite weights with positive finite sum are normalized and passed
  to the LSTM. No weighted-ranking formula runs during inference. Ties retain
  supplied candidate order.
- Existing trained residual GNN and LSTM v2 weights are reused, not retrained.
  SHA-256 pins both artifacts in `runtime-manifest.json`; the normal runtime
  cannot switch to GRU. The GNN architecture itself includes raw provider ETA
  and 0.15 kWh/km reference residual connections, with learned corrections
  bounded to +/-45 minutes and +/-4.2 kWh **per segment**, clamped nonnegative.
  This is part of the trained model, not a legacy failure fallback. Arbitrary
  segmentation can change outputs, so retain provider road legs consistently.
- Training uses five southern Indian corridors (300 synthetic scenarios each),
  one disjoint validation corridor (200) and one disjoint test corridor (240).
  Labels are simulated on frozen public OSRM road inputs and 2025 Open-Meteo
  weather. The model has **no vehicle identity, capacity or efficiency input**;
  energy transfer to another EV has not been validated. Planner safety checks
  remain necessary and do not establish calibrated model uncertainty.
- `python3 -m services.ai.deep_routes.evaluate_runtime` reruns the callable API
  on 240 fresh synthetic scenarios on held-out Chennai–Coimbatore, with
  November–December weather and a generic 75 kWh / 200 kW vehicle. Results in
  `reports/deep-routes-multi-v1/runtime-evaluation.json`: edge MAE 5.0914 min /
  0.5790 kWh vs raw-provider/nominal baseline 7.2908 min / 1.1339 kWh;
  LSTM top-1 95.4167%, mean utility regret 0.001571. Weighted baseline ties
  the LSTM on both selector metrics. This does **not** demonstrate an LSTM
  advantage or measured real-world accuracy. Baselines only run in evaluation.
- Accepting arbitrary supplied graphs is a software capability. Evidence covers
  one unseen corridor, not all India, arbitrary road geometries, other vehicle
  classes, live congestion, live availability, or real queue/tariff outcomes.

Validation: `python3 -m pytest -q services/ai/tests/test_deep_route_runtime.py
services/ai/tests/test_deep_routes.py`.

## Existing Trip Planner adapter

`services.ai.deep_routes.planner.planner_models(request)` matches serving's
`predict_leg(start, end, provider_leg)` and `select_routes(routes)` interface.
It returns `gnn_synthetic` energy provenance and ordered candidate dictionaries
with raw LSTM `selectorScore`. It takes raw `providerDriveMinutes`, never the
old departure-hour-multiplied duration. India local time is used; naive dates
are interpreted in India time. This adapter predicts each leg as a one-edge
graph (no neighbor messages); the richer `predict_segments` interface supports
whole graphs when the caller supplies them.

The normal request lacks observed weather, payload and road-end equipment,
so the adapter explicitly discloses 30 C, 0 km/h wind, no rain, 150 kg payload,
and zero road-end equipment features as generic scenario inputs. These are not
weather forecasts. Queue/cost for actual charging stops **must** be supplied by
the planner (user assumptions, posted quote or visibly simulated inputs).
When charging wait/cost is unknown, the adapter explicitly supplies a selector
scenario of 10 minutes per charging stop and ₹20 per charged kWh, disclosed in
response assumptions and the serving UI. Posted costs and user assumptions take
priority. Original unknown public totals stay unknown. These scenario values
are LSTM input assumptions, not live forecasts or an alternative ranking. The
adapter derives an effective price from known charging cost / charged kWh so
LSTM costs retain billing fees.
Default preference vectors (time/wait/cost): balanced .5/.2/.3, fastest .8/.1/.1,
cheapest .1/.1/.8; supplied time/waitTime/cost override those. Battery usage is
not a trained context input and is disclosed as a limitation.
