from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from .domain import road_distance_km


@dataclass(frozen=True)
class Station:
    id: str
    name: str
    operator: str
    city: str
    state: str
    coordinates: dict[str, float]
    chargerType: str
    connectorType: str
    connectorTypes: list[str] | None = None
    maxPowerKw: float = 0
    totalPorts: int = 0
    basePricePerKwh: float = 0
    busyFactor: float = 0
    priceSensitivity: float = 1
    demandProfile: str = "commuter_corridor"
    areaType: str = "urban"
    reliabilityScore: float = 0.8
    amenityScore: float = 0.7
    liveStatus: str | None = None
    liveStatusTypeId: int | None = None
    statusUpdatedAt: str | None = None
    isOperational: bool | None = None
    dataSource: str | None = None
    address: str | None = None
    sourceUsageCost: str | None = None
    sourcePricePerKwh: float | None = None
    priceSource: str = "estimated"
    fieldProvenance: dict[str, str] | None = None
    sourceIds: list[str] | None = None
    sourceUrl: str | None = None
    sourceDataProviderId: int | None = None
    sourceAccessTypeId: int | None = None
    sourceVerifiedAt: str | None = None
    sourcePowerKw: float | None = None
    sourcePortCount: int | None = None
    sourceBilling: dict[str, Any] | None = None
    postedTariffs: list[dict[str, Any]] | None = None
    equipment: list[dict[str, Any]] | None = None
    stationType: str | None = None
    catalogStatus: str | None = None
    listingEvidence: list[dict[str, Any]] | None = None

    verified_at: str | None = None
    sourceAliases: list[dict[str, Any]] | None = None

    @property
    def planning_price_basis(self) -> str:
        if self.dataSource == "synthetic":
            return "synthetic"
        if self.sourcePricePerKwh is not None or self.priceSource == "source":
            return "historical_source"
        return "estimate"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def station_listing(station: dict[str, Any]) -> dict[str, Any]:
    """Separate dated listing fields from transient or simulated conditions."""
    fields = (
        "id", "name", "operator", "city", "state", "coordinates", "address", "chargerType",
        "connectorType", "connectorTypes", "sourcePowerKw", "sourcePortCount", "sourceUrl",
        "sourceIds", "sourceAliases", "sourceDataProviderId", "sourceAccessTypeId", "sourceVerifiedAt",
        "verified_at", "equipment", "dataSource", "fieldProvenance", "listingEvidence", "catalogStatus",
        "sourceBilling", "sourceUsageCost", "sourcePricePerKwh", "stationType",
    )
    return {
        **{key: station.get(key) for key in fields},
        "historicalStatus": station.get("liveStatus"),
        "historicalStatusTypeId": station.get("liveStatusTypeId"),
        "historicalStatusUpdatedAt": station.get("statusUpdatedAt"),
        "historicalOperational": station.get("isOperational"),
        "availabilityState": "unknown",
        "availablePorts": None,
    }


def _station_file() -> Path:
    data_dir = Path(__file__).resolve().parents[2] / "data"
    default_path = data_dir / "stations.india.json"
    custom_path = os.getenv("STATION_DATASET_PATH")
    if not custom_path:
        return default_path
    path = Path(custom_path).resolve()
    if not path.exists() and path == data_dir / "stations.ocm.india.json":
        return default_path
    return path


@lru_cache(maxsize=1)
def load_dataset_payload() -> dict[str, Any]:
    file_path = _station_file()
    content = file_path.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    raw = json.loads(content)
    demo_enabled = os.getenv("VOLTPATH_ENABLE_STATION_DEMO") == "1"
    if isinstance(raw, list):
        if not demo_enabled:
            raise ValueError("Unversioned station fixtures require VOLTPATH_ENABLE_STATION_DEMO=1")
        raw = {"metadata": {"isSynthetic": True, "datasetVersion": "synthetic-fixture-v1", "provider": "Synthetic station fixture"}, "stations": raw}
    if (not isinstance(raw, dict) or not isinstance(raw.get("metadata"), dict)
            or not isinstance(raw.get("stations"), list)
            or any(not isinstance(row, dict) for row in raw["stations"])):
        raise ValueError("Station catalogs require metadata and a station record list")
    metadata = raw["metadata"]
    stations = raw["stations"]
    synthetic = metadata.get("isSynthetic") is True
    if synthetic:
        if not demo_enabled:
            raise ValueError("Synthetic station catalogs require VOLTPATH_ENABLE_STATION_DEMO=1")
    else:
        bundled_catalog = Path(__file__).resolve().parents[2] / "data" / "stations.india.json"
        if file_path != bundled_catalog and digest != os.getenv("STATION_DATASET_APPROVED_SHA256"):
            raise ValueError("A custom normal station catalog requires its reviewed SHA-256")
        if (not metadata.get("datasetVersion") or not metadata.get("sourceRevision")
                or metadata.get("isRealtime") is not False
                or any(row.get("dataSource") not in {"openchargemap", "public_station_listing"}
                       or not row.get("sourceIds") or not row.get("sourceUrl") for row in stations)):
            raise ValueError("Normal station catalogs require versioned listing provenance")
    return {**raw, "metadata": {**metadata, "catalogSha256": digest, "isSynthetic": synthetic,
                                "origin": "synthetic" if synthetic else "public",
                                "isRealtime": False}}


def get_dataset_metadata() -> dict[str, Any]:
    return load_dataset_payload().get("metadata", {})


@lru_cache(maxsize=1)
def load_stations() -> tuple[Station, ...]:
    payload = load_dataset_payload()
    items = payload.get("stations", [])
    is_synthetic = payload.get("metadata", {}).get("isSynthetic") is True
    valid_fields = set(Station.__annotations__.keys())
    cleaned_stations = []
    for item in items:
        station_kwargs = {k: v for k, v in item.items() if k in valid_fields}
        if is_synthetic:
            station_kwargs["dataSource"] = "synthetic"
        # The primary source date concerns the listing only. Matched operator
        # listings retain their independent checkedAt dates in listingEvidence.
        primary_review = next((e.get("checkedAt") for e in item.get("listingEvidence") or []
                               if e.get("sourceUrl") and e["sourceUrl"] == item.get("sourceUrl")), None)
        station_kwargs["verified_at"] = item.get("sourceVerifiedAt") or primary_review
        cleaned_stations.append(Station(**station_kwargs))
    return tuple(cleaned_stations)


def station_supports_connector(station: Station, connector_type: str | None) -> bool:
    if not connector_type:
        return True
    target = connector_type.strip().lower()
    if station.connectorType and station.connectorType.strip().lower() == target:
        return True
    if station.connectorTypes:
        return any(c.strip().lower() == target for c in station.connectorTypes)
    return False


def get_station(station_id: str) -> Station | None:
    return next(
        (station for station in load_stations()
         if station.id == station_id or station_id in (station.sourceIds or ())),
        None,
    )


def list_stations(connector_type: str | None = None) -> list[dict[str, Any]]:
    stations = load_stations()
    if connector_type:
        stations = tuple(station for station in stations if station_supports_connector(station, connector_type))
    return [station.to_dict() for station in stations]


def nearby_stations(lat: float, lng: float, radius_km: float = 300, connector_type: str | None = None) -> dict[str, Any]:
    center = {"lat": lat, "lng": lng}
    matches: list[dict[str, Any]] = []
    for station in load_stations():
        if connector_type and not station_supports_connector(station, connector_type):
            continue
        distance = round(road_distance_km(center, station.coordinates), 2)
        if distance <= radius_km:
            matches.append({"station": station_listing(station.to_dict()), "distanceKm": distance})
    matches.sort(key=lambda item: item["distanceKm"])
    return {"stations": matches}

