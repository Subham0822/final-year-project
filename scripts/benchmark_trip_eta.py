"""Score frozen driving-time estimates on complete, measured Indian trips."""
import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean, median

from services.platform.telemetry import _number, measured_trip


def timestamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError("Timestamps must include a timezone")
    return stamp


def benchmark(samples, cutoff):
    exclusions = Counter()
    errors = {key: [] for key in ("provider", "fixed40Kmh", "voltpath")}
    seen = set()
    for s in samples:
        if not measured_trip(s):
            exclusions["ineligibleObservation"] += 1
            continue
        trip = s["recommendationId"]
        if trip in seen:
            raise ValueError("Multiple measured outcomes for one recommendation")
        seen.add(trip)
        route = s["plannedRoute"]
        actual = sorted(s["observation"]["actualLegs"], key=lambda leg: leg["legIndex"])
        if (not actual or [leg["legIndex"] for leg in actual] != list(range(len(s["plannedLegs"])))
                or any(not leg.get("departedAt") or not leg.get("arrivedAt") for leg in actual)):
            exclusions["incompleteDriveTimes"] += 1
            continue
        spans = [(timestamp(leg["departedAt"]), timestamp(leg["arrivedAt"])) for leg in actual]
        if (any(end < start for start, end in spans)
                or any(a[1] > b[0] for a, b in zip(spans, spans[1:]))
                or timestamp(s["plannedAt"]) > spans[0][0]):
            exclusions["invalidChronology"] += 1
            continue
        if spans[0][0] < cutoff:
            exclusions["beforeHoldout"] += 1
            continue
        provider = route.get("providerDriveMinutes")
        if route.get("routeSource") not in ("google", "osrm") or not _number(provider):
            exclusions["missingProviderDuration"] += 1
            continue
        distance, heuristic = route.get("totalDistanceKm"), route.get("totalDriveMinutes")
        if not _number(distance) or not _number(heuristic):
            exclusions["missingPlan"] += 1
            continue
        drive = sum((end-start).total_seconds() / 60 for start, end in spans)
        for name, prediction in zip(errors, (provider, distance / 40 * 60, heuristic)):
            errors[name].append(prediction - drive)
    return {"matchedTrips": len(errors["provider"]), "excluded": dict(exclusions),
            "holdoutStart": cutoff.isoformat(),
            "drivingMinutes": {key: {"mae": mean(map(abs, e)) if e else None,
                                     "medianAbsoluteError": median(map(abs, e)) if e else None,
                                     "bias": mean(e) if e else None} for key, e in errors.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("--holdout-start", required=True, type=timestamp)
    args = parser.parse_args()
    document = json.loads(args.export.read_text())
    body = document.get("data", document)
    print(json.dumps(benchmark(body["samples"], args.holdout_start), indent=2))
