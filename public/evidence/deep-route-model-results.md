# VoltPath current model results

These are held-out **synthetic scenario** results, not measured trip accuracy.
The normal Trip Planner now accepts road candidates for arbitrary entered pairs and requires GNN outcomes plus LSTM selection. That serving capability has been checked on several pairs, but predictive accuracy outside the one held-out test corridor has not been established.
For methods and source links, see `docs/multi-corridor-deep-routing-2026-12-10.md` and `services/ai/deep_routes/RUNTIME.md` in the project.

## Callable runtime evaluation: GNN + LSTM

A fresh evaluation of the same trained weights on 240 held-out, simulated Chennai → Coimbatore scenarios found **95.42%** LSTM best-plan matches. The simple scoring baseline also achieved **95.42%**; this test establishes no LSTM advantage. The GNN's road-leg mean absolute error was **5.09 minutes** and **0.58 kWh**, compared with **7.29 minutes** for raw map-provider time and **1.13 kWh** for a fixed energy rate. The exact output is `reports/deep-routes-multi-v1/runtime-evaluation.json`. It covers one corridor and a generic vehicle, with no completed-trip labels.

## Original seven-city-pair research evaluation: GNN + LSTM

The Chennai → Coimbatore corridor was left out of training and model choice.
It was evaluated on 240 simulated trip scenarios. The LSTM selected the
simulator's best feasible plan in **92.92%** of them. A simple expected-utility
rule also scored **92.92%**; the GRU scored **51.25%**.

On road legs in that same corridor, the GNN's mean absolute error was
**5.06 minutes** for driving time and **0.58 kWh** for driving energy.
Provider ETA error was **6.75 minutes** and a fixed-rate energy estimate's
error was **1.14 kWh**. Lower error is better. A single accuracy percentage
is not meaningful for these continuous predictions.

## Older Bengaluru → Bhubaneswar release: GNN + GRU

On its separate 240-scenario synthetic test, the GRU matched the simulated
best plan **75.83%** of the time. Its dataset and test differ from the newer
release and must not be pooled with the newer figures.

## What is real and what is synthetic

Road geometry, provider distance and ETA came from OSRM responses. Charger
locations and listed power came from public charger listings. Historical
weather came from Open-Meteo. Driving outcomes, queue waits, missing prices
and best-plan training labels were simulated. Missing wait and price values
in ordinary route planning are now filled by explicit deterministic scenario
assumptions and labeled **planner assumption**. A valid posted charger quote takes
priority over a synthetic price. No completed-trip validation is available.
