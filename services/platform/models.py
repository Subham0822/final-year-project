from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class Coordinates(BaseModel):
    lat: float
    lng: float
    label: str | None = None


class VehicleInput(BaseModel):
    batteryCapacityKwh: float = Field(gt=0)
    efficiencyKmPerKwh: float = Field(gt=0)
    maxChargingPowerKw: float = Field(gt=0)
    connectorType: str


class OptimizationPreferences(BaseModel):
    time: float = Field(default=32, ge=0)
    cost: float = Field(default=24, ge=0)
    batteryUsage: float = Field(default=24, ge=0)
    waitTime: float = Field(default=20, ge=0)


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
    simulationScenario: Literal["baseline", "peak_traffic", "high_station_demand", "price_surge"] = "baseline"
    liveContext: LiveContext | None = None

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
    departureTime: str
    items: list[ForecastBatchItem]


class ServiceHealth(BaseModel):
    service: str
    status: Literal["ok", "degraded"]
    cache: str | None = None
    dependencies: dict[str, Any] | None = None
