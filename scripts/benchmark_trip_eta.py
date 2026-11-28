"""Score frozen driving-time estimates on complete, measured Indian trips."""
import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean, median

from services.platform.telemetry import _number, evaluated_samples


def timestamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError("Timestamps must include a timezone")
    return stamp


def benchmark(samples, cutoff):
    exclusions = Counter()
    errors = {key: [] for key in ("provider", "fixed40Kmh", "voltpath")}
    for s in evaluated_samples(samples):
        if not s["evaluation"]["eligible"]:
            exclusions[s["evaluation"]["exclusionReason"]] += 1
            continue
        route = s["plannedRoute"]
        actual = sorted(s["observation"]["actualLegs"], key=lambda leg: leg["legIndex"])
        spans = [(timestamp(leg["departedAt"]), timestamp(leg["arrivedAt"])) for leg in actual]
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
