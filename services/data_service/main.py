from __future__ import annotations

from datetime import UTC, datetime

from fastapi import FastAPI, Query

from services.platform.models import ServiceHealth
from services.platform.repository import get_dataset_metadata, get_station, list_stations, nearby_stations, station_listing
from services.platform.station_observations import station_observations

app = FastAPI(
    title="VoltPath Data Service",
    description="Station catalog and geo lookup service for VoltPath.",
    version="1.0.0",
)


@app.get("/health")
def health() -> ServiceHealth:
    return ServiceHealth(service="data-service", status="ok")


@app.get("/stations/metadata")
def dataset_metadata() -> dict[str, object]:
    return {"metadata": get_dataset_metadata()}


@app.get("/stations")
def stations(connector_type: str | None = Query(default=None, alias="connectorType")) -> dict[str, object]:
    return {"stations": [station_listing(station) for station in list_stations(connector_type)]}


@app.get("/stations/nearby")
def stations_nearby_endpoint(
    lat: float = Query(...),
    lng: float = Query(...),
    radius_km: float = Query(300, alias="radiusKm"),
    connector_type: str | None = Query(default=None, alias="connectorType"),
) -> dict[str, object]:
    return nearby_stations(lat, lng, radius_km, connector_type)


@app.get("/stations/network")
def stations_network_summary(
    lat: float = Query(...),
    lng: float = Query(...),
    radius_km: float = Query(250, alias="radiusKm"),
    connector_type: str = Query("CCS2", alias="connectorType"),
) -> dict[str, object]:
    stations = nearby_stations(lat, lng, radius_km, connector_type)["stations"]
    meta = get_dataset_metadata()
    return {
        "count": len(stations),
        "live": meta.get("isRealtime", False),
        "isSynthetic": meta.get("isSynthetic") is True,
        "provider": meta.get("provider", "Open Charge Map"),
        "connectorType": connector_type,
        "datasetVersion": meta.get("datasetVersion", "1.0.0"),
        "fetchedAt": datetime.now(UTC).isoformat(),
    }


@app.get("/stations/{station_id}")
def station_by_id(station_id: str) -> dict[str, object]:
    station = get_station(station_id)
    if station is None:
        return {"station": None}
    return {
        "station": station_listing(station.to_dict()),
        "observations": station_observations(station.id, synthetic=station.dataSource == "synthetic"),
        "planningPriceBasis": station.planning_price_basis,
    }

