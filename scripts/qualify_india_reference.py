#!/usr/bin/env python3
"""Verify pinned public samples and rebuild the India evidence summary offline."""

import argparse
from collections import Counter
import csv
from hashlib import sha256
from html import unescape
import json
from math import cos, hypot, radians
from pathlib import Path
import re
import struct
from xml.etree import ElementTree
import zlib

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "2026-11-28.1"
REGISTER = ROOT / f"data/india-source-register.{RELEASE}.json"
SUMMARY = ROOT / f"data/india-reference-evidence.{RELEASE}.json"
NUMBER = re.compile(r"\d{1,3}\.\d{2,}")
RADIUS_METRES = 300
ROUTES = ("osrm-eastbound", "osrm-westbound", "osrm-balugaon", "osrm-balugaon-reverse")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def equipment_summary(groups):
    counts = Counter()
    for power, connector in groups:
        connector = {"CCS-2": "CCS2", "Type-2": "Type 2"}.get(connector, connector)
        power = power if power and power > 0 else None
        counts[connector, power] += 1
    return [
        {"connectorType": connector, "listedPowerKw": power, "listedPlugs": counts[connector, power]}
        for connector, power in sorted(counts, key=lambda item: (item[0], item[1] or 0))
    ]


def operator_listing(site, sample_dir):
    site_id = site["id"]
    if site_id == "bee-bpcl-balugaon":
        return {"result": "registry_only"}
    page = (sample_dir / f"{site_id}.raw").read_text()
    if site_id.startswith("zeon-"):
        tables = re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, re.DOTALL)
        groups = []
        for table_row in tables:
            cells = re.findall(r"<td\b[^>]*>(.*?)</td>", table_row, re.DOTALL)
            if len(cells) == 4:
                connector, _, power, quantity = [
                    unescape(re.sub(r"<[^>]+>", "", text)).strip() for text in cells
                ]
                groups.extend([(float(power.removesuffix(" kW")), connector)] * int(quantity))
        schema = re.search(r'"geo":\{"@type":"GeoCoordinates","latitude":([\d.]+),"longitude":([\d.]+)', page)
        coordinates = {"lat": float(schema[1]), "lng": float(schema[2])} if schema else None
        return {
            "result": "equipment_panel" if groups else "no_equipment_panel",
            "coordinates": coordinates,
            "listedHours": "24 hours" if "Open 24 hours" in page else None,
            "equipment": equipment_summary(groups),
        }

    marker = '"stationData":'
    for push in re.findall(r"self\.__next_f\.push\((\[.+?\])\)</script>", page):
        args = json.loads(push)
        if len(args) > 1 and isinstance(args[1], str) and marker in args[1]:
            payload, _ = json.JSONDecoder().raw_decode(args[1].split(marker, 1)[1])
            data = payload.get("data")
            if not isinstance(data, dict):
                return {"result": "unpopulated_locator"}
            if str(data["id"]) != site_id.removeprefix("statiq-"):
                raise ValueError(f"Unexpected Statiq station identity for {site_id}")
            groups = [
                (charger["power_rating"], plug["connector_type"])
                for charger in data.get("plugin_details") or []
                for plug in charger.get("connectors", [])
            ]
            return {
                "result": "equipment_panel" if groups else "no_equipment_panel",
                "coordinates": {"lat": data["latitude"], "lng": data["longitude"]},
                "listedAccess": data.get("station_access_type"),
                "listedHours": data.get("operational_time"),
                "equipment": equipment_summary(groups),
            }
    raise ValueError(f"Missing embedded listing data for {site_id}")


def bee_candidates(sample, pins):
    import pymupdf

    # Bound candidates by distance. A nearby record still requires a manual identity check.
    results = {site_id: [] for site_id in pins}
    pymupdf.TOOLS.mupdf_display_errors(False)
    with pymupdf.open(sample, filetype="pdf") as pdf:
        for number, page in enumerate(pdf, start=1):
            words = page.get_text("words")
            latitudes = [word for word in words if 500 < word[0] < 535 and NUMBER.fullmatch(word[4])]
            longitudes = [word for word in words if 535 < word[0] < 570 and NUMBER.fullmatch(word[4])]
            for lat in latitudes:
                lng = next((word for word in longitudes if abs(word[1] - lat[1]) < 1), None)
                if lng is None:
                    continue
                latitude, longitude = float(lat[4]), float(lng[4])
                for site_id, point in pins.items():
                    distance = 111_200 * hypot(
                        latitude - point["lat"],
                        (longitude - point["lng"]) * cos(radians(latitude)),
                    )
                    if distance > RADIUS_METRES:
                        continue
                    # Power and count are vertically centred with coordinates. Connector labels
                    # can wrap within the row, so use the coordinate's text block and column.
                    ratings = [
                        word[4] for word in sorted(words)
                        if 650 < word[0] < 740 and abs(word[1] - lat[1]) < 1
                    ]
                    connector = " ".join(
                        word[4] for word in words if word[5] == lat[5] and 570 < word[0] < 648
                    )
                    operator = " ".join(
                        word[4] for word in words if 49 < word[0] < 82 and abs(word[1] - lat[1]) < 1
                    )
                    results[site_id].append({
                        "page": number,
                        "rowY": round(lat[1], 2),
                        "coordinates": {"lat": latitude, "lng": longitude},
                        "distanceMetres": round(distance, 1),
                        "operator": operator or None,
                        "connectorLabel": connector or None,
                        "ratingsAndCountAsPrinted": ratings,
                    })
    return results


def route_summary(key, sample_dir, ids, receipt):
    reply = json.loads((sample_dir / f"{key}.raw").read_text())
    route = reply["routes"][0]
    if reply["code"] != "Ok" or len(reply["waypoints"]) != len(ids) or len(route["legs"]) != len(ids) - 1:
        raise ValueError(f"Invalid route snapshot {key}")
    return {
        "sourceReceipt": key,
        "waypoints": [
            {"id": station, "snappedLongitudeLatitude": point["location"], "snapMetres": point["distance"]}
            for station, point in zip(ids, reply["waypoints"], strict=True)
        ],
        "legs": [
            {"from": start, "to": end, "distanceMetres": leg["distance"], "rawDriveSeconds": leg["duration"]}
            for start, end, leg in zip(ids[:-1], ids[1:], route["legs"], strict=True)
        ],
        "distanceMetres": route["distance"],
        "rawDriveSeconds": route["duration"],
        "graphDataVersionIfReturned": reply.get("data_version"),
        "requestUrl": receipt["url"],
    }


def first_zip_member_prefix(path, decoded_limit):
    data = path.read_bytes()
    offset = 0
    while data[offset:offset + 4] == b"PK\x03\x04":
        _, _, method, _, _, _, size, _, name_bytes, extra = struct.unpack_from(
            "<HHHHHIIIHH", data, offset + 4
        )
        name = data[offset + 30:offset + 30 + name_bytes].decode("utf-8")
        content = offset + 30 + name_bytes + extra
        if not name.endswith("/") and method == 8:
            # A local header can omit compressed size when it uses a trailing descriptor.
            end = content + size if size else len(data)
            return name, zlib.decompressobj(-15).decompress(data[content:end], decoded_limit)
        offset = content + size
    raise ValueError(f"No deflated member in {path.name}")


def sample_summary(sample_dir):
    name, data = first_zip_member_prefix(sample_dir / "uber.raw", 8192)
    header, *complete_rows, _ = data.decode().split("\n")
    bus_name, bus_prefix = first_zip_member_prefix(sample_dir / "delhi-avl.raw", 100_000)
    schema = re.search(rb"CREATE TABLE vehicle_feed \([^\x00]+?\)", bus_prefix)
    if not schema or not bus_prefix.startswith(b"SQLite format 3\x00"):
        raise ValueError("Delhi bus prefix does not contain the expected SQLite schema")
    with (sample_dir / "gupta-csv.raw").open(newline="") as stream:
        listing = csv.DictReader(stream)
        rows = list(listing)
    osm = ElementTree.parse(sample_dir / "osm-balugaon-map.raw").getroot()
    return {
        "uber": {"firstDataMember": name, "fields": header.strip().split(","), "completeRowsInDecodedPrefix": len(complete_rows)},
        "delhi-avl": {"firstDataMember": bus_name, "decodedPrefixBytes": len(bus_prefix), "sqliteSchema": schema[0].decode(), "completeDatabase": False},
        "gupta-csv": {"fields": listing.fieldnames, "rows": len(rows), "distinctCoordinateStrings": len({(row["latitude"], row["longitude"]) for row in rows})},
        "osm-balugaon-map": {
            "bounds": osm.find("bounds").attrib,
            "nodes": len(osm.findall("node")),
            "ways": len(osm.findall("way")),
            "relations": len(osm.findall("relation")),
            "highwayTaggedWays": sum(way.find("tag[@k='highway']") is not None for way in osm.findall("way")),
            "missingWayNodeReferences": len({nd.attrib["ref"] for nd in osm.findall("way/nd")} - {node.attrib["id"] for node in osm.findall("node")}),
        },
    }


def rebuild(register, sample_dir):
    corridor = json.loads((ROOT / "data/corridor.bengaluru-bhubaneswar.json").read_text())
    sites = corridor["stations"] + corridor["excludedListings"]
    listings = {site["id"]: operator_listing(site, sample_dir) for site in sites}
    pins = {
        site["id"]: site.get("coordinates") or listings[site["id"]]["coordinates"] for site in sites
    }
    candidates = bee_candidates(sample_dir / "bee-registry.raw", pins)
    ids = [point if isinstance(point, str) else point["id"] for point in corridor["route"]]
    backup = ["statiq-12217", "bee-bpcl-balugaon", "statiq-7126"]
    return {
        "version": RELEASE,
        "corridorVersion": corridor["version"],
        "beeCandidateRadiusMetres": RADIUS_METRES,
        "stations": [
            {
                "id": site["id"],
                "baselineDisposition": "retained_exclusion" if site in corridor["excludedListings"] else "listing_reference",
                "sourceReceipt": "bee-registry" if site["id"] == "bee-bpcl-balugaon" else site["id"],
                "comparisonPin": pins[site["id"]],
                "operatorListing": listings[site["id"]],
                "beeNearbyCandidates": candidates[site["id"]],
                "liveAvailability": None,
                "queueMinutes": None,
                "verifiedPublicAccess": None,
                "effectiveRetailQuote": None,
            }
            for site in sites
        ],
        "routes": {
            key: route_summary(key, sample_dir, waypoints, register["requests"][key])
            for key, waypoints in zip(ROUTES, (ids, ids[::-1], backup, backup[::-1]), strict=True)
        },
        "sampleProfiles": sample_summary(sample_dir),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample_dir", type=Path, help="Local directory with source receipt ID .raw files")
    parser.add_argument("--emit", action="store_true", help="Write rebuilt summary to stdout")
    args = parser.parse_args()
    register = json.loads(REGISTER.read_text())
    fingerprints = register["localInputsSha256"] | register["publishedArtifactsSha256"]
    for name, expected in fingerprints.items():
        if digest(ROOT / name) != expected:
            parser.error(f"Tracked input checksum mismatch: {name}")
    for key, receipt in register["requests"].items():
        if "sha256" in receipt:
            path = args.sample_dir / f"{key}.raw"
            if not path.is_file() or digest(path) != receipt["sha256"]:
                parser.error(f"Source sample missing or checksum mismatch: {path}")
    rebuilt = rebuild(register, args.sample_dir)
    if {row["id"] for row in rebuilt["stations"]} != register["corridorAdjudication"]["perSite"].keys():
        parser.error("Corridor adjudication does not cover each station and exclusion")
    if args.emit:
        print(json.dumps(rebuilt, ensure_ascii=False, indent=2, sort_keys=True))
    elif rebuilt != json.loads(SUMMARY.read_text()):
        parser.error("Evidence summary differs from the rebuilt source samples")
    else:
        print(f"Verified {len(rebuilt['stations'])} station records and {len(rebuilt['routes'])} route snapshots.")


if __name__ == "__main__":
    main()
