"""Cost estimates from versioned, reviewed catalog quotes."""
from datetime import datetime, timedelta
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, ValidationError

BILLING_EFFICIENCY = 0.90


class PostedTariff(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connectorType: str
    sourceUrl: HttpUrl
    paymentPlan: str = Field(min_length=1)
    effectiveFrom: AwareDatetime
    validUntil: AwareDatetime
    currency: Literal["INR"]
    taxTreatment: Literal["included"]
    feeCoverage: Literal["complete"]
    inrPerKwh: float = Field(ge=0, allow_inf_nan=False)
    sessionFeeInr: float = Field(ge=0, allow_inf_nan=False)
    parkingFeeInr: float = Field(ge=0, allow_inf_nan=False)
    idleFeeInrPerMinute: Literal[0]


def posted_tariff(station: dict, connector: str, arrival: datetime, charging_minutes: int) -> PostedTariff | None:
    """Select a single applicable quote covering the modeled session."""
    matches = []
    for row in station.get("postedTariffs") or ():
        try:
            quote = PostedTariff.model_validate(row)
        except ValidationError:
            continue
        if (quote.connectorType.strip().casefold() == connector.strip().casefold()
                and quote.effectiveFrom <= arrival < quote.validUntil
                and arrival + timedelta(minutes=charging_minutes) <= quote.validUntil):
            matches.append(quote)
    return matches[0] if len(matches) == 1 else None
