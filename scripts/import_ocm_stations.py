#!/usr/bin/env python3
"""
VoltPath AI - Open Charge Map (OCM) Importer & Normalizer
Imports and normalizes EV charging station records from Open Charge Map for India.
Enforces strict separation between source-provided data and derived/estimated fields.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from hashlib import sha256
from tempfile import NamedTemporaryFile
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
PINNED_SNAPSHOT = "8e3bedca48ca94807d96b2f5e7ee02cffe63ae54"
PINNED_INPUTS_SHA256 = "5aa8a9ea9ce62fe7d935803dbe8133e53ebf38bd203cd283d3da979f2a5c9a24"
PINNED_AS_OF = "2026-08-25T09:24:57.136907+00:00"
CONTACT_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def public_comment(value: str) -> str:
    """Keep useful connector notes without publishing contact email addresses."""
    return CONTACT_EMAIL.sub("[contact redacted]", value)

# Standard fallback reference maps if offline
DEFAULT_OPERATORS: dict[int, str] = {
    1: "Unknown Operator",
    3436: "Tata Power",
    3539: "Zeon Charging",
    3777: "Relux Electric (India)",
    3778: "Shell Recharge (IN)",
    3779: "Statiq (IN)",
    3780: "ChargeMod (IN)",
    3817: "JIO BP Pulse (India)",
    3818: "Chargezone (India)",
    3875: "GO EC (IN)",
}

DEFAULT_CONNECTIONS: dict[int, str] = {
    0: "Unknown",
    1: "Type 1 (J1772)",
    2: "CHAdeMO",
    16: "CEE 3 Pin",
    25: "Type 2 (Socket Only)",
    27: "Tesla Supercharger",
    30: "Tesla Destination",
    33: "CCS (Type 2)",
    34: "IEC 60309 3-pin",
    35: "IEC 60309 5-pin",
    1035: "Type 2 (Tethered Connector)",
    1036: "Type 2 (Socket Only)",
    1039: "GB/T (AC)",
    1040: "GB/T (DC)",
    1043: "Type M",
}

DEFAULT_STATUSES: dict[int, dict[str, Any]] = {
    0: {"Title": "Unknown", "IsOperational": None},
    10: {"Title": "Currently Available (Automated Status)", "IsOperational": True},
    20: {"Title": "Currently In Use (Automated Status)", "IsOperational": True},
    30: {"Title": "Temporarily Unavailable", "IsOperational": True},
    50: {"Title": "Operational", "IsOperational": True},
    75: {"Title": "Partly Operational (Mixed)", "IsOperational": True},
    100: {"Title": "Not Operational", "IsOperational": False},
    150: {"Title": "Planned For Future Date", "IsOperational": False},
    200: {"Title": "Removed (Decommissioned)", "IsOperational": False},
    210: {"Title": "Removed (Duplicate Listing)", "IsOperational": False},
}


def clamp(value: float, minimum: float, maximum: float) -> float:
    return min(max(value, minimum), maximum)


def load_reference_data(ref_file: Path) -> tuple[dict[int, str], dict[int, str], dict[int, dict[str, Any]]]:
    ref = json.loads(ref_file.read_text(encoding="utf-8"))
    operators = DEFAULT_OPERATORS | {row["ID"]: row["Title"] for row in ref["Operators"]}
    connections = DEFAULT_CONNECTIONS | {row["ID"]: row["Title"] for row in ref["ConnectionTypes"]}
    statuses = DEFAULT_STATUSES | {row["ID"]: row for row in ref["StatusTypes"]}
    return operators, connections, statuses


def parse_usage_cost(usage_cost: str | None) -> dict[str, Any] | None:
    """Accept only a single rate with an explicit unit."""
    if not isinstance(usage_cost, str) or not usage_cost.strip():
        return None
    match = re.fullmatch(
        r"(?:(inr|rs\.?|₹)\s*)?(\d+(?:\.\d+)?)\s*(?:/\s*|per\s+)"
        r"(kwh|unit|minutes?|mins?|hours?|hrs?|sessions?)"
        r"(?:\s*(\+\s*(?:gst|tax)|(?:incl(?:uded|usive)?\.?|excl(?:uded|usive)?\.?)"
        r"\s*(?:gst|tax)))?",
        usage_cost.strip(),
        re.IGNORECASE,
    )
    if not match:
        return None
    currency, amount, source_unit, tax = match.groups()
    unit = source_unit.lower()
    if unit in {"kwh", "unit"}:
        unit = "kWh"
    elif unit.startswith("min"):
        unit = "minute"
    elif unit.startswith(("hour", "hr")):
        unit = "hour"
    else:
        unit = "session"
    tax = tax.lower() if tax else ""
    numeric_amount = float(amount)
    if numeric_amount == float("inf"):
        return None
    return {
        "amount": numeric_amount,
        "currency": "INR",
        "currencyProvenance": "source" if currency else "assumed_from_india_export",
        "unit": unit,
        "sourceUnitText": source_unit,
        "taxTreatment": "included" if tax.startswith("incl") else "excluded" if tax else "unspecified",
    }


def positive_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if 0 < number < float("inf") else None


def positive_integer(value: Any) -> int | None:
    number = positive_number(value)
    return int(number) if number is not None and number.is_integer() else None


def normalize_connector(conn_type_id: int | None, title: str | None = None) -> str:
    if conn_type_id in (None, 0) and (not title or title.strip().casefold() == "unknown"):
        return "Unknown"
    if title:
        t_low = title.lower()
        if "ccs" in t_low and "2" in t_low:
            return "CCS2"
        if "type 2" in t_low or "mennekes" in t_low:
            return "Type 2"
        if "chademo" in t_low:
            return "CHAdeMO"
        if "gb/t" in t_low or "gb-t" in t_low or "gbt" in t_low:
            return "GB/T"
        if "bharat" in t_low:
            return "Bharat DC"
        if "3 pin" in t_low or "16a" in t_low or "schuko" in t_low or "type m" in t_low or "cee" in t_low:
            return "Wall Outlet"
        if "tesla" in t_low:
            return "Tesla"

    if conn_type_id == 33:
        return "CCS2"
    if conn_type_id in (25, 1036):
        return "Type 2"
    if conn_type_id == 2:
        return "CHAdeMO"
    if conn_type_id in (1038, 1039, 1040):
        return "GB/T"
    if conn_type_id in (16, 34, 35, 28, 1043):
        return "Wall Outlet"
    if conn_type_id in (27, 30):
        return "Tesla"
    return "Other"


def infer_area_type(title: str, usage: str) -> str:
    text = f"{title} {usage}".lower()
    if any(keyword in text for keyword in ("highway", "expressway", "toll", "nh-", "nh ", "bypass", "corridor")):
        return "highway"
    if any(keyword in text for keyword in ("mall", "office", "airport", "metro", "tech park", "hub", "business")):
        return "urban"
    return "suburban"


def infer_demand_profile(area_type: str, title: str, usage: str) -> str:
    text = f"{title} {usage}".lower()
    if any(k in text for k in ("office", "business", "tech park", "corporate", "cyber")):
        return "business_district"
    if any(k in text for k in ("hotel", "resort", "mall", "tour", "leisure", "palace")):
        return "destination_leisure"
    if area_type == "highway":
        return "commuter_corridor"
    if area_type == "urban":
        return "metro_peak"
    return "destination_leisure"


def derive_reliability(is_operational: bool | None, last_verified: str | None, total_ports: int, as_of: datetime) -> float:
    score = 0.60
    if is_operational is True:
        score += 0.16
    elif is_operational is False:
        score -= 0.28

    if last_verified:
        try:
            verified_dt = datetime.fromisoformat(last_verified.replace("Z", "+00:00"))
            days_ago = (as_of - verified_dt).total_seconds() / 86400
            if days_ago <= 60:
                score += 0.10
            elif days_ago <= 180:
                score += 0.05
            elif days_ago > 365:
                score -= 0.06
        except (TypeError, ValueError):
            pass

    score += min(0.08, max(0, total_ports - 1) * 0.02)
    return round(clamp(score, 0.25, 0.98), 2)


def derive_amenity_score(title: str, max_power_kw: float, total_ports: int) -> float:
    t_low = title.lower()
    score = 0.58
    if any(k in t_low for k in ("mall", "hotel", "resort", "airport", "plaza")):
        score += 0.18
    if any(k in t_low for k in ("restaurant", "cafe", "food", "dhaba", "coffee")):
        score += 0.10
    if max_power_kw >= 60:
        score += 0.05
    if total_ports >= 4:
        score += 0.05
    return round(clamp(score, 0.40, 0.95), 2)


def normalize_station(
    raw: dict[str, Any],
    op_map: dict[int, str],
    conn_map: dict[int, str],
    status_map: dict[int, dict[str, Any]],
    as_of: datetime,
) -> dict[str, Any] | None:
    station_id = raw.get("ID")
    if station_id is None:
        return None

    address_info = raw.get("AddressInfo") or {}
    lat = address_info.get("Latitude")
    lng = address_info.get("Longitude")
    if lat is None or lng is None:
        return None

    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (ValueError, TypeError):
        return None

    # Operator lookup
    operator_info = raw.get("OperatorInfo") or {}
    operator_name = operator_info.get("Title")
    if not operator_name:
        op_id = raw.get("OperatorID")
        if op_id and op_id in op_map:
            operator_name = op_map[op_id]
        else:
            operator_name = "Independent / Open Network"
    operator_name = operator_name.strip()

    # Address elements
    title = (address_info.get("Title") or f"Charging Station {station_id}").strip()
    city = (address_info.get("Town") or "").strip()
    state = (address_info.get("StateOrProvince") or "").strip()
    address_line = (address_info.get("AddressLine1") or "").strip()
    if not city and address_line:
        parts = [p.strip() for p in address_line.split(",") if p.strip()]
        if len(parts) >= 2:
            city = parts[-1]
    if not city:
        city = state if state else "India"
    if not state:
        state = city

    equipment = []
    for conn in raw.get("Connections") or []:
        conn_id = conn.get("ConnectionTypeID")
        title_from_source = (conn.get("ConnectionType") or {}).get("Title") or conn_map.get(conn_id)
        equipment.append({
            "connectorType": normalize_connector(conn_id, title_from_source),
            "sourceConnectorTypeId": conn_id,
            "sourceConnectorLabel": title_from_source,
            "sourcePowerKw": positive_number(conn.get("PowerKW")),
            "sourceQuantity": positive_integer(conn.get("Quantity")),
            "sourceLevelId": conn.get("LevelID"),
            "sourceCurrentTypeId": conn.get("CurrentTypeID"),
            "sourceStatusTypeId": conn.get("StatusTypeID"),
            "sourceReference": conn.get("Reference"),
            "sourceAmps": positive_number(conn.get("Amps")),
            "sourceVoltage": positive_number(conn.get("Voltage")),
            **({"sourceComments": public_comment(conn["Comments"])} if conn.get("Comments") else {}),
        })
    connector_types = list(dict.fromkeys(
        item["connectorType"] for item in equipment if item["connectorType"] != "Unknown"
    ))
    primary_connector = connector_types[0] if connector_types else "Unknown"
    source_power = max((item["sourcePowerKw"] or 0 for item in equipment), default=0) or None
    source_ports = positive_integer(raw.get("NumberOfPoints"))
    # Keep the model input separate from the source's equipment and count fields.
    total_ports = max(source_ports or 0, sum(item["sourceQuantity"] or 1 for item in equipment), 1)
    power_provenance = "source" if source_power else "derived_fallback"
    max_power_kw = source_power or {"CCS2": 30, "Type 2": 22, "CHAdeMO": 50, "GB/T": 15}.get(primary_connector, 7.4)
    has_dc = any(
        item["sourceLevelId"] == 3 or item["sourceCurrentTypeId"] == 30
        or item["connectorType"] in {"CCS2", "CHAdeMO"}
        for item in equipment
    )

    has_ac = any(
        item["sourceLevelId"] in {1, 2} or item["sourceCurrentTypeId"] in {10, 20}
        or item["connectorType"] in {"Type 2", "Wall Outlet"}
        for item in equipment
    )

    status_id = raw.get("StatusTypeID")
    status_info = raw.get("StatusType") or status_map.get(status_id) or {}
    status_title = status_info.get("Title") or "Unknown"
    catalog_status = {
        10: "automated_snapshot",
        20: "automated_snapshot",
        30: "temporarily_unavailable",
        50: "operational",
        75: "partly_operational",
        100: "not_operational",
        150: "planned",
        200: "decommissioned",
        210: "removed_duplicate",
    }.get(status_id, "unknown")
    is_operational = status_info.get("IsOperational")
    if status_id in (30, 100, 150, 200, 210):
        is_operational = False
    status_updated = raw.get("DateLastStatusUpdate")
    station_type = "unknown"
    if re.search(r"\bmobile (?:ev )?(?:charg(?:er|ing)|charging van)\b", title, re.IGNORECASE):
        station_type = "mobile"

    # Pricing & Cost
    raw_usage_cost = raw.get("UsageCost")
    billing = parse_usage_cost(raw_usage_cost)
    source_price = billing["amount"] if billing and billing["unit"] == "kWh" else None

    if source_price is not None:
        price_source = "source"
        base_price = source_price
        price_provenance = "source"
    else:
        price_source = "estimated"
        price_provenance = "derived_estimate"
        if max_power_kw >= 60:
            base_price = 24.0
        elif max_power_kw >= 25:
            base_price = 20.0
        else:
            base_price = 16.0

    # Derived Behavioral Models
    usage_type_title = (raw.get("UsageType") or {}).get("Title") or ""
    area_type = infer_area_type(title, usage_type_title)
    demand_profile = infer_demand_profile(area_type, title, usage_type_title)
    reliability = derive_reliability(is_operational, raw.get("DateLastVerified") or status_updated, total_ports, as_of)
    amenity = derive_amenity_score(title, max_power_kw, total_ports)

    busy_factor = round(clamp(0.35 + (0.22 if area_type == "urban" else 0.14 if area_type == "highway" else 0.08), 0.20, 0.90), 2)
    price_sensitivity = round(clamp(1.0 + (0.08 if max_power_kw >= 80 else 0.02), 0.90, 1.15), 2)
    charger_type = "DC Fast" if has_dc else "AC" if has_ac else "Unknown"

    # Field-level provenance map
    field_provenance = {
        "id": "source",
        "name": "source",
        "operator": "source" if (raw.get("OperatorInfo") or raw.get("OperatorID")) else "inferred_default",
        "city": "source" if address_info.get("Town") else "derived_from_address",
        "state": "source" if address_info.get("StateOrProvince") else "derived_from_address",
        "address": "source",
        "coordinates": "source",
        "chargerType": "derived",
        "connectorType": "source" if connector_types else "missing",
        "connectorTypes": "source" if connector_types else "missing",
        "equipment": "source" if equipment else "missing",
        "sourcePowerKw": "source" if source_power else "missing",
        "sourcePortCount": "source" if source_ports else "missing",
        "sourceBilling": "parsed_source_text" if billing else "missing_or_ambiguous",
        "stationType": "name_indicates_mobile" if station_type == "mobile" else "unknown",
        "maxPowerKw": power_provenance,
        "totalPorts": (
            "source" if source_ports == total_ports
            else "derived_from_equipment" if equipment else "derived_default"
        ),
        "catalogStatus": "derived_from_snapshot_status",
        "isOperational": "derived_from_snapshot_status" if is_operational is not None else "unknown",
        "liveStatus": "historical_source_status" if status_id is not None else "unknown",
        "liveStatusTypeId": "source" if status_id is not None else "missing",
        "statusUpdatedAt": "source" if status_updated else "missing",
        "sourceUsageCost": "source" if raw_usage_cost else "missing",
        "sourcePricePerKwh": "source" if source_price is not None else "missing",
        "basePricePerKwh": price_provenance,
        "priceSource": "metadata",
        "busyFactor": "derived",
        "priceSensitivity": "derived",
        "demandProfile": "derived",
        "areaType": "derived",
        "reliabilityScore": "derived",
        "amenityScore": "derived",
        "dataSource": "metadata",
    }

    station = {
        "id": f"ocm-{station_id}",
        "name": title,
        "operator": operator_name,
        "city": city,
        "state": state,
        "address": address_line,
        "coordinates": {"lat": round(lat_f, 6), "lng": round(lng_f, 6)},
        "chargerType": charger_type,
        "connectorType": primary_connector,
        "connectorTypes": connector_types,
        "maxPowerKw": round(max_power_kw, 1),
        "totalPorts": total_ports,
        "equipment": equipment,
        "sourcePowerKw": source_power,
        "sourcePortCount": source_ports,
        "sourceBilling": billing,
        "stationType": station_type,
        "sourceIds": [f"ocm-{station_id}"],
        "sourceUrl": f"https://openchargemap.org/site/poi/details/{station_id}",
        "sourceDataProviderId": raw.get("DataProviderID"),
        "sourceAccessTypeId": raw.get("UsageTypeID"),
        "sourceVerifiedAt": raw.get("DateLastVerified"),
        "catalogStatus": catalog_status,
        "isOperational": is_operational,
        "liveStatus": status_title,
        "liveStatusTypeId": status_id,
        "statusUpdatedAt": status_updated,
        "sourceUsageCost": raw_usage_cost,
        "sourcePricePerKwh": source_price,
        "basePricePerKwh": round(base_price, 2),
        "priceSource": price_source,
        "busyFactor": busy_factor,
        "priceSensitivity": price_sensitivity,
        "demandProfile": demand_profile,
        "areaType": area_type,
        "reliabilityScore": reliability,
        "amenityScore": amenity,
        "dataSource": "openchargemap",
        "fieldProvenance": field_provenance,
    }
    return station


def quarantine_reason(raw: dict[str, Any], station: dict[str, Any] | None) -> str | None:
    if station is None:
        return "missing_id_or_coordinates"
    address = raw.get("AddressInfo") or {}
    if address.get("CountryID") != 106:
        return "country_is_not_india"
    lat = station["coordinates"]["lat"]
    lng = station["coordinates"]["lng"]
    # An outer envelope catches obvious coordinate errors without deciding borders.
    if not (6 <= lat <= 38 and 67 <= lng <= 98):
        return "outside_india_coordinate_envelope"
    return None


def duplicate_key(raw: dict[str, Any], station: dict[str, Any]) -> tuple[Any, ...] | None:
    address = raw["AddressInfo"]
    if not address.get("Title") or not address.get("AddressLine1") or not station["equipment"]:
        return None
    # Ignore only record-local IDs and timestamps. Distinct references,
    # equipment configurations, access conditions or reported states stay separate.
    equipment = tuple(sorted(
        json.dumps({key: value for key, value in row.items() if key != "ID"}, sort_keys=True)
        for row in raw["Connections"]
    ))
    return (
        address["Latitude"], address["Longitude"],
        *(str(address.get(key) or "").strip().casefold() for key in (
            "Title", "AddressLine1", "AddressLine2", "Town", "StateOrProvince",
            "Postcode", "ContactTelephone1", "ContactTelephone2", "RelatedURL",
        )),
        raw.get("OperatorID"), station["operator"],
        raw.get("DataProviderID"), raw.get("DataProvidersReference"), raw.get("OperatorsReference"),
        raw.get("GeneralComments"), raw.get("UsageTypeID"), raw.get("UsageCost"),
        raw.get("NumberOfPoints"), raw.get("StatusTypeID"), raw.get("SubmissionStatusTypeID"),
        equipment,
    )


def build_catalog(
    raw_files_dir: Path,
    reference_file: Path,
    snapshot_revision: str,
    as_of: datetime,
    supplemental_path: Path | None,
) -> dict[str, Any]:
    files = sorted(raw_files_dir.glob("*.json"))
    if not files:
        raise ValueError(f"No OCM JSON records in {raw_files_dir}")
    reference = load_reference_data(reference_file)
    inputs_hash = sha256(reference_file.read_bytes())
    stations = []
    quarantined = []
    unique_equipment: dict[tuple[Any, ...], dict[str, Any]] = {}
    seen_ids = set()
    for path in files:
        contents = path.read_bytes()
        inputs_hash.update(path.name.encode("utf-8") + b"\0" + contents + b"\0")
        raw = json.loads(contents)
        station = normalize_station(raw, *reference, as_of)
        reason = quarantine_reason(raw, station)
        if reason:
            address = raw.get("AddressInfo") or {}
            quarantined.append({
                "sourceId": f"ocm-{raw['ID']}" if raw.get("ID") is not None else None,
                "sourceFile": path.name,
                "name": address.get("Title"),
                "coordinates": {"lat": address.get("Latitude"), "lng": address.get("Longitude")},
                "countryId": address.get("CountryID"),
                "reason": reason,
            })
            continue
        if station["id"] in seen_ids:
            raise ValueError(f"Repeated OCM source ID {station['id']}")
        seen_ids.add(station["id"])
        key = duplicate_key(raw, station)
        existing = unique_equipment.get(key) if key is not None else None
        if existing:
            existing["sourceIds"].extend(station["sourceIds"])
            existing.setdefault("sourceAliases", []).append({
                "sourceId": station["id"],
                "sourceUrl": station["sourceUrl"],
                "sourceVerifiedAt": station["sourceVerifiedAt"],
                "statusUpdatedAt": station["statusUpdatedAt"],
            })
            continue
        if key is not None:
            unique_equipment[key] = station
        stations.append(station)

    digest = inputs_hash.hexdigest()
    if snapshot_revision == PINNED_SNAPSHOT and digest != PINNED_INPUTS_SHA256:
        raise ValueError("Input does not match the pinned OCM export; check the files or provide their revision")
    baseline_count = len(stations)
    supplemental_hash = None
    if supplemental_path:
        supplemental_bytes = supplemental_path.read_bytes()
        supplemental_hash = sha256(supplemental_bytes).hexdigest()
        supplements = json.loads(supplemental_bytes)
        add_supplemental_stations(stations, supplements)

    stations.sort(key=lambda station: station["id"])
    return {
        "metadata": {
            "provider": "Open Charge Map with public listing supplements" if supplemental_path else "Open Charge Map",
            "source": "Open Charge Map Registry & Export (India / ISO IN)",
            "sourceRevision": snapshot_revision,
            "sourceInputsSha256": digest,
            "supplementalInputsSha256": supplemental_hash,
            "importTimestamp": as_of.isoformat(),
            "totalFetched": len(files),
            "uniqueStations": len(stations),
            "totalImported": len(stations),
            "validCoordinates": len(stations),
            "withConnectorInfo": sum(bool(row["connectorTypes"]) for row in stations),
            "withSourceChargingPower": sum(row["sourcePowerKw"] is not None for row in stations),
            "markedOperational": sum(row["isOperational"] is True for row in stations),
            "withSourcePricing": sum(row["priceSource"] == "source" for row in stations),
            "withEstimatedPricing": sum(row["priceSource"] == "estimated" for row in stations),
            "ocmStations": baseline_count,
            "supplementalStations": len(stations) - baseline_count,
            "quarantinedRecords": len(quarantined),
            "duplicateRecords": len(files) - len(quarantined) - baseline_count,
            "datasetVersion": "2.1.0-ocm-in-and-corridor",
            "isRealtime": False,
            "snapshotNotice": "Historical OCM snapshot and dated station listings. Port availability, queue times and current tariffs are unverified.",
        },
        "quarantine": quarantined,
        "stations": stations,
    }


def add_supplemental_stations(stations: list[dict[str, Any]], supplements: dict[str, Any]) -> None:
    by_source_id = {source_id: row for row in stations for source_id in row["sourceIds"]}
    for listing in supplements["stations"]:
        row_id = listing["id"]
        if row_id in by_source_id:
            raise ValueError(f"Repeated supplemental listing ID {row_id}")
        evidence = {
            "sourceId": row_id,
            "sourceUrl": listing["sourceUrl"],
            "checkedAt": listing["checkedAt"],
            "locationSource": listing["locationSource"],
            "equipment": listing["equipment"],
            "listedAccessHours": listing.get("listedAccessHours"),
            "listingProvider": listing["listingProvider"],
            "additionalSources": listing.get("additionalSources", []),
        }
        for field in ("additionalEquipmentEvidence", "coordinates"):
            if field in listing:
                evidence[field] = listing[field]
        if listing.get("existingStationId"):
            existing = by_source_id[listing["existingStationId"]]
            operator_source = listing.get("operatorSource")
            if operator_source:
                evidence.update(operator=listing["operator"], operatorSource=operator_source)
                if existing["fieldProvenance"]["operator"] == "inferred_default":
                    existing["operator"] = listing["operator"]
                    existing["fieldProvenance"]["operator"] = operator_source
            existing["sourceIds"].append(row_id)
            existing.setdefault("listingEvidence", []).append(evidence)
            by_source_id[row_id] = existing
            continue
        coords = listing["coordinates"]
        if not (6 <= coords["lat"] <= 38 and 67 <= coords["lng"] <= 98):
            raise ValueError(f"Out-of-region supplemental listing {row_id}")
        equipment = listing["equipment"]
        max_power_kw = max(item["sourcePowerKw"] for item in equipment)
        total_ports = sum(item["sourceQuantity"] for item in equipment)
        types = list(dict.fromkeys(item["connectorType"] for item in equipment))
        title = listing["name"]
        station = {
            "id": row_id,
            "name": title,
            "operator": listing["operator"],
            "city": listing["city"],
            "state": listing["state"],
            "address": listing["address"],
            "coordinates": coords,
            "chargerType": "DC Fast",
            "connectorType": types[0],
            "connectorTypes": types,
            "maxPowerKw": max_power_kw,
            "sourcePowerKw": max_power_kw,
            "totalPorts": total_ports,
            "sourcePortCount": None,
            "equipment": equipment,
            "stationType": "fixed",
            "listingEvidence": [evidence],
            "sourceIds": [row_id],
            "sourceUrl": listing["sourceUrl"],
            "catalogStatus": "listed",
            "isOperational": None,
            "liveStatus": None,
            "statusUpdatedAt": None,
            "basePricePerKwh": 24.0 if max_power_kw >= 60 else 20.0,
            "sourceBilling": None,
            "priceSource": "estimated",
            "areaType": "highway",
            "dataSource": "public_station_listing",
            "fieldProvenance": {
                "coordinates": listing["locationSource"],
                "name": "public_station_listing",
                "operator": "public_station_listing",
                "connectorTypes": "public_station_listing",
                "equipment": "public_station_listing",
                "maxPowerKw": "public_station_listing",
                "totalPorts": "derived_from_listed_connectors",
                "basePricePerKwh": "derived_estimate",
                "isOperational": "unknown",
            },
        }
        stations.append(station)
        by_source_id[row_id] = station


def write_catalog(payload: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as stream:
        temporary_path = Path(stream.name)
        try:
            json.dump(payload, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.close()
            temporary_path.chmod(0o644)
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the VoltPath India catalog from a pinned OCM export.")
    parser.add_argument("--source-dir", type=Path, required=True, help="OCM export data/IN directory")
    parser.add_argument("--reference-data", type=Path, help="Defaults to referencedata.json beside the IN directory")
    parser.add_argument("--source-revision", default=PINNED_SNAPSHOT)
    parser.add_argument("--as-of", default=PINNED_AS_OF, help="Snapshot reference time with UTC offset")
    parser.add_argument("--supplemental", type=Path, default=DATA_DIR / "corridor.bengaluru-bhubaneswar.json")
    parser.add_argument("--ocm-only", action="store_true", help="Omit the corridor supplement")
    parser.add_argument("--output", "--output-active", type=Path, default=DATA_DIR / "stations.india.json")
    args = parser.parse_args()
    as_of = datetime.fromisoformat(args.as_of)
    if as_of.utcoffset() is None:
        parser.error("--as-of requires a timezone offset")
    reference = args.reference_data or args.source_dir.parent / "referencedata.json"
    payload = build_catalog(
        args.source_dir, reference, args.source_revision, as_of,
        None if args.ocm_only else args.supplemental,
    )
    write_catalog(payload, args.output)
    print(json.dumps(payload["metadata"], indent=2))


if __name__ == "__main__":
    main()
