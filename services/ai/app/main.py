from __future__ import annotations

from datetime import datetime

from fastapi import Depends, FastAPI, HTTPException, Query

from .engine import nearby_stations, recommend_route, station_forecast
from .ml_models import synthetic_demo_enabled
from .models import TripRequest

app = FastAPI(
    title="VoltPath Synthetic AI Demo",
    description="Legacy demonstration using simulated charging availability and price labels.",
    version="0.1.0",
)


def require_synthetic_demo():
    if not synthetic_demo_enabled():
        raise HTTPException(status_code=503, detail="Synthetic station demo is disabled")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok" if synthetic_demo_enabled() else "disabled", "scope": "synthetic_demo"}


@app.post("/route/recommend", dependencies=[Depends(require_synthetic_demo)])
def route_recommend(payload: TripRequest):
    return recommend_route(payload)


@app.get("/stations/nearby", dependencies=[Depends(require_synthetic_demo)])
def stations_nearby(
    lat: float = Query(...),
    lng: float = Query(...),
    radius_km: float = Query(300, alias="radiusKm"),
):
    return nearby_stations(lat, lng, radius_km)


@app.get("/forecast/station/{station_id}", dependencies=[Depends(require_synthetic_demo)])
def forecast_for_station(
    station_id: str,
    departure_time: datetime = Query(..., alias="departureTime"),
    offset_minutes: float = Query(0, alias="offsetMinutes"),
):
    result = station_forecast(station_id, departure_time, offset_minutes)
    if not result:
        raise HTTPException(status_code=404, detail="Station not found")
    return result
