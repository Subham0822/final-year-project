# VoltPath model, data and demonstration audit — 11 December 2026

## What the current website actually serves

The normal Trip Planner calls `POST /route/recommend`. It obtains road candidates from OSRM, with Mapbox or a heuristic as fallback; searches compatible charging stops; calculates battery energy with the generic vehicle's distance/efficiency physics rule and a planning margin; applies an illustrative departure-hour time multiplier; and ranks feasible routes with a weighted rule. The normal request sets `syntheticWaitPrice=true`, so missing waits and tariffs are filled with deterministic scenarios. **The normal Trip Planner does not call the trained GNN or LSTM.** Its `energyEstimateKwh.source` was `physics` in the tests below. An experimental ridge/boosting simulation bundle is disabled for normal requests unless explicitly configured, and the website's normal synthetic wait/price option bypasses it.

The trained deep route system is available through `POST /research/deep-routes` for seven directed south-India corridors, plus the original Bengaluru → Bhubaneswar corridor. Its old Deep Route page now redirects to Trip Planner, so these models are **not visible in the main Trip Planner UI**. Trip Outcomes displays the deep model's saved research scores, which are not the accuracy of the normal route request. Gemini is a pretrained external LLM; VoltPath sends the returned route facts to it for a checked summary. Gemini does not select a route and is not trained on VoltPath datasets.

## Models, training data, inputs and outputs

| Component | Trained and tested on | Runtime inputs | Output and current use |
| --- | --- | --- | --- |
| Residual directed-edge GNN | Five training corridors with 300 synthetic scenarios each; Bengaluru → Mangaluru validation (200); Chennai → Coimbatore final test (240). Road graphs and weather are public inputs; drive time and energy targets are simulated. | Directed road adjacency; leg distance and OSRM ETA; hour, weekend, rain, temperature, wind, payload; listed destination charger ports and power. | Predicted driving minutes and pack kWh per road leg. Used only in the deep research endpoint. It guides the battery-feasible candidate enumeration; it does not invent roads. |
| Attention LSTM route selector | Trained after the GNN on ordered candidate route sequences with synthetic realized utility labels, on the same corridor split. | Each candidate's ordered leg/charging features, predicted time/energy, expected wait/cost, charging amount/duration, stop flags and user time/wait/cost preference weights. | Score for each feasible candidate and best route among up to six policies (two frozen charger paths × three charging targets). Selected model for the seven-corridor research release. |
| Attention GRU | Same data and task as the LSTM; comparison model. | Same route sequence and preferences. | Comparison score; lost to LSTM on the held-out corridor. Not the selected seven-corridor model. The older one-corridor research release uses a separate GNN + GRU. |
| Normal route planner: physics plus constrained scoring | No model training. The physics consumption rule and score weights are declared formulas. | Entered origin/destination, departure, starting battery, internal 75 kWh/6.5 km-per-kWh CCS2 vehicle, OSRM road routes, charger listings, assumed waits/prices. | Feasible routes, estimated energy, time, charging cost and selected route in Trip Planner. |
| Regional ridge and hybrid residual boosting | Separate synthetic road scenarios and a separate synthetic holdout; see `reports/simulated-model-comparison.md`. | Road distance/ETA, time/weather/payload/vehicle assumptions. | Experimental time/energy predictions and display-only comparisons. Normal Trip Planner's tested results were physics; these are not the seven-corridor GNN results. |
| Legacy hour-only random forest traffic model | US Metro Interstate Traffic Volume CSV, 38,563 train and 9,641 test rows; target is US hourly traffic volume. | Hour alone. | Prototype traffic multiplier in older AI code; normal Trip Planner uses its own illustrative time-band rule instead. Its US test score is not an Indian traffic accuracy claim. |
| Gemini route summary | No project training or test split. A Google pretrained model is prompted with the current returned feasible routes and checked comparison facts. | Time, cost, wait, stops, energy and supported traffic evidence from the current route response. | Short “Why this route?” summary; local fact-based text is used when Gemini fails or only one route is feasible. |

## Which records are real, and which are generated?

| Record | Provenance | What it establishes |
| --- | --- | --- |
| Frozen directed routes, geometry, distance and baseline ETA | `data/multi-corridors-osrm-v1.json`; OSRM request URLs, retrieval times and hashes | Real provider route estimates, **not actual trip durations**. |
| CCS2 sites, listed plug count and power | `data/stations.india.json` and cited BEE/Open Charge Map/operator listings | Public listing facts, **not live free ports or queue lengths**. |
| Hourly 2025 temperature, rain and wind | `data/multi-corridors-weather-2025-v1.json.gz`, sourced from Open-Meteo historical reanalysis with request and response hashes | Historical model-assisted weather for the selected points, **not a measured trip outcome**. |
| GNN driving-time/energy targets | `services/ai/deep_routes/multi_data.py::synthetic_outcomes` | Synthetic outcomes based on provider ETA/distance, hour, sampled traffic factor, weather, payload and random variation. |
| LSTM/GRU wait, tariff and best-choice targets | `services/ai/deep_routes/data.py::route_observation`; synthetic arrays in `reports/deep-routes-multi-v1/*-synthetic.npz` | Synthetic queue/tariff shocks and a synthetic time/wait/cost utility winner. |
| Normal Trip Planner's missing wait/price | `services/platform/routing.py::charge_for_leg` | Deterministic display scenarios, **not trained predictions or observed values**. Wait is bounded to 0–45 minutes; fallback rate is approximately ₹16–₹24/kWh, depending on listed power and hour. A valid posted quote wins when available. |
| Completed Indian EV trips | None used for this release | No measured route or model accuracy. The planned driver pilot was cancelled. |

The deep simulator samples a traffic multiplier of 0.90–1.16, payload of 70–330 kg, starting charge of 65–100%, and a 6% random spread around simulated road outcomes. Its expected tariff is ₹16–₹19/kWh before an additional synthetic ±₹4/kWh site shock; its queue time varies with listed ports and another synthetic site shock. These ranges make internally coherent scenarios. **They have not been calibrated against a matched Indian dataset of actual charging queues, bills and completed trips**, so they cannot be presented as known real-time ranges or proof of real-world accuracy. A public listing of charger power does not validate its simulated wait.

## How the models were checked

The latest seven-corridor release holds out an entire road corridor and later weather periods: five train corridors use January–August 2025 weather; validation is Bengaluru → Mangaluru with September–October; final test is Chennai → Coimbatore with November–December. Input files are hashed, and the model and simple baselines are scored against the same simulator labels. On the 240-scenario final synthetic test:

| Check | Deep model | Simple comparison |
| --- | ---: | ---: |
| Road-leg drive-time mean absolute error | GNN 5.06 minutes | OSRM ETA 6.75 minutes |
| Road-leg pack-energy mean absolute error | GNN 0.58 kWh | Fixed 150 Wh/km rule 1.14 kWh |
| Correct best plan among six | LSTM 92.92% | Expected-utility rule **92.92%** |
| Correct best plan among six | GRU 51.25% | — |

“Correct” here means agreement with the synthetic simulator's winner. The LSTM **ties** the simple utility rule; it has not proved a better real route. The GRU generalized worse to the held-out path mix. MAE means the average absolute difference between prediction and the synthetic target; it is not a percentage accuracy. The safety code also checks battery reserve and applies a conservative energy margin, but its real-world reserve-miss rate is unknown. The older Bengaluru → Bhubaneswar model's 75.83% GRU test score comes from a different one-corridor experiment and should not be pooled with 92.92%.

**Defensible viva answer:** “We used public road, weather and charger-listing inputs, but generated outcomes where measured Indian trips and queues were unavailable. We separated corridors and time periods for testing and compared each deep model against a simple baseline. The GNN reduced simulated time and energy error; the LSTM matched, but did not beat, the simple route rule. We have not measured real-trip accuracy, so our app demonstrates a working route system and simulation-tested models, not proven real-world superiority.”

## Reproducible demonstration checks run on 11 December 2026

| Test input | Result | What it demonstrates |
| --- | --- | --- |
| Live website, Kolkata → Durgapur, 90% battery | Four returned routes; direct route chosen; 2 h 55 min, 192.55 km, zero charging stops; a short Gemini summary appeared in “Why this route?”. | Main planner candidate list, battery feasibility and Gemini display. These are estimates, not an observed trip. |
| Live website, same trip, 30% battery | One feasible one-stop route; 4 h 46 min, ₹548.44 modeled charging cost, 9 min modeled wait. | The route recommendation changes with starting charge; with one feasible route the app uses a local explanation. |
| Deep research endpoint, Bengaluru → Chennai, 9:00 AM, dry, 80% | GNN + LSTM returned six candidates; selected Path 2, charge to 65%; 291.4 predicted driving minutes, 59.4 kWh, 2.1 min modeled wait, ₹349.97 modeled charging cost. | Deep network inference on a supported frozen corridor; **not shown by normal Trip Planner**. |
| Same deep corridor, 6:00 PM, rain, 80% | Six candidates; same selected path, but 312.8 driving minutes and 61.15 kWh. | Time/weather inputs change predictions, but this one comparison did not change the chosen route. |
| Deep research endpoint, Chennai → Coimbatore, 6:00 PM, dry, 80% | Six candidates; Path 2, charge to 95% selected; 438.9 driving minutes, 85.63 kWh, 16.7 min modeled wait and ₹797.84 modeled charging cost. | A second supported corridor and charging-policy comparison. |

The live website tests used its running local services; the separate backend regression checks used an offline OSRM fixture. These are functional demonstration checks, **not accuracy measurements**, because no actual trip outcomes were collected. `python -m pytest services/ai/tests/test_deep_routes.py -q` passed 17 tests after the Gemini validator correction.

Primary project evidence: `reports/deep-routes-multi-v1/report.json`, `reports/deep-routes-multi-v1/selection.json`, `services/ai/deep_routes/{multi_data.py,multi_train.py,multi_infer.py,data.py}`, `services/routing_service/main.py`, `services/platform/routing.py`, `components/voltway/lib/planningRequest.ts`. External input descriptions: [OSRM](https://project-osrm.org/docs/v26.5.0/index.html), [Open-Meteo historical weather](https://open-meteo.com/en/docs/historical-weather-api), [Open Charge Map API](https://openchargemap.org/develop/api).
