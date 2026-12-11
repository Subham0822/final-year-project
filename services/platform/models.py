from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal, Mapping, Protocol

from pydantic import BaseModel, Field, StrictBool, field_validator, model_validator


class Coordinates(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    label: str | None = None


class Estimate(BaseModel):
    value: float | None = Field(allow_inf_nan=False)
    low: float | None = Field(default=None, allow_inf_nan=False)
    high: float | None = Field(default=None, allow_inf_nan=False)
    source: str
    as_of: datetime | None = None

    @classmethod
    def unknown(cls) -> "Estimate":
        return cls(value=None, source="unknown")

    @classmethod
    def known(cls, value: float, source: str, *, low: float | None = None,
              high: float | None = None) -> "Estimate":
        return cls(value=value, low=low, high=high, source=source, as_of=datetime.now(UTC))

    @model_validator(mode="after")
    def check_bounds(self) -> "Estimate":
        if self.value is None:
            if self.low is not None or self.high is not None:
                raise ValueError("Unknown estimates cannot have bounds")
        elif self.low is not None or self.high is not None:
            if self.low is None or self.high is None or not self.low <= self.value <= self.high:
                raise ValueError("Estimate bounds must contain the value")
        return self

    def conservative_bound(self) -> float | None:
        return self.high


class EstimatePredictor(Protocol):
    """Shared contract for energy and drive-time predictors."""

    def predict(self, features: Mapping[str, Any]) -> Estimate: ...


class VehicleInput(BaseModel):
    batteryCapacityKwh: float = Field(gt=0, allow_inf_nan=False)
    efficiencyKmPerKwh: float = Field(gt=0, allow_inf_nan=False)
    maxChargingPowerKw: float = Field(gt=0, allow_inf_nan=False)
    connectorType: str = Field(pattern=r"\S")
    k_energy: float = Field(default=1.0, gt=0, allow_inf_nan=False)


class OptimizationPreferences(BaseModel):
    time: float = Field(default=32, ge=0, allow_inf_nan=False)
    cost: float = Field(default=24, ge=0, allow_inf_nan=False)
    batteryUsage: float = Field(default=24, ge=0, allow_inf_nan=False)
    waitTime: float = Field(default=20, ge=0, allow_inf_nan=False)


class LiveContext(BaseModel):
    refreshToken: str | None = None


class SimulationInferenceInput(BaseModel, extra="forbid"):
    vehicleId: Literal["tata-nexon-ev-45-india"]
    rain: StrictBool
    ambientC: float = Field(ge=21, le=40, allow_inf_nan=False)
    payloadKg: float = Field(ge=70, le=330, allow_inf_nan=False)
    hvacKw: float = Field(ge=0.2, le=2.12, allow_inf_nan=False)


class TripRequest(BaseModel):
    origin: Coordinates
    destination: Coordinates
    departureTime: str
    startingSoc: float = Field(ge=0, le=100)
    reserveSoc: float = Field(ge=0, le=100)
    safetyBufferSoc: float | None = Field(default=None, ge=0, le=100)
    simulateAcUsage: bool | None = None
    energySpread: float = Field(default=0.10, ge=0, le=1, allow_inf_nan=False)
    vehicle: VehicleInput
    mode: Literal["balanced", "fastest", "cheapest"] = "balanced"
    preferences: OptimizationPreferences | None = None
    planningMode: Literal["normal", "demo"] = "normal"
    assumedWaitMinutesPerStop: float | None = Field(default=None, ge=0, le=1440, allow_inf_nan=False)
    assumedPriceInrPerKwh: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    syntheticWaitPrice: bool = False
    simulationScenario: Literal["baseline", "peak_traffic", "high_station_demand", "price_surge"] = "baseline"
    simulationInference: SimulationInferenceInput | None = None
    liveContext: LiveContext | None = None

    @model_validator(mode="after")
    def check_simulation_scope(self) -> "TripRequest":
        if self.planningMode != "demo" and self.simulationScenario != "baseline":
            raise ValueError("simulationScenario requires planningMode=demo")
        if self.simulationInference is not None:
            if self.planningMode != "demo" or self.simulationScenario != "baseline":
                raise ValueError("simulationInference requires baseline demo planning")
            if self.simulateAcUsage is True:
                raise ValueError("simulationInference uses its own explicit HVAC assumption")
            departure = datetime.fromisoformat(self.departureTime.replace("Z", "+00:00"))
            if departure.utcoffset() is None:
                raise ValueError("simulationInference requires a departure time with a timezone")
            if not 2 <= departure.year <= 9998:
                raise ValueError("simulationInference departure time is outside the supported date range")
        return self

    @field_validator("departureTime")
    @classmethod
    def valid_departure(cls, value: str) -> str:
        if "T" not in value and " " not in value:
            raise ValueError("departureTime requires date and time")
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return value

    @model_validator(mode='after')
    def check_starting_soc_greater_than_reserve(self) -> 'TripRequest':
        if self.startingSoc <= self.reserveSoc:
            raise ValueError('startingSoc must be strictly greater than reserveSoc')
        return self

    @model_validator(mode='after')
    def check_origin_and_destination_not_same(self) -> 'TripRequest':
        # Tolerance for floating point comparison (about 10 meters)
        tolerance = 0.0001
        if abs(self.origin.lat - self.destination.lat) < tolerance and abs(self.origin.lng - self.destination.lng) < tolerance:
            raise ValueError('origin and destination must not be the same location')
        return self


class ForecastBatchItem(BaseModel):
    stationId: str
    offsetMinutes: float = 0


class ForecastBatchRequest(BaseModel):
    demo: bool = False
    departureTime: str
    items: list[ForecastBatchItem]


class ServiceHealth(BaseModel):
    service: str
    status: Literal["ok", "degraded"]
    cache: str | None = None
    dependencies: dict[str, Any] | None = None
