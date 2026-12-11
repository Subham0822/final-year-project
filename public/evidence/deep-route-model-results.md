# VoltPath current model results

These are frozen, held-out **synthetic scenario** results, not measured trip accuracy.
For full methods and source links, see `docs/multi-corridor-deep-routing-2026-12-10.md` in the project.

## Seven-city-pair release: GNN + LSTM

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
assumptions and labeled **simulated**. A valid posted charger quote takes
priority over a synthetic price. No completed-trip validation is available.
