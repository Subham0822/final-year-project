# Simulated VoltPath model comparison

All outcomes below are **simulated**. No measured trip was scored.

Fixed synthetic holdout: 3000 rows, seed 20261133; reserve 15%.

| Simulated model | Energy MAE (kWh) | Drive MAE (min) | Energy interval coverage | Mean width (kWh) | Reserve misses / predicted feasible | Fallbacks |
|---|---:|---:|---:|---:|---:|---:|
| physics | 2.740 | 10.806 | 19.0% | 1.967 | 19 / 2363 | 0 |
| regional_ridge | 1.362 | 6.809 | 48.4% | 3.402 | 1 / 2337 | 0 |
| hybrid_residual | 1.460 | 6.809 | 49.0% | 3.773 | 2 / 2336 | 0 |

The hybrid uses regional ridge drive time. Every energy interval keeps a physics floor and at least a 10% upper margin.
The holdout changes no production model or calibration setting.

## Simulated group coverage

| vehicleAssumption | Simulated rows | Hybrid energy MAE (kWh) | Hybrid interval coverage |
|---|---:|---:|---:|
| nominal_3_to_5_km_per_kwh | 1606 | 1.816 | 48.2% |
| nominal_5_to_12_km_per_kwh | 1394 | 1.050 | 49.9% |

| roadDistance | Simulated rows | Hybrid energy MAE (kWh) | Hybrid interval coverage |
|---|---:|---:|---:|
| road_50_to_200_km | 437 | 1.979 | 49.0% |
| road_over_200_km | 427 | 7.436 | 58.8% |
| road_under_50_km | 2136 | 0.160 | 47.0% |

**Limit:** These simulated results do not establish Indian road accuracy or coverage. Measured evaluation requires consented `measured_trips` rows matched to frozen pre-departure plans and the precommitted study split.
