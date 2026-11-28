"""Read a locally curated operator snapshot for station detail requests."""
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, ValidationError

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class SnapshotModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(SnapshotModel):
    sourceRef: Identifier
    observedAt: AwareDatetime
    retrievedAt: AwareDatetime


class Availability(Evidence):
    status: Literal["available", "occupied", "unavailable"]


class Charge(SnapshotModel):
    amount: Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
    unit: Literal["kWh", "minute", "session", "idleMinute"]


class Tariff(Evidence):
    effectiveFrom: AwareDatetime
    validUntil: AwareDatetime
    currency: Literal["INR"]
    charges: list[Charge] = Field(min_length=1)
    taxTreatment: Literal["included", "excluded", "unknown"]
    feeCoverage: Literal["complete", "unknown"]
    paymentPlan: Identifier


class Connector(SnapshotModel):
    operator: Identifier
    locationId: Identifier
    evseId: Identifier
    connectorId: Identifier
    connectorType: Identifier
    availability: object | None = None
    tariff: object | None = None


def evidence_state(raw, model, now):
    if raw is None:
        return {"state": "unknown"}
    try:
        record = model.model_validate(raw)
    except ValidationError:
        return {"state": "unknown", "reason": "invalid_evidence"}
    if not record.observedAt <= record.retrievedAt <= now:
        return {"state": "unknown", "reason": "invalid_timestamps"}
    if isinstance(record, Tariff):
        if record.effectiveFrom >= record.validUntil or now < record.effectiveFrom:
            return {"state": "unknown", "reason": "outside_effective_period"}
        stale = now >= record.validUntil
    else:
        stale = now - record.observedAt >= timedelta(minutes=5)
    if stale:
        return {"state": "unknown", "reason": "stale", **record.model_dump(mode="json", include=set(Evidence.model_fields))}
    return {"state": "verified", **record.model_dump(mode="json")}


def station_observations(station_id: str, now: datetime | None = None, *, synthetic: bool = False) -> dict:
    path = os.getenv("STATION_OBSERVATIONS_PATH")
    unknown = {
        "mapping": "unknown",
        "availability": {"state": "unknown"},
        "tariff": {"state": "unknown"},
        "connectors": [],
    }
    if synthetic or not path:
        return unknown
    try:
        catalog = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(catalog, dict):
            raise ValueError
        rows = catalog.get(station_id, [])
        if not isinstance(rows, list):
            raise ValueError
        connectors = [Connector.model_validate(row) for row in rows]
        identities = {(c.operator, c.locationId, c.evseId, c.connectorId) for c in connectors}
        if len(identities) != len(connectors):
            raise ValueError
    except (OSError, ValueError):
        return {**unknown, "reason": "invalid_snapshot"}
    if not connectors:
        return unknown
    now = now or datetime.now(UTC)
    return {
        "mapping": "mapped",
        "connectors": [
            {
                **connector.model_dump(exclude={"availability", "tariff"}),
                "availability": evidence_state(connector.availability, Availability, now),
                "tariff": evidence_state(connector.tariff, Tariff, now),
            }
            for connector in connectors
        ],
    }
