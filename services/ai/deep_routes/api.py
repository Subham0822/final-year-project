"""Validated input and local serving for the frozen-corridor research model."""

from pathlib import Path

from pydantic import BaseModel, Field, model_validator

DEFAULT_ARTIFACTS = Path(__file__).resolve().parents[3] / "reports/deep-routes-v1"


class ResearchRouteInput(BaseModel, extra="forbid"):
    hour: int = Field(ge=0, le=23)
    rain: bool = False
    ambientC: float = Field(default=30, ge=-10, le=55, allow_inf_nan=False)
    windKmh: float = Field(default=10, ge=0, le=120, allow_inf_nan=False)
    startingSoc: float = Field(default=80, ge=0, le=100, allow_inf_nan=False)
    timeWeight: float = Field(default=0.5, ge=0, allow_inf_nan=False)
    waitWeight: float = Field(default=0.2, ge=0, allow_inf_nan=False)
    costWeight: float = Field(default=0.3, ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def require_preference(self):
        if self.timeWeight + self.waitWeight + self.costWeight <= 0:
            raise ValueError("At least one preference must be positive")
        return self


def run_research(payload: ResearchRouteInput, directory: Path = DEFAULT_ARTIFACTS):
    from .infer import recommend

    result = recommend(directory, hour=payload.hour, rain=payload.rain,
                       ambient_c=payload.ambientC, wind_kmh=payload.windKmh,
                       starting_soc=payload.startingSoc, time_weight=payload.timeWeight,
                       wait_weight=payload.waitWeight, cost_weight=payload.costWeight)
    result["scope"] = "frozen_bengaluru_bhubaneswar_research"
    return result
