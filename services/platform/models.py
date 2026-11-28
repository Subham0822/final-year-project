from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class Coordinates(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    label: str | None = None


class VehicleInput(BaseModel):
    batteryCapacityKwh: float = Field(gt=0, allow_inf_nan=False)
    efficiencyKmPerKwh: float = Field(gt=0, allow_inf_nan=False)
    maxChargingPowerKw: float = Field(gt=0, allow_inf_nan=False)
    connectorType: str = Field(pattern=r"\S")


class OptimizationPreferences(BaseModel):
    time: float = Field(default=32, ge=0, allow_inf_nan=False)
    cost: float = Field(default=24, ge=0, allow_inf_nan=False)
    batteryUsage: float = Field(default=24, ge=0, allow_inf_nan=False)
    waitTime: float = Field(default=20, ge=0, allow_inf_nan=False)


class LiveContext(BaseModel):
    refreshToken: str | None = None


class TripRequest(BaseModel):
    origin: Coordinates
    destination: Coordinates
    departureTime: str
    startingSoc: float = Field(ge=0, le=100)
    reserveSoc: float = Field(ge=0, le=100)
    safetyBufferSoc: float | None = Field(default=None, ge=0, le=100)
    simulateAcUsage: bool | None = None
    vehicle: VehicleInput
    mode: Literal["balanced", "fastest", "cheapest"] = "balanced"
    preferences: OptimizationPreferences | None = None
    planningMode: Literal["normal", "demo"] = "normal"
    assumedWaitMinutesPerStop: float | None = Field(default=None, ge=0, le=1440, allow_inf_nan=False)
    assumedPriceInrPerKwh: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    simulationScenario: Literal["baseline", "peak_traffic", "high_station_demand", "price_surge"] = "baseline"
    liveContext: LiveContext | None = None

    @model_validator(mode="after")
    def check_simulation_scope(self) -> "TripRequest":
        if self.planningMode != "demo" and self.simulationScenario != "baseline":
            raise ValueError("simulationScenario requires planningMode=demo")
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
