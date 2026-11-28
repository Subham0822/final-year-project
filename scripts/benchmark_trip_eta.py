"""Score driving-time estimates against explicitly scoped Indian field-study self-reports."""
import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean, median

from services.platform.telemetry import _number, evaluated_samples, field_study_dataset


def timestamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError("Timestamps must include a timezone")
    return stamp


def benchmark(samples, cutoff, *, field_study=False):
    if samples and not field_study:
        raise ValueError("No approved public trip source. Use field-study mode for self-report diagnostics.")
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
        if route.get("routeSource") not in ("google", "osrm", "mapbox", "mixed") or not _number(provider):
            exclusions["missingProviderDuration"] += 1
            continue
        distance, heuristic = route.get("totalDistanceKm"), route.get("totalDriveMinutes")
        if not _number(distance) or not _number(heuristic):
            exclusions["missingPlan"] += 1
            continue
        drive = sum((end-start).total_seconds() / 60 for start, end in spans)
        for name, prediction in zip(errors, (provider, distance / 40 * 60, heuristic)):
            errors[name].append(prediction - drive)
    return {"evaluationScope": "selfReportedFieldStudy" if field_study else "publicSource",
            "matchedTrips": len(errors["provider"]), "excluded": dict(exclusions),
            "holdoutStart": cutoff.isoformat(),
            "drivingMinutes": {key: {"mae": mean(map(abs, e)) if e else None,
                                     "medianAbsoluteError": median(map(abs, e)) if e else None,
                                     "bias": mean(e) if e else None} for key, e in errors.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("export", nargs="?", type=Path)
    source.add_argument("--local-telemetry", action="store_true")
    parser.add_argument("--field-study", action="store_true",
                        help="Score self-reported observations for field-study diagnostics")
    parser.add_argument("--holdout-start", required=True, type=timestamp)
    args = parser.parse_args()
    if args.local_telemetry and not args.field_study:
        parser.error("--local-telemetry requires --field-study")
    if args.local_telemetry:
        samples = field_study_dataset()
    else:
        document = json.loads(args.export.read_text())
        samples = document.get("data", document)["samples"]
    try:
        result = benchmark(samples, args.holdout_start, field_study=args.field_study)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
