"""Common Estimate-producing adapters for the regional drive models."""

from typing import Any, Mapping

from services.ai.simulation.hybrid_energy import load as load_hybrid

from .energy import energy_estimate
from .models import Estimate, TripRequest


class DriveTimePredictor:
    def __init__(self, inference):
        self.inference = inference

    def predict(self, features: Mapping[str, Any]) -> Estimate:
        row = dict(features)
        minutes = self.inference.predict(
            "drive_minutes", row, low=row["distance_km"] / 115 * 60, high=1440,
        )
        return Estimate.known(minutes, "ridge_simulated")


class EnergyPredictor:
    def __init__(self, inference, request: TripRequest):
        self.inference = inference
        self.request = request
        self.hybrid = None
        self.last_raw_energy_kwh = None
        # The residual release was calibrated on simulated scenarios. Keep the
        # established regional ridge on normal routes until measured validation.
        if inference.regional and request.planningMode == "demo":
            try:
                self.hybrid = load_hybrid()
            except (OSError, ValueError, ImportError, EOFError, TypeError):
                # The authenticated regional ridge bundle remains the fallback.
                pass

    def predict(self, features: Mapping[str, Any]) -> Estimate:
        row = dict(features)
        floor = row.pop("physics_floor_kwh")
        if self.hybrid is not None:
            try:
                point = self.hybrid.predict(row)
            except (ValueError, OverflowError):
                self.last_raw_energy_kwh = None
                return energy_estimate(
                    self.request, floor, source="physics_fallback",
                    calibration_relative_error=0.10,
                )
            else:
                self.last_raw_energy_kwh = point
                return energy_estimate(
                    self.request, floor, point, source="hybrid_simulated",
                    calibration_relative_error=self.hybrid.card["calibrationRelativeError90"],
                )
        ridge = self.inference.predict("required_pack_kwh", row, low=0.000001, high=500)
        self.last_raw_energy_kwh = ridge
        return energy_estimate(self.request, floor, ridge, source="ridge_simulated")
