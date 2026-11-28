# VoltPath simulation model cards

## Intended use

Version 1 of the shared inference bundle estimates outcomes from the existing
India Simulation v2 snapshots. The data represents the frozen
Bengaluru–Bhubaneswar corridor and Balugaon detour. It uses four OSRM route
templates, 34 directed reference legs, 21 dated CCS2 station IDs and one Tata
Nexon.ev 45 vehicle preset. All target values come from the simulation. Use the
bundle only in an explicitly marked simulation mode. Keep independently
validated road and battery feasibility checks in charge of candidate admission.

The training split contains 800 scenarios, 6,722 drive rows and 16,800 station
rows. Validation has 200 scenarios, 1,778 drive rows and 4,200 station rows.
Each scenario belongs to one split across both tables. The earlier v1
exploratory split is identical to v2 validation apart from schema and split
labels. The previously published 200-scenario v2 test is exploratory for this
phase. Its labels and prior scores were already exposed. No new blind test or
independent measured Indian labels exist in this experiment.

Local hours and weekend flags have no date or longitudinal history. Use of
these models for forecast horizons, unseen corridors, seasonal comparisons or
GRU, LSTM and TFT research requires different data. Leg ordering does not
provide measured trip sequences. User selections do not provide supervised route
relevance labels. Use descriptive ranking over separately feasible candidates.

## Results on grouped development

The comparison refitted histogram gradient boosting using the same feature and
normalization scheme as the prior pipeline. Drive and energy also had a
two-layer MLP with a train-fitted StandardScaler. Each fitted candidate was
serialized and reloaded, and its validation predictions matched exactly. One
fit per candidate used the training partition only. The chosen estimator for
each target was frozen using the validation criterion before exploratory test
scoring. No tuning used the exposed test.

| Target | Train comparator | Validation comparator | Validation challenger | Choice |
| --- | --- | ---: | ---: | --- |
| Drive duration, min MAE | Frozen provider ETA | 10.3921 | Boosting 6.7586, MLP 9.4525 | Boosting |
| Pack energy, kWh MAE | 150 Wh/km × distance | 2.6102 | Boosting 0.9020, MLP 1.0616 | Boosting |
| Arrival SOC, percentage-point MAE | Nominal energy and pack balance | 5.6032 | Boosting energy 1.9306, MLP energy 2.2518 | Derive from selected energy |
| Compatible port available, Brier | Fit-partition prevalence | 0.21189 | Boosting 0.18590 | Boosting |
| Free plugs, count MAE | Train median | 0.60167 | Boosting 0.58602 | Boosting |
| Occupied plugs, count MAE | Train median | 0.59048 | Boosting 0.58204 | Boosting |
| Queue length, vehicle MAE | Train median | 0.44024 | Boosting 0.64822 | Train median |
| Wait, min MAE | Train median | 17.6131 | Boosting 21.8368 | Train median |
| Active charging, min MAE | Train median | 20.5787 | Boosting 7.5648 | Boosting |
| Tariff, INR/kWh MAE | Train median | 3.0397 | Boosting 2.7335 | Boosting |
| Bill, INR MAE | Train median | 169.4920 | Boosting 50.8542 | Boosting |

The drive MLP hit its L-BFGS iteration limit. The energy MLP completed without
a convergence warning. Fit and reload timing is descriptive for the local
CPU/software versions in `evaluation.json`. Full artifact reload took
30.64 ms. Across all selected targets, one-row warm p95 was at most 0.405 ms
and batch-32 warm p95 at most 0.473 ms (35 calls per target per size, one
threadpool worker, including input validation). Route service end-to-end
latency and process startup are outside these measurements.

### Drive and battery

Drive predicts positive full-leg traversal minutes for a simulator departure
condition. The underlying model predicts a multiplier for unadjusted OSRM
minutes. Energy predicts full-leg required pack kWh, including infeasible
attempts. Its model predicts a factor for nominal Wh/km. SOC uses that same
energy output and capacity balance, clipped at zero. Its MAE is computed on
completed legs. The 0% clip is a display boundary, never a way to make an
infeasible route feasible. Use predicted kWh against usable pack energy and
separate reserve constraints if the runtime applies the estimate.

The validation energy winner falsely marked 38 of 432 below-reserve attempts
as safe (8.80%). It predicted completion for 27 of 189 simulated incomplete
legs. The nominal comparator missed 163 below-reserve and 114 incomplete
attempts. Preserve all hard reserve and reachability constraints and treat the
model output as a simulation estimate.

### Availability and station targets

The positive event is at least one free modeled CCS2 slot. The simulation
always leaves at least one slot online; closures, total outages and operator
access are outside the label. Validation average precision was 0.85453 and
ROC AUC 0.72508. At the predeclared probability threshold of 0.50, precision
was 0.74516, recall 0.89623 and F1 0.81374. Ten-bin expected calibration error
was 0.03253 on these simulated rows. Keep probability separate from free and
occupied expected counts, and keep all three separate from observed status.
Count models have small validation improvements and no joint occupancy model.
Individual count estimates are bounded by the listed plug count.

The wait median is zero. On the 1,280 positive-wait validation rows its MAE
was 57.79 min, and it missed every positive wait. On waits of at least 60 min
its MAE was 105.34 min. Boosting improved those slices to 38.80 and 74.92 min
while worsening overall MAE. The median models for queue and wait remain
benchmark fallbacks. Zero from a median model carries no evidence that a
specific arrival avoids a queue. Preserve unknown waits in standard planning
and avoid treating the fallback as a comparative ranking benefit.

Active charging predicts transfer time for a stated SOC interval. It excludes
queue, handling and payment. Tariff and bill targets retain their historical
`synthetic_*_paise` names but output INR/kWh and INR, as declared by the
contract. Billing labels model a synthetic tariff, fees and tax; they cannot
supply a quote.

## Inference contract

```python
from services.ai.simulation.inference import load_bundle

predictor = load_bundle("/path/to/trusted-bundle-directory")
metadata = predictor.metadata
leg = metadata["support"]["directed_legs"][0]
drive_minutes, = predictor.predict("synthetic_drive_minutes", [leg | {
    "vehicle_id": "tata-nexon-ev-45-india",
    "road_provider": "osrm",
    "hour_ist": 18,
    "weekend": False,
    "rain_scenario": False,
    "ambient_c": 28.0,
    "payload_kg": 150,
    "hvac_kw": 0.8,
}])
```

The metadata object includes `version`, `schema`, `source`,
`simulation_only`, `reference_release`, `created_at`, `hashes`,
`support` and `targets`. Every target declares `kind`, ordered `features`,
`unit`, `transform`, `selected` and the train baseline value. The predictor
uses named dictionaries and orders features by this schema. It accepts a list
of rows and returns a list of floats in matching order. Unsupported targets,
invalid inputs, missing artifacts and corrupt artifacts raise `ValueError`.
An empty valid batch returns an empty list. `created_at` must be a valid
calendar date and time in the form `YYYY-MM-DDTHH:MM:SS[.fraction]Z` or
with an explicit signed `HH:MM` offset. A missing timestamp, a date by itself
or a timestamp without an offset invalidates the bundle.

- Every row supplies the exact `vehicle_id`. Drive rows include `leg_from`,
  `leg_to` and raw provider minutes and distance matching one of the
  supported directed references within 1 s and 1 m, subject to overall
  bounds. The optional `road_source_receipt` narrows matching to that
  reference. If provided, `road_provider` must be `osrm`.
- A station row includes the exact `station_id`, listed CCS2 count and modeled
  nameplate kW in `support.stations`. Resolve runtime aliases to these IDs
  using independently known mappings. No station is inferred by proximity
  alone.
- `support.bounds` declares engineered input limits. These are not measured
  field coverage or evidence that every combination occurred in training.
  The table below shows examples. Local hour, arrival hour and
  plug counts must be integral. `rain_scenario` and `weekend` must be
  booleans. Charging and derived SOC require one of 40, 42 or 44 usable kWh
  and charging requires a minimum five-point SOC gain in the supported
  charge window. Derived SOC accepts any departure SOC from 0–100% for the
  pack arithmetic. Actual training departure SOC was 50–100%.
- Apply scenario weather and payload explicitly. The `hour_ist` and
  `arrival_hour_ist` fields are local hour bins of the evaluator's departure
  and arrival, respectively. Do not supply already adjusted drive minutes
  or add the simulator's modeled HVAC energy a second time.
- Configure only the directory of an independently trusted local artifact.
  Hashes verify the loaded bytes against the local manifest, while Joblib
  deserialization requires provenance trust. The serving module does not
  import training or access the data generator. Estimator implementations
  still load when deserializing Joblib.


| Field | Accepted bounds | Observed v2 train range |
| --- | --- | --- |
| Ambient temperature (°C) | 21–40 | 21.02–39.96 |
| HVAC power (kW) | 0.20–2.12 | 0.20–2.1119 |
| Leg distance (km) | 4–179 plus directed reference match | 4.0523–178.5232 |
| Provider duration (min) | 5–151 plus directed reference match | 5.725–150.5117 |
| Departure SOC used in pack arithmetic (%) | 0–100 | 50–100 |

Payload was sampled in discrete 10 kg increments and may be interpolated
within the 70–330 kg input bounds. Supported battery capacities remain
40, 42 and 44 kWh. Station equipment is tied to the exact station reference.
An accepted range does not establish support for arbitrary weather, vehicle,
charger or route scenarios.

### Serving thread limits

The loaded predictor caps native libraries discovered by `threadpoolctl`
at one thread while it invokes an estimator and restores prior limits afterward.
A shared lock prevents overlapping serving calls from racing changes to
process-wide native limits. Constant baselines bypass the thread controls.
Cold deserialization still imports estimator classes. Load and cache trusted
artifacts outside a latency-sensitive request when enforcing an inference
budget. Cold bundle loading and concurrent request service latency are distinct
from the warm model-call timings above. The original bundle and evaluation
report remain unchanged. Its source hashes identify the historical code used
to fit and score that release.

## Metric definitions

Report MAE, RMSE, signed bias and R² for regressions. R² is unset for
constant/insufficient labels. Symmetric MAPE is the mean of
`2 × |prediction − actual| / (|prediction| + |actual|)` in percent, with a
zero/zero pair contributing zero. Report row counts and MAE for zero,
positive and at least 60-minute wait slices because relative error on
zero-heavy targets depends strongly on prevalence.

Availability reports prevalence, precision, recall, F1, average precision,
ROC AUC, Brier loss, log loss and ten equal-width reliability bins. Precision,
recall, F1 or ranking metrics are null when their denominators or class
conditions are undefined. ECE is the count-weighted absolute gap between mean
predicted probability and observed fraction per bin. This is descriptive
simulation calibration. No calibration transfer, interval coverage or
measured operational reliability claim follows.

The report records validation minus training error for each candidate and the
number of scenarios per split. The shared bundle carries frozen selections
for regression and availability. The exploratory test report scores only
those winners and the corresponding SOC calculation.
