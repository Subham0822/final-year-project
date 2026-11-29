# Simulated VoltPath model comparison

All outcomes below are **simulated**. No measured trip was scored.

Fixed synthetic holdout: 3000 rows, seed 20261135; reserve 15%.

Seeds 20261133 and 20261134 exposed interval implementation and calibration errors; both original reports are retained separately. Model weights were not tuned to either holdout.

| Simulated model | Energy MAE (kWh) | Drive MAE (min) | Energy interval coverage | Mean width (kWh) | Reserve misses / predicted feasible | Fallbacks |
|---|---:|---:|---:|---:|---:|---:|
| physics | 2.859 | 12.440 | 47.8% | 3.878 | 17 / 2409 | 0 |
| regional_ridge | 1.431 | 6.898 | 75.1% | 4.329 | 0 / 2384 | 0 |
| hybrid_residual | 1.499 | 6.898 | 90.0% | 6.203 | 0 / 2369 | 0 |

The hybrid uses regional ridge drive time. The point estimate keeps a planning physics floor and every upper bound keeps at least a 10% margin. The physics floor is not used as a statistical lower bound.
The holdout changes no production model or calibration setting.

## Simulated group coverage

| vehicleAssumption | Simulated rows | Hybrid energy MAE (kWh) | Hybrid interval coverage |
|---|---:|---:|---:|
| nominal_3_to_5_km_per_kwh | 1609 | 2.000 | 88.4% |
| nominal_5_to_12_km_per_kwh | 1391 | 0.920 | 91.7% |

| roadDistance | Simulated rows | Hybrid energy MAE (kWh) | Hybrid interval coverage |
|---|---:|---:|---:|
| road_50_to_200_km | 451 | 2.040 | 86.0% |
| road_over_200_km | 416 | 7.767 | 92.8% |
| road_under_50_km | 2133 | 0.163 | 90.2% |

**Limit:** These simulated results do not establish Indian road accuracy or coverage. Measured evaluation requires consented `measured_trips` rows matched to frozen pre-departure plans and the precommitted study split.
