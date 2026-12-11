# Two-stage deep EV routing experiment

The later seven-corridor release and unseen-corridor benchmark are documented
in `docs/multi-corridor-deep-routing-2026-12-10.md`. This page preserves the
original one-corridor benchmark and its GRU selector.

## Model names and what is built

1. **Candidate generation: Directed Edge Message-Passing GNN.** The model
   receives the frozen OSRM road graph, local hour, historical weather, generic
   vehicle payload and listed charger equipment. Two graph message-passing
   layers estimate each road leg's driving minutes and kWh. A battery- and
   connector-aware search then enumerates feasible road paths with 65%, 80%
   and 95% charging targets. It returns every feasible candidate.
2. **Best route selection: attention LSTM and attention GRU.** These are
   trained separately from the GNN, after its edge estimates are frozen. Each
   reads the *ordered* road legs and charging stops for every feasible
   candidate, plus time/wait/cost preferences. Both learn a route score from
   synthetic trip utility labels. The lower validation cross-entropy selects
   the GRU for the experimental inference command. Hard battery feasibility
   is checked before either selector sees a candidate.

The trained experiment is runnable with
`python3 -m services.ai.deep_routes.infer --hour 18 --rain --soc 80` from the
repository root. It returns the selected route, all alternatives, modeled
charging stops and a grounded explanation. This currently supports the
**frozen Bengaluru–Bhubaneswar corridor only**. The website now has a
separate **Deep route lab** at `/deep-routes` backed by
`POST /research/deep-routes`, with hour, weather, starting battery and
time/wait/cost preferences. Run `npm run dev:all` in an environment with
`services/ai/deep_routes/requirements.txt` installed. The normal Trip Planner
now sends the supported Bengaluru → Bhubaneswar city pair with 65–100% starting
battery to that lab. It fetches Open-Meteo's hourly forecast for the selected
departure and runs both models automatically. If the forecast cannot be read,
the lab asks for entered weather conditions. Other city pairs use the road
provider and battery physics route engine. The old automatic linear simulation
bundle is disabled by default and requires explicit operator opt-in.
Docker Compose builds a separate routing image with CPU PyTorch 2.6.0 for this
endpoint; the image has not been built in this change.
The GNN estimates edge outcomes and guides the
search; it does not invent a road graph or generate arbitrary roads.

The explanation stage sends all feasible plans' displayed route metrics,
ranked route labels, waypoints and charging targets to Gemini when
`GEMINI_API_KEY` is supplied to the routing process. The default model is
`gemini-3.5-flash-lite`, configurable through `VOLTPATH_GEMINI_MODEL`.
Gemini chooses up to three comparisons of the selected plan with alternatives
from checked numeric facts. The server verifies the returned fact IDs and
formats the chosen comparisons in plain language. A local comparison appears
when Gemini is unavailable or returns an invalid response. The LLM cannot
change the selected route. Route facts are sent to Google for this feature.
The [free tier](https://aistudio.google.com/docs/pricing) has usage limits,
and Google says free-tier content may be used to improve its products. A live
request with the first supplied key on 11 December 2026 returned HTTP 403
`PERMISSION_DENIED`, including for the model-list endpoint. A second key also
returned 403; Google reported that its project was suspended. A third key
passed the model-list check and a live Bengaluru → Chennai request: the route
model returned six feasible plans, and Gemini selected the verified
`lowest_drive_time` reason under the earlier reason-code implementation.
The key was used only for that check and was
not saved in the project files. For future app runs, an active project key must
be configured in the routing-service environment or local `.env` file; see
[Google's key guidance](https://aistudio.google.com/docs/api-key).

## Public input versus generated target

| Field | Source and status | Role |
|---|---|---|
| Road graph, leg distance and baseline ETA | Frozen OSRM provider responses audited in `data/india-reference-evidence.2026-11-28.1.json`; see [OSRM API](https://project-osrm.org/docs/v26.5.0/index.html). **Real provider estimates, not completed trips.** | Graph and route shape |
| Charger sites, CCS2 plugs and listed power | Audited corridor release, linked to [BEE's station list](https://beeindia.gov.in/show_content.php?lang=1&level=2&lid=67&ls_id=345), Open Charge Map and bounded operator listings. **Real listings; live status unknown.** | Charger nodes and equipment |
| Hourly temperature, rain and wind at three corridor points in 2025 | Frozen `data/india-weather-openmeteo-2025.json` from [Open-Meteo historical reanalysis](https://open-meteo.com/en/docs/historical-weather-api), with URL, retrieval time and response hash. **Public model-assisted historical weather, not road observations.** | Weather input |
| Traffic, driving time and energy outcomes | Generated by `services/ai/deep_routes/data.py` from real road estimates, weather and declared variation assumptions. **Synthetic labels.** | GNN training |
| Charger waiting, dynamic price and route utility | Generated by the same simulation; no historical operator queue or tariff series has been acquired. **Synthetic labels.** | LSTM/GRU training |
| Starting charge and generic 75 kWh vehicle | 65–100% sampled start and the project's internal generic vehicle assumption. **Assumptions, not measured trips.** | Feasibility and scoring |

Weather periods are split by time: January–August train, September–October
validation, November–December test. Scenario seeds are also disjoint. The
same road edges recur across splits, so scores test new weather/scenario
conditions on one graph, **not new-corridor generalization**. Charger site
identity and public equipment are never treated as observed availability.

## Held-out synthetic results

From `reports/deep-routes-v1/report.json`, with 640 train, 160 validation and
240 test scenarios. Every test scenario had six feasible candidate policies.
Each split's compressed `edge-*.npz` and `routes-*.npz` files preserves the
model inputs, synthetic labels and weather timestamps. Shared charging sites
receive the same synthetic queue/price shock across alternatives in a
scenario; candidate plans do not get independent versions of the same site.

| Task | Model | Test result | Comparison |
|---|---|---:|---:|
| Leg drive time | GNN | 5.862 min MAE | Provider ETA: 10.990 min MAE |
| Leg pack energy | GNN | 0.685 kWh MAE | 150 Wh/km nominal: 2.067 kWh MAE |
| Best of six route plans | LSTM | 74.58% top-choice agreement | Train-majority choice: 66.67% |
| Best of six route plans | GRU | **75.83%** top-choice agreement | Provider-fastest choice: 8.33% |

GRU validation cross-entropy was 0.9730, versus LSTM 0.9848, so GRU is the
experimental choice. Its test mean normalized utility regret was 0.0208,
versus 0.0277 for always choosing the most common train option. The sequence
models beat that baseline on these synthetic labels, but the route task has
just two real road shapes and six charging policies. Most other variation is
synthetic; this evidence is insufficient to replace the website's route
selector or claim real-trip accuracy.

The historical weather, road listing facts and charger catalog are real
external inputs. Their presence does not turn the synthetic driving, wait,
cost or best-route labels into measured outcomes. The cancelled 20-trip pilot
contributes no results.

## Reproduce

```sh
python3 -m scripts.fetch_corridor_weather
python3 -m services.ai.deep_routes.train --output reports/deep-routes-v1
python3 -m services.ai.deep_routes.infer --hour 18 --rain --soc 80
python3 -m pytest -q services/ai/tests/test_deep_routes.py
```

Training writes `candidate-gnn.pt`, `selector-lstm.pt`, `selector-gru.pt`,
six synthetic `.npz` datasets, `selection.json` and `report.json`. It requires
PyTorch and NumPy on the
training machine. The source and weather files are frozen in this release;
rerunning the fetch updates the weather retrieval metadata. Neither script
modifies the live route service or UI.

## What is still required for the requested live architecture

- Extend the deep-model serving contract to normal route options, including
  full map geometry and station state, after broader road coverage is trained.
- Expand the audited road graph beyond this one corridor and evaluate on
  unseen roads and dates. More road shapes are necessary to train a credible
  route selector.
- Obtain real trip/charger outcomes where possible, or keep synthetic labels
  explicit. Compare route regret and battery reserve misses against the live
  ranking rule before replacing it.
- Expand the route-comparison explanation to normal planner routes once those
  routes share the same verified metric contract.

Research basis: [DCRNN](https://research.google/pubs/diffusion-convolutional-recurrent-neural-network-data-driven-traffic-forecasting/)
demonstrates graph/recurrent modeling of directed road traffic, while an
[EV route energy study](https://opus.lib.uts.edu.au/bitstream/10453/181426/2/Optimal_Electrical_Vehicle_Charging_Planning_and_Routing_Using_Real-Time_Trained_Energy_Prediction_With_Physics-Based_Powertrain_Model.pdf)
uses LSTM for sequential energy prediction. VoltPath's models here are its
own simpler, scoped implementations, not replications of those published
models or their reported accuracy.
