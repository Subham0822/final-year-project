# VoltPath India corridor simulation and ML baselines

The offline pipeline builds labeled scenarios from the frozen Bengaluru–Bhubaneswar reference release. Every generated row carries `label_source=synthetic_simulation`, a scenario and row ID, a fixed split, and the referenced evidence release and source receipts. OSRM distances and raw drive times are provider estimates. Station ports and nameplate power are dated listing fields. Tata's advertised pack and OEM charging reference are specifications. Usable capacity, effective power and all outcome labels are modeled.

Use the [reference release](india-reference-release-2026-11-28.md) and [source register](../data/india-source-register.2026-11-28.1.json) for acquisition dates, rights, source URLs and field limits. The earlier HOLD decisions still apply to supervised training on measured Indian outcomes. This pipeline uses the existing bounded reference files and makes no network requests. It has no gateway, analytics or telemetry integration. Opt-in pilot observations stay in the platform's existing telemetry store and eligibility rules.

## Reproduce the run

From the repository root with Python 3.11+ and the existing AI requirements installed:

```sh
python -m pip install -r services/ai/requirements.txt
python -m services.ai.simulation.pipeline run --output .voltpath/india-simulation-20261129
python -m services.ai.simulation.pipeline validate --output .voltpath/india-simulation-20261129
python -m services.ai.simulation.pipeline generate --output .voltpath/india-simulation-replay-20261129
cmp .voltpath/india-simulation-20261129/drive.jsonl .voltpath/india-simulation-replay-20261129/drive.jsonl
cmp .voltpath/india-simulation-20261129/station.jsonl .voltpath/india-simulation-replay-20261129/station.jsonl
python -m services.ai.simulation.pipeline train --output .voltpath/india-simulation-replay-20261129
diff -qr .voltpath/india-simulation-20261129/models .voltpath/india-simulation-replay-20261129/models
python -m pytest -q
```

`generate` creates `drive.jsonl`, `station.jsonl` and `manifest.json`. `train` validates an existing generation and writes `models/metrics.json` and nine local Joblib files. `run` performs both stages. Output and model directories are published only after the corresponding stage succeeds. Use a fresh output directory for a new run. The default directory is `.voltpath/india-simulation-v1`, which is ignored by Git. Read the manifest for the seed, all configurable defaults, reference and generator hashes, and file counts and hashes. To override assumptions, pass `--config` to `generate` or `run` with a JSON file such as:

```json
{
  "seed": 20261129,
  "scenarios": 1000,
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

A scenario groups correlated rows for a sampled route template and independent charger arrival snapshots using a shared vehicle capacity draw. A separate seed assigns 80% of scenario IDs to training and 20% to test before fitting. Roads, stations and the vehicle preset recur across splits, so the holdout measures generalization to new simulated conditions on this fixed scope. Training features are limited to inputs available at departure or before service. Occupancy, residual and queued service, realized wait, charge efficiency, metered kWh and billed tariff are excluded from model inputs.

Validation checks input and file hashes, exact reproducible rows and schema, unique IDs, group isolation, speed and pack balance, port counts and FCFS timing, charging energy and power, and bill arithmetic. The metrics report records the feature schema, split hashes, model hashes, held-out label coverage and baseline metrics. Compare the models using their reported units. The ETA model predicts a ratio to raw provider time and the energy model predicts a ratio to nominal pack demand. The model packages record those scaling rules. Arrival SOC is derived from estimated energy and scored on completed legs only.

Each report target and saved model package records `selection.predictor`, its rationale, and the selected MAE. The model is selected only when its MAE is strictly lower than the comparator. Ties, missing scores, and inferior models use the comparator. Saved packages retain both estimators and comparator inputs for offline analysis. For trusted, locally generated packages, `services.ai.simulation.training.predict_selected` applies the selection and returns predictions in the reported units. The same grouped holdout is used for comparison and selection, so these scores do not independently validate the chosen predictors.

## Verified default results

Python 3.13.0, NumPy 2.1.3, scikit-learn 1.5.2 and Joblib 1.4.2 produced byte-identical datasets, manifests, metrics and model files across two independent runs. There were 8,500 drive rows and 21,000 station rows. The holdout covered 200 scenarios, 1,778 drive rows and 4,200 station rows. It included 189 incomplete legs, 432 legs below reserve or incomplete, 740 positive queues and 1,280 positive waits. Model artifacts were reloaded and used to make a prediction.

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

The comparator is raw provider ETA, the preset Wh/km formula, or the training median, as applicable. The queue and wait models have higher MAE than the median. The numbers characterize the simulation only. Field accuracy, generalization beyond the reference sites and vehicle, and model use in the runtime planner remain unverified.
