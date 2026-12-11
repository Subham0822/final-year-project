# VoltPath multi-corridor deep route release

## What runs in the app

The Trip Planner sends seven supported south-India city pairs with 65–100%
starting charge to the new multi-corridor GNN and attention LSTM. Its previous
Bengaluru → Bhubaneswar research route still uses the original one-corridor
GNN and GRU. The deep route page shows every feasible road/charging plan,
the selected plan, expected time, energy, modeled wait/cost and a grounded
explanation. With `GEMINI_API_KEY`, Gemini receives every feasible plan's route
metrics and chooses comparisons that explain the selected plan's visible advantages and tradeoffs.
The selected plan stays fixed and comparison claims are checked against the
numbers before the app displays them in plain language; otherwise a local comparison is used. It obtains a departure-hour Open-Meteo forecast when one
is available. The old automatic linear simulation bundle is off by default;
other city pairs still use the road-provider/battery-physics planner.

The seven new pairs are Bengaluru → Chennai, Bengaluru → Coimbatore,
Chennai → Madurai, Kochi → Bengaluru, Bengaluru → Mangaluru,
Chennai → Coimbatore, and Thiruvananthapuram → Coimbatore. They are directed
roads; reverse directions are not included. The candidate set is two
provider-routed charger paths × three charging targets (65%, 80%, 95%).
The GNN predicts road-leg time and pack energy on the directed graph;
battery checks enumerate feasible plans. The LSTM scores each ordered plan
using time, weather, charging and user preference features. The internal
generic vehicle assumption is 75 kWh, 6.5 km/kWh and up to 200 kW DC input;
station listed power may be lower.

## Data provenance

| Data | Exact source | Status |
| --- | --- | --- |
| Directed road legs, distance, provider ETA | Frozen [OSRM route API](https://project-osrm.org/docs/v26.5.0/index.html) responses with request URLs, retrieval times and response hashes in `data/multi-corridors-osrm-v1.json` | Real provider estimates, not trip outcomes |
| CCS2 locations, listed plug count and power | Existing reviewed `data/stations.india.json`, with original listing URLs retained per selected stop | Public listings; live availability unobserved |
| Hourly 2025 temperature, rain, wind at each origin, midpoint and destination | Frozen [Open-Meteo historical reanalysis](https://open-meteo.com/en/docs/historical-weather-api) in `data/multi-corridors-weather-2025-v1.json.gz`, with request URLs and response hashes | Public model-assisted historical weather, not road conditions |
| Driving time and energy outcomes | Explicit simulator in `multi_data.py`, anchored to provider road estimates and weather | Synthetic labels |
| Charger wait, price and best-route utility | Explicit simulator in `data.py`; no historical station queues or complete tariff time series are available here | Synthetic labels |

The compressed `reports/deep-routes-multi-v1/<corridor>-synthetic.npz` files
preserve the training and evaluation arrays. `report.json` records input
hashes and all test metrics. No completed Indian trips were used to fit or
validate this release. The planned 20-trip pilot was cancelled.

For ordinary planner routes outside the supported deep corridors, the web app
now requests deterministic synthetic queue and tariff scenarios when no live
wait or valid posted quote is available. These are presentation estimates, not
model predictions or measured charger outcomes. The wait uses arrival hour,
listed plug count and a stable station variation, bounded to 0–45 minutes.
The fallback tariff uses listed charger power and a peak-hour increment.
The API labels each field `simulated`; a valid posted quote is preferred.

## Validation and model choice

Split by whole corridor: five train, Bengaluru → Mangaluru validation,
Chennai → Coimbatore final test. The training samples use January–August
2025 weather, validation September–October, and test November–December.
The final test corridor's road graph and station path were not seen in
training or model selection. Each reported corridor has its own frozen graph.

| Unseen Chennai → Coimbatore, 240 synthetic scenarios | Deep model | Simple comparison |
| --- | ---: | ---: |
| Road-leg driving-time average absolute error | GNN: **5.06 min** | Provider ETA: 6.75 min |
| Road-leg energy average absolute error | GNN: **0.58 kWh** | Nominal 150 Wh/km: 1.14 kWh |
| Correct best plan among six | LSTM: **92.92%** | Transparent expected-utility rule: **92.92%** |
| Mean normalized utility regret | LSTM: 0.00137 | Expected-utility rule: 0.00137 |
| Correct best plan among six | GRU: 51.25% | — |

The LSTM was selected using validation route regret: 0.00233 versus the
GRU's 0.00637. Its validation top-choice accuracy was 96.5% versus 93.5%.
The earlier one-corridor release selected a GRU; that decision belongs to
the earlier, different dataset. On the new unseen corridor, the LSTM and
simple expected-utility rule tied. The route labels come from a utility
formula based on expected time, wait and cost, so a direct implementation of
that formula is strong. More network complexity did not prove superior route
selection; it still met the baseline in this synthetic evaluation. The GRU
generalized worse to the held-out path mix, selecting a path that was common
in training more often than the test oracle did.

These percentages are **simulation accuracy**, not measured real-trip
accuracy or a safety guarantee. The GNN's battery use is guarded by a
conservative energy floor and reserve check at inference, but no real
underestimation rate has been measured.

## Reproduce and serving scope

```sh
python3 -m scripts.fetch_multi_corridors
python3 -m services.ai.deep_routes.multi_train --epochs 60
python3 -m pytest -q services/ai/tests/test_deep_routes.py
```

The fetch command refreshes public inputs and invalidates the old model
release hashes. Re-train before serving refreshed inputs. The normal app
serves the frozen files and weights without downloading training data.
Docker Compose's routing image includes CPU PyTorch; the image still needs a
Docker build check on a machine with Docker running. The live UI flow and
Python tests were checked locally.
