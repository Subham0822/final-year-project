# Simulated VoltPath model comparison

All outcomes below are **simulated**. No measured trip was scored.

Fixed synthetic holdout: 3000 rows, seed 20261134; reserve 15%.

Seed 20261133 exposed a lower-bound implementation error; its original report is retained separately. No model weights or calibration were changed after that audit.

| Simulated model | Energy MAE (kWh) | Drive MAE (min) | Energy interval coverage | Mean width (kWh) | Reserve misses / predicted feasible | Fallbacks |
|---|---:|---:|---:|---:|---:|---:|
| physics | 2.651 | 11.437 | 51.0% | 3.923 | 14 / 2408 | 0 |
| regional_ridge | 1.355 | 6.769 | 77.2% | 4.324 | 1 / 2386 | 0 |
| hybrid_residual | 1.405 | 6.769 | 79.1% | 4.757 | 1 / 2385 | 0 |

The hybrid uses regional ridge drive time. The point estimate keeps a planning physics floor and every upper bound keeps at least a 10% margin. The physics floor is not used as a statistical lower bound.
The holdout changes no production model or calibration setting.

## Simulated group coverage

| vehicleAssumption | Simulated rows | Hybrid energy MAE (kWh) | Hybrid interval coverage |
|---|---:|---:|---:|
| nominal_3_to_5_km_per_kwh | 1586 | 1.742 | 76.9% |
| nominal_5_to_12_km_per_kwh | 1414 | 1.026 | 81.5% |

| roadDistance | Simulated rows | Hybrid energy MAE (kWh) | Hybrid interval coverage |
|---|---:|---:|---:|
| road_50_to_200_km | 459 | 1.989 | 78.2% |
| road_over_200_km | 403 | 7.416 | 80.1% |
| road_under_50_km | 2138 | 0.146 | 79.0% |

**Limit:** These simulated results do not establish Indian road accuracy or coverage. Measured evaluation requires consented `measured_trips` rows matched to frozen pre-departure plans and the precommitted study split.
