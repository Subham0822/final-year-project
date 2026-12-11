"""Validated input and local serving for the frozen-corridor research model."""

from pathlib import Path
from datetime import datetime, timedelta, timezone
import json
from urllib.parse import urlencode
from urllib.request import urlopen

from pydantic import BaseModel, Field, model_validator

DEFAULT_ARTIFACTS = Path(__file__).resolve().parents[3] / "reports/deep-routes-v1"
INDIA_TIME = timezone(timedelta(hours=5, minutes=30))
WEATHER_POINTS = ((12.9716, 77.5946), (20.179, 85.103), (20.2961, 85.8245))


class ResearchRouteInput(BaseModel, extra="forbid"):
    corridorId: str | None = None
    hour: int = Field(ge=0, le=23)
    weekend: bool = False
    rain: bool = False
    ambientC: float = Field(default=30, ge=-10, le=55, allow_inf_nan=False)
    windKmh: float = Field(default=10, ge=0, le=120, allow_inf_nan=False)
    startingSoc: float = Field(default=80, ge=65, le=100, allow_inf_nan=False)
    timeWeight: float = Field(default=0.5, ge=0, allow_inf_nan=False)
    waitWeight: float = Field(default=0.2, ge=0, allow_inf_nan=False)
    costWeight: float = Field(default=0.3, ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def require_preference(self):
        if self.timeWeight + self.waitWeight + self.costWeight <= 0:
            raise ValueError("At least one preference must be positive")
        return self


def run_research(payload: ResearchRouteInput, directory: Path = DEFAULT_ARTIFACTS):
    if payload.corridorId is None:
        raise ValueError("Choose a supported trip in Trip Planner before running the deep route model")
    if payload.corridorId != "bengaluru-bhubaneswar":
        from .multi_infer import recommend as recommend_multi

        return recommend_multi(payload.corridorId, hour=payload.hour, weekend=payload.weekend,
                               rain=payload.rain, ambient_c=payload.ambientC,
                               wind_kmh=payload.windKmh, starting_soc=payload.startingSoc,
                               time_weight=payload.timeWeight, wait_weight=payload.waitWeight,
                               cost_weight=payload.costWeight)
    from .infer import recommend

    result = recommend(directory, hour=payload.hour, rain=payload.rain,
                       ambient_c=payload.ambientC, wind_kmh=payload.windKmh,
                       starting_soc=payload.startingSoc, time_weight=payload.timeWeight,
                       wait_weight=payload.waitWeight, cost_weight=payload.costWeight)
    result["scope"] = "frozen_bengaluru_bhubaneswar_research"
    return result


def forecast_weather(departure_time: str, *, corridor_id: str | None = None, urlopen_fn=urlopen, now=None):
    """Fetch departure-hour weather at three fixed corridor points."""
    when = datetime.fromisoformat(departure_time.replace("Z", "+00:00"))
    if when.tzinfo is None:
        raise ValueError("Departure time requires a timezone")
    when = when.astimezone(INDIA_TIME)
    current = (now or datetime.now(INDIA_TIME)).astimezone(INDIA_TIME)
    if not current - timedelta(hours=1) <= when <= current + timedelta(days=15):
        raise ValueError("Departure is outside the 15-day weather forecast window")
    if corridor_id is None:
        raise ValueError("Choose a supported trip in Trip Planner before requesting route weather")
    points = WEATHER_POINTS
    if corridor_id != "bengaluru-bhubaneswar":
        roads = json.loads((Path(__file__).resolve().parents[3] / "data/multi-corridors-osrm-v1.json").read_text())["corridors"]
        if corridor_id not in roads:
            raise ValueError("Unsupported deep route corridor")
        origin, destination = roads[corridor_id]["origin"], roads[corridor_id]["destination"]
        points = ((origin["lat"], origin["lng"]),
                  ((origin["lat"] + destination["lat"]) / 2, (origin["lng"] + destination["lng"]) / 2),
                  (destination["lat"], destination["lng"]))
    query = urlencode({
        "latitude": ",".join(str(point[0]) for point in points),
        "longitude": ",".join(str(point[1]) for point in points),
        "hourly": "temperature_2m,rain,wind_speed_10m",
        "timezone": "Asia/Kolkata", "forecast_days": 16,
    })
    with urlopen_fn(f"https://api.open-meteo.com/v1/forecast?{query}", timeout=5) as response:
        payload = json.load(response)
    if not isinstance(payload, list) or len(payload) != len(points):
        raise ValueError("Weather forecast did not cover the corridor")
    hour = when.replace(minute=0, second=0, microsecond=0).strftime("%Y-%m-%dT%H:00")
    readings = []
    for point in payload:
        hourly = point["hourly"]
        index = hourly["time"].index(hour)
        row = tuple(hourly[name][index] for name in ("temperature_2m", "rain", "wind_speed_10m"))
        if any(value is None or not isinstance(value, (int, float)) for value in row):
            raise ValueError("Weather forecast has missing values")
        readings.append(row)
    return {"hour": when.hour, "weekend": when.weekday() >= 5,
            "rain": any(row[1] > 0.1 for row in readings),
            "ambientC": round(sum(row[0] for row in readings) / len(readings), 1),
            "windKmh": round(sum(row[2] for row in readings) / len(readings), 1),
            "source": "Open-Meteo forecast", "forecastHour": hour}
