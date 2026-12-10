# VoltPath: candidate prediction, safe route selection and explanation

## Status and decision

This is the target architecture, with the first deep-learning benchmark completed.
The deep networks are **research artifacts**, not currently used by the live
planner. The existing route engine still generates candidate routes, checks
battery reserve and ranks feasible options. An LLM summary and learned route
selector have **not** been integrated. There are no measured Indian-trip
outcomes that validate route accuracy.

```
Origin, destination, departure and starting charge
  → road-provider candidate routes + charger catalog
  → context at each leg/charger arrival: local time, weather, traffic,
    station equipment, tariff/availability observations when available
  → outcome predictors: time, energy, wait, price, charging duration
  → hard battery/connector/reserve and missing-data checks
  → rank all feasible candidates; retain the complete comparison list
  → fact-checked natural-language explanation of the chosen route and tradeoffs
```

The generic vehicle remains an internal assumption, so the user need not pick
a vehicle. Time and starting charge are already editable. Weather should be
filled automatically for the route/departure where a reliable forecast exists,
with an explicit fallback when it does not. Useful extra factors are expected
arrival time at each charger, road distance and provider ETA, reserve margin,
connector compatibility, listed charging power, observed availability age,
charging duration and estimated total cost. Traffic and station state should
be time-specific; the model should never use observations made after the
prediction time.

**Route selection:** initially use the existing auditable constrained
multi-objective ranking. A second DL ranker is justified only after a route
choice target is defined and independently checked: for example, realized
trip utility from matched pre-departure predictions and completed trips.
Synthetic preferences can test the software, but fitting a neural ranker to
the same weighted-score formula would merely imitate that formula. Model
complexity does not make such a ranker more correct.

**Explanation:** the selection result should pass a structured fact object to
an LLM after ranking. The LLM may paraphrase the recommendation, its top
factors, and alternatives. It must not choose a route, invent prices/waits,
or turn unknown values into numbers. Verify route IDs and every numeric value
against the fact object before display; use a deterministic factual summary
if the LLM is unavailable or verification fails. The current frontend already
has deterministic analysis text; it is not an LLM call.

## Dataset inventory and provenance

| Information | Current source | Real or synthetic? | What it supports |
|---|---|---|---|
| Public charging locations, connector/rating and listed plugs | Frozen `data/stations.india.json`, with source URLs and audit receipts in `data/india-source-register.2026-11-28.1.json`; [BEE public station list](https://beeindia.gov.in/show_content.php?lang=1&level=2&lid=67&ls_id=345), [Open Charge Map API](https://openchargemap.org/develop/api), and bounded operator listings | Real **listing records**; operational state is unverified | Candidate charger geography and equipment, not actual free ports or wait |
| Road distance and baseline ETA | OSRM/Mapbox responses or frozen OSRM reference routes | Real provider estimates, not completed trip outcomes | Candidate geometry and baseline drive estimate |
| Vehicle specifications | `data/vehicle-presets.india.2026-11-28.1.json` and its cited manufacturer reference | Published specification plus explicit usable-capacity assumptions | Generic battery/charging setup, not measured efficiency |
| Traffic input | Bundled `Metro_Interstate_Traffic_Volume.csv` is a US traffic dataset; local time-band scenarios are generated | Real US source, **not Indian traffic ground truth**; India factors are synthetic | Prototype time dependence only |
| Weather | Current simulation uses sampled rain, ambient temperature and HVAC power | Synthetic scenarios, no historical matched Indian weather records in this release | Sensitivity experiments only |
| Drive time and energy labels | `services/ai/simulation/train_regional.py::drive_examples` | Synthetic outcomes, generated from provider estimate, distance, time, weather, payload and noise | Offline training and simulation-only evaluation |
| Free ports, queue, wait, charge duration, tariff and bill labels | `services/ai/simulation/train_regional.py::station_examples` | Synthetic outcomes, based on listed station equipment plus sampled demand, occupancy, power and price | Offline training and simulation-only evaluation; no live quote |
| Completed trips | `measured_trips` collection and cancelled pilot plan | No matched completed-trip evaluation set | No measured accuracy claim |

Synthetic values can be **plausible and varied** but cannot honestly be made
“completely real.” Their generator and label origin must remain visible in
research data and model cards. The current station generator varies by station
equipment and time; it does not learn operator-specific historical queues or
tariffs. A future synthetic dataset should bound values using sourced operator
tariffs and observed charger behavior where permitted, vary correlated factors
by location/season/hours, and reserve entirely separate corridors and later
time periods for evaluation. None of those steps guarantees freedom from
overfitting or underfitting; train/validation curves, group-specific errors,
calibration and independent observations are necessary checks.

## First deep-learning experiment

Reproduce with `python3 -m scripts.benchmark_deep_models`. Its JSON report,
research weights, and compressed synthetic CSV rows are under
`reports/deep-model-benchmark-2026-12-10/`. Each dataset row has
`label_source=synthetic_simulation`, a split and a group identifier; charger
rows carry the station ID used for disjoint splitting.
The two multi-output PyTorch networks have four hidden layers (128, 128, 64,
32 units), ReLU activation, AdamW, robust loss, train-only normalization and
validation early stopping. A histogram gradient boosted tree receives the
same input fields and the same train/validation/test partitions. Road
scenarios have independent seeds; station IDs are disjoint across partitions.
The test set is evaluated after model selection. All scores are synthetic MAE.

| Target | DL validation | Tree validation | DL test | Tree test | Selected on validation |
|---|---:|---:|---:|---:|---|
| Drive time, min | 10.143 | **7.590** | 9.812 | **7.318** | Tree |
| Pack energy, kWh | 2.075 | **1.614** | 2.026 | **1.546** | Tree |
| Charger wait, min | **23.536** | 24.059 | **22.679** | 23.149 | DL, research only |
| Tariff, ₹/kWh | 2.561 | **2.537** | 2.628 | **2.596** | Tree |

The deep model loses on time/energy and narrowly on tariff. The likely reason
is that these labels are produced by compact, mostly tabular formulae with
simple time interactions and noise, where trees fit the nonlinear thresholds
efficiently. This is an **inference about the experiment**, not a proven
causal diagnosis. The small wait advantage is not enough to deploy: 3,710 of
5,808 test wait rows are zero. On 2,098 positive waits, DL MAE was 56.945
versus 58.704 min for trees; on 891 waits of at least an hour it was 102.622
versus 106.835 min. Both are too imprecise for a reliable per-stop wait.
A deeper sequence model needs real, ordered traffic
and charger occupancy histories; the current independent scenario rows do
not provide that temporal signal. The existing tree/physics route predictors
therefore remain the serving choice.

## Integration gates

1. Collect or license point-in-time Indian weather, traffic and charger
   observations, retaining source URL, timestamp, geography and license.
2. Refit and compare models on the **same** grouped route/corridor/time split.
   Report MAE by condition, positive-wait error, high-wait error, battery
   underestimation, reserve misses, uncertainty coverage and inference time.
3. Add a route-level evaluation set with complete candidate pools and a
   predeclared objective. Compare ranking regret and top-choice agreement with
   the current constrained selector. Never let an ML score override hard
   feasibility.
4. Integrate the winning predictors with versioned artifacts, bounded inputs,
   timeout/fallback and per-field provenance. Show all candidate routes and
   the chosen one in the existing results list.
5. Add the validated LLM explanation stage using the structured route facts
   and a deterministic fallback, then test numerical and source fidelity.

This sequence preserves a working app while adding deeper models where the
data can justify them.
