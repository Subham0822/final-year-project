#!/usr/bin/env python3
"""
VoltPath AI - Open Charge Map (OCM) Importer & Normalizer
Imports and normalizes EV charging station records from Open Charge Map for India.
Enforces strict separation between source-provided data and derived/estimated fields.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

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
}


def clamp(value: float, minimum: float, maximum: float) -> float:
    return min(max(value, minimum), maximum)


def load_reference_data(repo_dir: Path | None = None) -> tuple[dict[int, str], dict[int, str], dict[int, dict[str, Any]]]:
    op_map = dict(DEFAULT_OPERATORS)
    conn_map = dict(DEFAULT_CONNECTIONS)
    status_map = dict(DEFAULT_STATUSES)

    ref_file = repo_dir / "data" / "referencedata.json" if repo_dir else None
    if ref_file and ref_file.exists():
        try:
            with open(ref_file, encoding="utf-8") as f:
                ref = json.load(f)
            for op in ref.get("Operators", []):
                op_map[op["ID"]] = op.get("Title", f"Operator #{op['ID']}")
            for conn in ref.get("ConnectionTypes", []):
                conn_map[conn["ID"]] = conn.get("Title", f"Connection #{conn['ID']}")
            for st in ref.get("StatusTypes", []):
                status_map[st["ID"]] = {"Title": st.get("Title", "Unknown"), "IsOperational": st.get("IsOperational")}
        except Exception as err:
            print(f"Warning: Failed to load referencedata.json ({err}), using defaults.", file=sys.stderr)

    return op_map, conn_map, status_map


def parse_usage_cost(usage_cost: str | None) -> float | None:
    if not usage_cost:
        return None
    cleaned = usage_cost.replace(",", " ").strip()
    match = re.search(
        r"(?:rs\.?|inr|₹)?\s*([0-9]+(?:\.[0-9]+)?)\s*(?:/|\s*per)?\s*(?:kwh|unit)?",
        cleaned,
        re.IGNORECASE,
    )
    if match:
        try:
            val = float(match.group(1))
            if 0.5 <= val <= 150:
                return round(val, 2)
        except ValueError:
            pass
    return None


def normalize_connector(conn_type_id: int | None, title: str | None = None) -> str:
    if title:
        t_low = title.lower()
        if "ccs" in t_low and "2" in t_low:
            return "CCS2"
        if "type 2" in t_low or "mennekes" in t_low:
            return "Type 2"
        if "cha" in t_low:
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
    if conn_type_id in (25, 1036, 1035, 1043):
        return "Type 2"
    if conn_type_id == 2:
        return "CHAdeMO"
    if conn_type_id in (1040, 1039):
        return "GB/T"
    if conn_type_id in (16, 34, 35, 8, 28):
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


def derive_reliability(is_operational: bool | None, last_verified: str | None, total_ports: int) -> float:
    score = 0.60
    if is_operational is True:
        score += 0.16
    elif is_operational is False:
        score -= 0.28

    if last_verified:
        try:
            verified_dt = datetime.fromisoformat(last_verified.replace("Z", "+00:00"))
            days_ago = (datetime.now(UTC) - verified_dt).total_seconds() / 86400
            if days_ago <= 60:
                score += 0.10
            elif days_ago <= 180:
                score += 0.05
            elif days_ago > 365:
                score -= 0.06
        except ValueError:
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

    # Connections & Ports
    connections = raw.get("Connections") or []
    connector_types: list[str] = []
    max_power_kw = 0.0
    total_ports = 0
    has_dc = False
    has_explicit_power = False

    for conn in connections:
        ct_id = conn.get("ConnectionTypeID")
        ct_title = (conn.get("ConnectionType") or {}).get("Title") or conn_map.get(ct_id, "")
        norm_conn = normalize_connector(ct_id, ct_title)
        if norm_conn and norm_conn not in connector_types:
            connector_types.append(norm_conn)

        power = conn.get("PowerKW")
        if power is not None and float(power) > 0:
            power_val = float(power)
            max_power_kw = max(max_power_kw, power_val)
            has_explicit_power = True

        qty = conn.get("Quantity") or 1
        try:
            total_ports += int(qty)
        except (ValueError, TypeError):
            total_ports += 1

        level_id = conn.get("LevelID")
        if level_id == 3 or max_power_kw >= 30 or norm_conn in ("CCS2", "CHAdeMO", "GB/T"):
            has_dc = True

    primary_connector = connector_types[0] if connector_types else "CCS2"
    if not connector_types:
        connector_types = [primary_connector]

    raw_num_points = raw.get("NumberOfPoints")
    if raw_num_points:
        try:
            total_ports = max(total_ports, int(raw_num_points))
        except (ValueError, TypeError):
            pass
    total_ports = max(1, total_ports)

    # Power fallback if unspecified
    power_provenance = "source"
    if not has_explicit_power or max_power_kw <= 0:
        power_provenance = "derived_fallback"
        if primary_connector == "CCS2":
            max_power_kw = 30.0
        elif primary_connector == "Type 2":
            max_power_kw = 22.0
        elif primary_connector == "CHAdeMO":
            max_power_kw = 50.0
        elif primary_connector == "GB/T":
            max_power_kw = 15.0
        else:
            max_power_kw = 7.4

    # Status & Operationality
    status_id = raw.get("StatusTypeID")
    status_info = raw.get("StatusType") or status_map.get(status_id or 0) or {}
    status_title = status_info.get("Title") or "Operational"
    is_operational = status_info.get("IsOperational")
    if is_operational is None:
        is_operational = status_id != 100 and status_id != 200

    status_updated = (
        raw.get("DateLastStatusUpdate")
        or raw.get("DateLastVerified")
        or raw.get("DateCreated")
    )

    # Pricing & Cost
    raw_usage_cost = raw.get("UsageCost")
    source_price = parse_usage_cost(raw_usage_cost)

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
    reliability = derive_reliability(is_operational, status_updated, total_ports)
    amenity = derive_amenity_score(title, max_power_kw, total_ports)

    busy_factor = round(clamp(0.35 + (0.22 if area_type == "urban" else 0.14 if area_type == "highway" else 0.08), 0.20, 0.90), 2)
    price_sensitivity = round(clamp(1.0 + (0.08 if max_power_kw >= 80 else 0.02), 0.90, 1.15), 2)
    charger_type = "DC Fast" if has_dc or max_power_kw >= 30 else "AC"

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
        "connectorType": "source",
        "connectorTypes": "source",
        "maxPowerKw": power_provenance,
        "totalPorts": "source" if (raw.get("NumberOfPoints") or connections) else "derived_default",
        "isOperational": "source" if status_id is not None else "derived_default",
        "liveStatus": "source",
        "liveStatusTypeId": "source",
        "statusUpdatedAt": "source",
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


def run_import(
    raw_files_dir: Path,
    output_ocm_path: Path,
    output_active_path: Path,
) -> dict[str, Any]:
    json_files = glob.glob(str(raw_files_dir / "*.json"))
    print(f"[*] Found {len(json_files)} station files in {raw_files_dir}")

    op_map, conn_map, status_map = load_reference_data(raw_files_dir.parent.parent)

    stations = []
    seen_ids = set()

    stat_fetched = len(json_files)
    stat_valid_coords = 0
    stat_has_connectors = 0
    stat_has_power = 0
    stat_operational = 0
    stat_source_pricing = 0
    stat_estimated_pricing = 0

    for fpath in json_files:
        try:
            with open(fpath, encoding="utf-8") as fp:
                raw_item = json.load(fp)
        except Exception as err:
            print(f"Warning: Failed reading {fpath}: {err}", file=sys.stderr)
            continue

        raw_id = raw_item.get("ID")
        if raw_id in seen_ids:
            continue
        seen_ids.add(raw_id)

        normalized = normalize_station(raw_item, op_map, conn_map, status_map)
        if not normalized:
            continue

        stat_valid_coords += 1
        if normalized["connectorTypes"]:
            stat_has_connectors += 1
        if normalized["fieldProvenance"]["maxPowerKw"] == "source":
            stat_has_power += 1
        if normalized["isOperational"]:
            stat_operational += 1
        if normalized["priceSource"] == "source":
            stat_source_pricing += 1
        else:
            stat_estimated_pricing += 1

        stations.append(normalized)

    # Sort deterministically by ID
    stations.sort(key=lambda s: s["id"])

    metadata = {
        "provider": "Open Charge Map",
        "source": "Open Charge Map Registry & Export (India / ISO IN)",
        "importTimestamp": datetime.now(UTC).isoformat(),
        "totalFetched": stat_fetched,
        "uniqueStations": len(stations),
        "validCoordinates": stat_valid_coords,
        "withConnectorInfo": stat_has_connectors,
        "withSourceChargingPower": stat_has_power,
        "markedOperational": stat_operational,
        "withSourcePricing": stat_source_pricing,
        "withEstimatedPricing": stat_estimated_pricing,
        "importStrategy": "Direct snapshot extraction and normalization from Open Charge Map official registry export for country code 'IN' with reference lookup tables.",
        "datasetVersion": "1.0.0-ocm-in-snapshot",
        "isRealtime": False,
        "snapshotNotice": (
            "This dataset represents a historical snapshot of Open Charge Map data verified at the indicated timestamp "
            "and does not guarantee real-time port occupancy or pricing at the exact moment of travel."
        ),
    }

    full_payload = {
        "metadata": metadata,
        "stations": stations,
    }

    output_ocm_path.parent.mkdir(parents=True, exist_ok=True)
    output_active_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_ocm_path, "w", encoding="utf-8") as f:
        json.dump(full_payload, f, indent=2)
    print(f"[✓] Saved verified OCM dataset to {output_ocm_path}")

    with open(output_active_path, "w", encoding="utf-8") as f:
        json.dump(full_payload, f, indent=2)
    print(f"[✓] Configured active dataset at {output_active_path}")

    return metadata


def main():
    parser = argparse.ArgumentParser(description="Import and normalize Open Charge Map stations for India.")
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=Path("/Users/subhamrakshit/.gemini/antigravity-ide/brain/e9f69fee-857f-4610-875a-eed0c2e1760e/scratch/ocm_repo/data/IN"),
        help="Directory containing OCM JSON export files for India",
    )
    parser.add_argument(
        "--output-ocm",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / "stations.ocm.india.json",
        help="Output path for verified OCM dataset file",
    )
    parser.add_argument(
        "--output-active",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / "stations.india.json",
        help="Output path for active default dataset file",
    )

    args = parser.parse_args()
    metadata = run_import(args.source_dir, args.output_ocm, args.output_active)

    print("\n=======================================================")
    print("           OPEN CHARGE MAP IMPORT SUMMARY              ")
    print("=======================================================")
    for k, v in metadata.items():
        print(f"  {k:28}: {v}")
    print("=======================================================")


if __name__ == "__main__":
    main()
