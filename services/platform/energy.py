"""Energy assumptions shared by deterministic and modeled route planning."""

from .models import Estimate, TripRequest

# Allow for floating-point arithmetic at an exact reserve boundary.
SOC_EPSILON = 1e-9


def physics_energy(request: TripRequest, distance_km: float, hvac_kwh: float = 0) -> float:
    return request.vehicle.k_energy * (distance_km / request.vehicle.efficiencyKmPerKwh + hvac_kwh)


def energy_estimate(request: TripRequest, physics_kwh: float, model_kwh: float | None = None,
                    *, source: str | None = None, calibration_relative_error: float | None = None) -> Estimate:
    value = physics_kwh if model_kwh is None else max(physics_kwh, model_kwh)
    spread = max(0.10, request.energySpread)
    if calibration_relative_error is not None:
        # Synthetic calibration cannot justify relaxing the existing 10% margin.
        spread = max(spread, 0.10, calibration_relative_error)
    return Estimate.known(
        value, source or ("physics" if model_kwh is None else "model_and_physics"),
        low=max(physics_kwh, value * (1 - spread)) if calibration_relative_error is not None else value * (1 - spread),
        high=value * (1 + spread),
    )


def required_soc(request: TripRequest, energy: Estimate) -> float:
    high = energy.conservative_bound()
    if high is None:
        raise ValueError("Battery feasibility requires an upper energy bound")
    return 100 * high / request.vehicle.batteryCapacityKwh
