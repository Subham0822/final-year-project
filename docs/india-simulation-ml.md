# VoltPath India corridor simulation and ML baselines

The offline pipeline builds labeled scenarios from the frozen Bengaluru–Bhubaneswar reference release. Every generated row carries `label_source=synthetic_simulation`, a scenario and row ID, a fixed split, and the referenced evidence release and source receipts. OSRM distances and raw drive times are provider estimates. Station ports and nameplate power are dated listing fields. Tata's advertised pack and OEM charging reference are specifications. Usable capacity, effective power and all outcome labels are modeled.

Use the [reference release](india-reference-release-2026-11-28.md) and [source register](../data/india-source-register.2026-11-28.1.json) for acquisition dates, rights, source URLs and field limits. The earlier HOLD decisions still apply to supervised training on measured Indian outcomes. This pipeline uses the existing bounded reference files and makes no network requests. It has no gateway, analytics or telemetry integration. The 20-trip pilot was canceled before participant collection. The platform retains its separate opt-in trip capture for future studies.

## Reproduce the run

From the repository root with Python 3.11+ and the existing AI requirements installed:

```sh
python -m pip install -r services/ai/requirements.txt
python -m services.ai.simulation.pipeline run --output .voltpath/india-simulation-v2
python -m services.ai.simulation.pipeline validate --output .voltpath/india-simulation-v2
python -m services.ai.simulation.pipeline generate --output .voltpath/india-simulation-v2-replay
cmp .voltpath/india-simulation-v2/drive.jsonl .voltpath/india-simulation-v2-replay/drive.jsonl
cmp .voltpath/india-simulation-v2/station.jsonl .voltpath/india-simulation-v2-replay/station.jsonl
python -m services.ai.simulation.pipeline train --output .voltpath/india-simulation-v2-replay
diff -qr .voltpath/india-simulation-v2/models .voltpath/india-simulation-v2-replay/models
python -m pytest -q
```

`generate` creates `drive.jsonl`, `station.jsonl` and `manifest.json`. `train` validates an existing generation and writes `models/metrics.json`, `models/selection.json`, and nine local Joblib files. `run` performs both stages. Output and model directories are published only after the corresponding stage succeeds. Use a fresh output directory for a new run. The default directory is `.voltpath/india-simulation-v2`, which is ignored by Git. Read the manifest for the seed, all configurable defaults, reference and generator hashes, and file counts and hashes. To override assumptions, pass `--config` to `generate` or `run` with a JSON file such as:

```json
{
  "seed": 20261129,
  "scenarios": 1000,
  "test_scenarios": 200,
  "split_seed": 2901,
  "tariff_base_inr_per_kwh": [12, 21],
  "session_fee_inr": [0, 20],
  "tax_fraction": 0.18
}
```

## What the labels represent

| Area | Simulation assumptions |
| --- | --- |
| Drive time | Replay four OSRM route templates, including both directions of the Balugaon detour. Scale estimated drive time by a scenario-wide traffic factor (0.90–1.16) and leg variation (0.93–1.10), peak hours (+13%), rain (+11%) and weekends (−4%). Cap average speed at 115 km/h. The label is full-leg drive time under the sampled conditions, including for attempts that exhaust the pack. | Model |
| Pack demand and SOC | Start from 150 Wh/km and adjustment terms for speed, payload, rain and sampled variability. Add HVAC energy based on simulated elapsed drive time. Sample 40/42/44 kWh usable and 50–100% departure SOC. Compute arrival SOC from pack balance, with a null arrival and explicit incomplete flag when full-leg energy exceeds starting energy. The reserve check uses 15%. Independent leg starts support sensitivity testing. They do not form a continuous trip or an end-to-end ETA. |
| Port state, queue and wait | Simulate 21 dated CCS2 site references. The model treats listed plugs as the upper bound on simultaneous slots. Simulate independent per-slot outages at 8% conditional on keeping at least one slot online via clipping. Draw busy state from scenario demand, local hour, weekend and station noise. Draw residual service from 5–45 min. If all online slots are busy, model zero or 1–4 queued vehicles with 18–55 min FCFS service times. The wait is the earliest port completion after serving the earlier arrivals. Total outages, closures, cancellations and abandonment are outside this simulation. |
| Active charging | Use the published nameplate as a proxy and select the lower nameplate for disputed same-pin ratings. The simulation caps charger input at 60 kW and varies assumed shared power (50–100%), battery efficiency (88–95%) and taper (70–90% below 60% SOC, 45–65% from 60–80%). Integrate the two bands using the requested SOC gain and usable pack capacity. Track battery and billed energy separately. Wait, payment and plug handling are outside active transfer time. |
| Tariff and bill | Draw a synthetic base of ₹12–21/kWh with simulated peak and nameplate multipliers, a ₹0–20 session fee and a configurable 18% tax assumption. Round tariffs and bills to paise. Bill equals metered kWh at the synthetic tariff plus the fee and modeled tax. These inputs do not represent an operator quote or tax determination. |

A scenario groups correlated rows for one route template and charger arrival snapshots using a shared capacity draw. Both datasets use the same assignment. The split seed shuffles development IDs and assigns one fifth to validation. With defaults, 800 development scenarios train the estimators and 200 select the per-target predictor. The 200 scenarios previously inspected for model comparison are now development validation. The deterministic final test uses new scenario indices 1000–1199 for the default seed. Custom configurations start the final range after all development scenarios and all previously inspected indices. The manifest records both ranges and the split rule, and reports record scenario counts and ID hashes for each split.

Training inputs are limited to features available at departure or before service. Occupancy, service times, realized waits, charge efficiency, metered kWh and realized tariffs are excluded. Validation checks hashes, exact seeded rows, unique IDs, group isolation, and energy, queue and bill arithmetic.

Fitted estimators and baselines use training rows only. A model must beat its comparator on validation MAE to be selected. Ties or missing validation metrics use the comparator. The pipeline writes the selected predictor, rationale, validation metrics and artifact hashes to `models/selection.json` before accessing final test outcomes for scoring. It then reloads all nine saved packages, applies only the frozen choices and writes final MAE and RMSE for each target in `models/metrics.json`. Arrival SOC uses the energy package and its own frozen selection, with scores for completed legs. For trusted local packages, `services.ai.simulation.training.predict_selected` applies the saved choice in the reported units. All artifacts remain offline and simulation-only.

Roads, stations and vehicle references recur across splits. These results characterize new simulated conditions on the fixed reference corridor. Field accuracy and generalization beyond that corridor remain unverified.

## Exploratory results from schema v1

Python 3.13.0, NumPy 2.1.3, scikit-learn 1.5.2 and Joblib 1.4.2 produced byte-identical datasets, manifests, metrics and model files across two independent runs. There were 8,500 drive rows and 21,000 station rows. The inspected comparison set covered 200 scenarios, 1,778 drive rows and 4,200 station rows. It included 189 incomplete legs, 432 legs below reserve or incomplete, 740 positive queues and 1,280 positive waits. Model artifacts were reloaded and used to make a prediction.

| Target | Unit | Comparator MAE | Model MAE | Selected |
| --- | --- | ---: | ---: | --- |
| Drive time | min | 10.392 | 6.759 | Model |
| Required pack energy | kWh | 2.610 | 0.902 | Model |
| Arrival SOC, completed legs | pp | 5.603 | 1.931 | Model |
| Occupied plugs | plugs | 0.590 | 0.582 | Model |
| Free plugs | plugs | 0.602 | 0.586 | Model |
| Queue length | vehicles | 0.440 | 0.648 | Training median |
| Queue wait | min | 17.613 | 21.837 | Training median |
| Active charging time | min | 20.579 | 7.565 | Model |
| Tariff | ₹/kWh | 3.040 | 2.734 | Model |
| Bill | ₹ | 169.492 | 50.854 | Model |

The comparator is raw provider ETA, the preset Wh/km formula, or the training median, as applicable. The queue and wait models have higher MAE than the median. These earlier scores were used for exploratory comparison. See the v2 report for the fresh final test. Field accuracy, generalization beyond the reference sites and vehicle, and model use in the runtime planner remain unverified.

## Train and evaluate the shared bundle from existing data

The shared bundle has an independent, read-only input entry point. It accepts
the two designated existing releases and a new output directory. The v1 input
establishes provenance. Only v2 development rows fit and select models. This
entry point does not call the generator or the seeded replay validator.

```sh
python3 -B -m services.ai.simulation.evaluation \
  --v1 /path/to/india-simulation-20261129 \
  --v2 /path/to/india-simulation-v2 \
  --output /path/to/new-voltpath-ml-phase-artifacts
```

`evaluation.json` contains candidate train and validation metrics, fit and load
times, calibration bins, reserve and wait slices, and warm inference latency.
`selection.json` records choices frozen on validation. `bundle.json` defines
the shared inference contract and hashes. `models.joblib` contains the selected
estimators. The `candidates/` directory preserves independently reloaded
research estimators. Select on validation MAE for regression and Brier loss for
availability, keeping the comparator on an exact tie. Leave the previously
exposed v2 test unscored by default. `--score-exposed-test` adds an exploratory
evaluation of frozen winners and cannot establish a new blind result.

See [model cards and inference contract](ml-phase-model-cards.md) for supported
inputs, metric interpretation and model limitations.
