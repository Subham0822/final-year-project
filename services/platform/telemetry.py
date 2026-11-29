from __future__ import annotations

import json
import math
import os
import sqlite3
import uuid
from collections import Counter
from contextlib import closing, contextmanager
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator


_MEASURED_TRIP_VEHICLES = json.loads(
    (Path(__file__).resolve().parents[2] / "data" / "measured-trip-vehicles.json").read_text(encoding="utf-8")
)


def _storage_file() -> Path:
    storage_dir = Path(os.environ.get("VOLTPATH_TELEMETRY_DIR", ".voltpath"))
    storage_dir.mkdir(parents=True, exist_ok=True)
    return storage_dir / "telemetry.sqlite"


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(_storage_file())) as connection, connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode = WAL")
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS outcome_observations (
              recommendation_id TEXT NOT NULL,
              route_id TEXT NOT NULL,
              observation_json TEXT NOT NULL,
              PRIMARY KEY(recommendation_id, route_id)
            );

            CREATE TABLE IF NOT EXISTS measured_trips (
              id TEXT PRIMARY KEY,
              recorded_at TEXT NOT NULL,
              trip_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS journey_bindings (
              recommendation_id TEXT NOT NULL,
              route_id TEXT NOT NULL,
              journey_id TEXT NOT NULL,
              PRIMARY KEY(recommendation_id, route_id)
            );

            CREATE TABLE IF NOT EXISTS recommendations (
              id TEXT PRIMARY KEY,
              created_at TEXT NOT NULL,
              mode TEXT NOT NULL,
              payload_json TEXT NOT NULL,
              response_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS route_selections (
              id TEXT PRIMARY KEY,
              recommendation_id TEXT NOT NULL,
              route_id TEXT NOT NULL,
              route_label TEXT NOT NULL,
              selection_source TEXT NOT NULL,
              created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS route_feedback (
              id TEXT PRIMARY KEY,
              recommendation_id TEXT NOT NULL,
              route_id TEXT NOT NULL,
              submitted_at TEXT NOT NULL,
              completed INTEGER NOT NULL,
              satisfaction_score INTEGER,
              actual_travel_minutes REAL,
              actual_charging_cost REAL,
              actual_wait_minutes REAL,
              actual_distance_km REAL,
              actual_charging_stops REAL,
              notes TEXT,
              UNIQUE(recommendation_id, route_id)
            );
            """
        )
        yield connection


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _new_id() -> str:
    return str(uuid.uuid4())


class MeasuredTrip(BaseModel):
    """Coarse, consented trip readings; no names, contacts, plates or coordinates."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    consent: Literal[True]
    vehicleModel: str = Field(json_schema_extra={"enum": list(_MEASURED_TRIP_VEHICLES)})
    recommendationId: uuid.UUID
    routeId: str = Field(min_length=1, max_length=1024, pattern=r"^[A-Za-z0-9_-]+$")
    departedAt: AwareDatetime
    arrivedAt: AwareDatetime
    startSoc: float | None = Field(default=None, ge=0, le=100)
    endSoc: float | None = Field(default=None, ge=0, le=100)
    startOdometerKm: float | None = Field(default=None, ge=0)
    endOdometerKm: float | None = Field(default=None, ge=0)
    distanceKm: float | None = Field(default=None, gt=0)
    actualDrivingEnergyKwh: float | None = Field(default=None, ge=-500, le=500)
    drivingEnergyInstrument: Literal["trip_computer", "bms", "cumulative_meter", "unknown"] | None = None
    drivingEnergyUnit: Literal["kWh"] | None = None
    charged: bool | None = Field(default=None, strict=True)
    energyAddedKwh: float | None = Field(default=None, ge=0)
    chargingStartedAt: AwareDatetime | None = None
    chargingEndedAt: AwareDatetime | None = None
    waitMinutes: float | None = Field(default=None, ge=0)
    amountPaidInr: float | None = Field(default=None, ge=0)
    stationId: str | None = Field(default=None, min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    ambientC: float = Field(ge=-20, le=60)
    acOn: bool
    passengerCount: int = Field(ge=0, le=12, strict=True)
    cargoLoadKg: float | None = Field(default=None, ge=0)

    @field_validator("vehicleModel", mode="before")
    @classmethod
    def require_pilot_vehicle(cls, value: Any) -> str:
        if not isinstance(value, str) or value not in _MEASURED_TRIP_VEHICLES:
            raise ValueError("Choose a supported pilot vehicle model")
        return value

    @field_validator("consent", mode="before")
    @classmethod
    def require_explicit_consent(cls, value: Any) -> bool:
        if value is not True:
            raise ValueError("Explicit consent is required")
        return True

    @model_validator(mode="after")
    def check_trip(self):
        if self.arrivedAt <= self.departedAt:
            raise ValueError("Arrival must follow departure")
        if (self.startOdometerKm is not None and self.endOdometerKm is not None
                and self.endOdometerKm <= self.startOdometerKm):
            raise ValueError("End odometer must exceed start odometer")
        if any(stamp is not None and not self.departedAt <= stamp <= self.arrivedAt
               for stamp in (self.chargingStartedAt, self.chargingEndedAt)):
            raise ValueError("Charging must occur within the trip")
        if (self.chargingStartedAt is not None and self.chargingEndedAt is not None
                and self.chargingEndedAt <= self.chargingStartedAt):
            raise ValueError("Charging end must follow charging start")
        if self.charged is False and self.has_charging_details():
            raise ValueError("Charging details conflict with reporting no charging")
        return self

    def has_charging_details(self) -> bool:
        return (any(value is not None for value in (self.stationId, self.chargingStartedAt, self.chargingEndedAt))
                or any(value is not None and value > 0
                       for value in (self.energyAddedKwh, self.waitMinutes, self.amountPaidInr)))

    def exclusion_reasons(self) -> list[str]:
        reasons = []
        has_measured_energy = (self.actualDrivingEnergyKwh is not None and self.drivingEnergyUnit == "kWh"
                               and self.drivingEnergyInstrument not in (None, "unknown"))
        has_distance = (self.distanceKm is not None
                        or (self.startOdometerKm is not None and self.endOdometerKm is not None))
        if not has_measured_energy and not (self.startSoc is not None and self.endSoc is not None and has_distance):
            reasons.append("missingDrivingEnergyOrSocAndDistance")

        if self.charged is True or self.has_charging_details():
            for field in ("stationId", "chargingStartedAt", "chargingEndedAt", "energyAddedKwh",
                          "waitMinutes", "amountPaidInr"):
                if getattr(self, field) is None:
                    reasons.append(f"missingChargingField:{field}")
        elif self.charged is None and self.energyAddedKwh is None:
            reasons.append("unknownChargingStatus")
        return reasons


def log_measured_trip(trip: MeasuredTrip) -> dict[str, Any]:
    with _connect() as connection:
        plan = connection.execute(
            "SELECT created_at, response_json FROM recommendations WHERE id = ?", (str(trip.recommendationId),)
        ).fetchone()
        if plan is None:
            raise LookupError("Saved plan not found")
        planned_at = _instant(plan["created_at"])
        if planned_at is None or planned_at >= trip.departedAt:
            raise ValueError("The saved plan must have been created before actual departure")
        if not any(route and route.get("id") == trip.routeId for route in _routes(json.loads(plan["response_json"]))):
            raise ValueError("Selected route does not belong to the saved plan")
        reasons = trip.exclusion_reasons()
        record = {
            **trip.model_dump(mode="json"),
            "id": _new_id(),
            "recordedAt": _now_iso(),
            "source": "measured",
            "plannedAt": plan["created_at"],
            "usable": not reasons,
            "exclusionReasons": reasons,
        }
        connection.execute("INSERT INTO measured_trips VALUES (?, ?, ?)",
                           (record["id"], record["recordedAt"], json.dumps(record, separators=(",", ":"))))
    return record


def read_measured_trip(trip_id: str) -> dict[str, Any] | None:
    with _connect() as connection:
        row = connection.execute("SELECT trip_json FROM measured_trips WHERE id = ?", (trip_id,)).fetchone()
    return json.loads(row["trip_json"]) if row else None


def _routes(response: dict[str, Any]) -> list[dict[str, Any]]:
    best_route = response.get("bestRoute")
    alternatives = response.get("alternatives") or []
    return ([best_route] if best_route else []) + list(alternatives) + list(response.get("paretoRoutes") or [])


def log_recommendation(payload: dict[str, Any], response: dict[str, Any]) -> str:
    recommendation_id = _new_id()
    response_with_id = {**response, "recommendationId": recommendation_id}
    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO recommendations (id, created_at, mode, payload_json, response_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                recommendation_id,
                _now_iso(),
                str(payload.get("mode", "balanced")),
                json.dumps(payload, separators=(",", ":"), default=str),
                json.dumps(response_with_id, separators=(",", ":"), default=str),
            ),
        )
    return recommendation_id


def log_selection(recommendation_id: str, route_id: str, selection_source: str) -> None:
    with _connect() as connection:
        row = connection.execute(
            "SELECT response_json FROM recommendations WHERE id = ?",
            (recommendation_id,),
        ).fetchone()
        if row is None:
            raise ValueError("Recommendation not found")

        response = json.loads(row["response_json"])
        route = next((entry for entry in _routes(response) if entry and entry.get("id") == route_id), None)
        if route is None:
            raise ValueError("Recommendation route not found")

        connection.execute(
            """
            INSERT INTO route_selections (id, recommendation_id, route_id, route_label, selection_source, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (_new_id(), recommendation_id, route_id, str(route.get("label", route_id)), selection_source, _now_iso()),
        )


class LegActual(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    legIndex: int = Field(ge=0, strict=True)
    arrivedAt: AwareDatetime | None = None
    departedAt: AwareDatetime | None = None
    arrivalSoc: float | None = Field(None, ge=0, le=100, strict=True)
    departureSoc: float | None = Field(None, ge=0, le=100, strict=True)
    batteryUsedKwh: float | None = Field(None, ge=0, strict=True)
    waitMinutes: float | None = Field(None, ge=0, strict=True)
    billedKwh: float | None = Field(None, ge=0, strict=True)
    billedInr: float | None = Field(None, ge=0, strict=True)


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    consent: Literal[True]
    source: Literal["measured", "synthetic"]
    country: str = Field(pattern=r"^[A-Z]{2}$")
    journeyId: str | None = Field(None, min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    actualLegs: list[LegActual] = Field(default_factory=list)


def _planned_legs(route, payload):
    stops = route.get("stops") or []
    legs = route.get("roadLegs") or route.get("legs") or route.get("segments")
    if not legs:
        endpoints = [payload.get("origin"), *[s.get("station") for s in stops],
                     payload.get("destination")]
        legs = [{"from": start, "to": end} for start, end in zip(endpoints, endpoints[1:])]
    normalized = []
    for index, leg in enumerate(legs):
        result = dict(leg)
        result.setdefault("energyKwh", leg.get("totalEnergyKwh"))
        result.setdefault("arrivalSoc", leg.get("socEnd"))
        if len(legs) == len(stops) + 1:
            stop = stops[index] if index < len(stops) else {}
            if result["arrivalSoc"] is None:
                result["arrivalSoc"] = stop.get("arrivalSoc") if stop else route.get("finalSoc")
            for key in ("waitMinutes", "chargingCost"):
                result.setdefault(key, stop.get(key))
        normalized.append(result)
    return normalized


def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def log_feedback(payload: dict[str, Any]) -> None:
    with _connect() as connection:
        ids = (payload["recommendationId"], payload["routeId"])
        if not all(isinstance(item, str) for item in ids):
            raise ValueError("Expected recommendation and route IDs as strings")
        record = connection.execute(
            "SELECT payload_json, response_json FROM recommendations WHERE id = ?", (ids[0],)
        ).fetchone()
        routes = _routes(json.loads(record["response_json"])) if record else []
        route = next((r for r in routes if r.get("id") == ids[1]), None)
        if route is None:
            raise LookupError("Recommendation route not found")
        for key in ("actualTravelMinutes", "actualChargingCost", "actualWaitMinutes",
                    "actualDistanceKm", "actualChargingStops"):
            if payload.get(key) is not None and not _number(payload[key]):
                raise ValueError(f"{key} requires a finite nonnegative number")
        # Outcome submissions replace the entire report, including its provenance.
        connection.execute("DELETE FROM outcome_observations WHERE recommendation_id=? AND route_id=?", ids)
        if payload.get("observation") is not None:
            raw = payload["observation"]
            if not isinstance(raw, dict) or raw.get("consent") is not True:
                raise ValueError("Explicit observation consent required")
            observation = Observation.model_validate(raw)
            leg_count = len(_planned_legs(route, json.loads(record["payload_json"])))
            indices = [leg.legIndex for leg in observation.actualLegs]
            if len(set(indices)) != len(indices) or any(index >= leg_count for index in indices):
                raise ValueError("Each leg index must identify a distinct planned leg")
            for leg in observation.actualLegs:
                if leg.arrivedAt and leg.departedAt and leg.arrivedAt < leg.departedAt:
                    raise ValueError("Leg arrival precedes its departure")
            if observation.journeyId is not None:
                connection.execute("INSERT OR IGNORE INTO journey_bindings VALUES (?, ?, ?)",
                                   (*ids, observation.journeyId))
                bound = connection.execute(
                    "SELECT journey_id FROM journey_bindings WHERE recommendation_id=? AND route_id=?", ids
                ).fetchone()[0]
                if bound != observation.journeyId:
                    raise ValueError("This route report belongs to another journey. Create a new recommendation.")
            connection.execute("INSERT INTO outcome_observations VALUES (?, ?, ?)",
                               (*ids, observation.model_dump_json()))
        connection.execute(
            """
            INSERT INTO route_feedback (
              id, recommendation_id, route_id, submitted_at, completed, satisfaction_score,
              actual_travel_minutes, actual_charging_cost, actual_wait_minutes, actual_distance_km,
              actual_charging_stops, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(recommendation_id, route_id) DO UPDATE SET
              submitted_at = excluded.submitted_at,
              completed = excluded.completed,
              satisfaction_score = excluded.satisfaction_score,
              actual_travel_minutes = excluded.actual_travel_minutes,
              actual_charging_cost = excluded.actual_charging_cost,
              actual_wait_minutes = excluded.actual_wait_minutes,
              actual_distance_km = excluded.actual_distance_km,
              actual_charging_stops = excluded.actual_charging_stops,
              notes = excluded.notes
            """,
            (
                _new_id(),
                payload["recommendationId"],
                payload["routeId"],
                _now_iso(),
                1 if payload["completed"] else 0,
                payload.get("satisfactionScore"),
                payload.get("actualTravelMinutes"),
                payload.get("actualChargingCost"),
                payload.get("actualWaitMinutes"),
                payload.get("actualDistanceKm"),
                payload.get("actualChargingStops"),
                (payload.get("notes") or None),
            ),
        )


def _samples(connection):
    rows = connection.execute("""
        SELECT f.*, r.created_at, r.mode, r.payload_json, r.response_json, o.observation_json
        FROM route_feedback f JOIN recommendations r ON r.id=f.recommendation_id
        LEFT JOIN outcome_observations o USING (recommendation_id, route_id)
        ORDER BY f.submitted_at DESC, f.id
    """)
    for row in rows:
        payload = json.loads(row["payload_json"])
        response = json.loads(row["response_json"])
        route = next((r for r in _routes(response)
                      if r.get("id") == row["route_id"]), None)
        if route is None:
            continue
        yield {
            "recommendationId": row["recommendation_id"], "routeId": row["route_id"],
            "routeLabel": route.get("label"), "mode": row["mode"],
            "plannedAt": row["created_at"], "submittedAt": row["submitted_at"],
            **{key: payload.get(key) for key in ("origin", "destination", "vehicle", "startingSoc",
                                                "reserveSoc", "departureTime", "simulationScenario", "planningMode")},
            "catalogProvenance": response.get("catalogProvenance"),
            "assumptions": response.get("assumptions"),
            "plannedRoute": route, "plannedLegs": _planned_legs(route, payload),
            "predictedTravelMinutes": route.get("totalTravelMinutes"),
            "predictedChargingCost": route.get("totalChargingCost"),
            "predictedWaitMinutes": route.get("totalWaitMinutes"),
            "actualTravelMinutes": row["actual_travel_minutes"],
            "actualChargingCost": row["actual_charging_cost"],
            "actualWaitMinutes": row["actual_wait_minutes"],
            "actualDistanceKm": row["actual_distance_km"],
            "actualChargingStops": row["actual_charging_stops"],
            "completed": bool(row["completed"]), "satisfactionScore": row["satisfaction_score"],
            "notes": row["notes"],
            "observation": json.loads(row["observation_json"]) if row["observation_json"] else None,
        }


def _instant(value):
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        return None
    return stamp if stamp.utcoffset() is not None else None


def _trip_exclusion(sample):
    obs = sample.get("observation") or {}
    if obs.get("consent") is not True or obs.get("source") != "measured":
        return "notConsentedMeasured"
    if obs.get("country") != "IN":
        return "outsideIndia"
    if (sample.get("planningMode") == "demo"
            or (sample.get("plannedRoute") or {}).get("planningMode") == "demo"
            or sample.get("simulationScenario") not in (None, "baseline")):
        return "simulatedScenario"
    if sample.get("completed") is not True:
        return "unfinishedJourney"
    route = sample.get("plannedRoute") or {}
    if route.get("feasible") is not True:
        return "infeasibleRoute" if route.get("feasible") is False else "unknownFeasibility"
    if any((stop.get("station") or {}).get("dataSource") == "synthetic"
           for stop in route.get("stops") or []):
        return "syntheticStation"
    if not obs.get("journeyId"):
        return "unknownJourneyId"

    planned = sample.get("plannedLegs") or []
    actual = obs.get("actualLegs") or []
    if not planned or len(planned) != len(route.get("stops") or []) + 1:
        return "incompletePlannedItinerary"
    if (len(actual) != len(planned)
            or any(type(leg.get("legIndex")) is not int for leg in actual)
            or sorted(leg["legIndex"] for leg in actual) != list(range(len(planned)))):
        return "incompleteObservedItinerary"
    planned_at = _instant(sample.get("plannedAt"))
    submitted_at = _instant(sample.get("submittedAt"))
    if planned_at is None or submitted_at is None:
        return "unknownChronology"
    previous_arrival = None
    for leg in sorted(actual, key=lambda item: item["legIndex"]):
        departure = _instant(leg.get("departedAt"))
        arrival = _instant(leg.get("arrivedAt"))
        if departure is None or arrival is None:
            return "unknownChronology"
        if previous_arrival is None and planned_at >= departure:
            return "planNotBeforeDeparture"
        if arrival <= departure or (previous_arrival is not None and departure < previous_arrival):
            return "invalidLegChronology"
        if arrival > submitted_at:
            return "observationAfterSubmission"
        previous_arrival = arrival
    return None


def evaluated_samples(samples):
    """Classify every report before applying metric-specific missingness or holdout rules."""
    evaluated = []
    winners = {}
    for sample in samples:
        reason = _trip_exclusion(sample)
        row = {**sample, "evaluation": {"eligible": reason is None, "exclusionReason": reason}}
        evaluated.append(row)
        if reason is None:
            journey = sample["observation"]["journeyId"]
            rank = (_instant(sample["plannedAt"]), sample["recommendationId"], sample["routeId"])
            prior = winners.get(journey)
            if prior is None or rank < prior[0]:
                winners[journey] = (rank, row)

    for row in evaluated:
        if row["evaluation"]["eligible"] and winners[row["observation"]["journeyId"]][1] is not row:
            row["evaluation"] = {"eligible": False, "exclusionReason": "duplicateJourney"}
    return evaluated


def analytics_summary() -> dict[str, Any]:
    with _connect() as connection:
        connection.execute("BEGIN")
        samples = evaluated_samples(_samples(connection))
        modes = connection.execute("SELECT mode, COUNT(*) FROM recommendations GROUP BY mode").fetchall()
        choices = connection.execute("SELECT route_label, COUNT(*) FROM route_selections GROUP BY route_label").fetchall()
        feedback_count = connection.execute("SELECT COUNT(*) FROM route_feedback").fetchone()[0]
        measured_trips = connection.execute("""
            SELECT COUNT(*), COUNT(CASE WHEN json_type(trip_json, '$.usable') = 'true' THEN 1 END)
            FROM measured_trips
        """).fetchone()

    eligible = [sample for sample in samples if sample["evaluation"]["eligible"]]
    accuracy = {}
    counts = {}
    for key in ("TravelMinutes", "ChargingCost", "WaitMinutes"):
        errors = []
        for sample in eligible:
            actual, predicted = sample["actual" + key], sample["predicted" + key]
            if _number(actual) and _number(predicted):
                errors.append(abs(actual - predicted))
        name = key[0].lower() + key[1:]
        accuracy[name + "Mae"] = round(sum(errors) / len(errors), 2) if errors else None
        counts[name] = len(errors)

    leg_fields = {
        "arrivalSoc": ("arrivalSoc", "arrivalSoc"), "batteryUsedKwh": ("energyKwh", "batteryUsedKwh"),
        "waitMinutes": ("waitMinutes", "waitMinutes"), "chargingCostInr": ("chargingCost", "billedInr"),
    }
    leg_errors = {key: [] for key in leg_fields}
    for sample in eligible:
        for actual in sample["observation"]["actualLegs"]:
            planned = sample["plannedLegs"][actual["legIndex"]]
            for key, (plan_key, actual_key) in leg_fields.items():
                estimate, value = planned.get(plan_key), actual.get(actual_key)
                if _number(estimate) and _number(value):
                    leg_errors[key].append(abs(estimate - value))

    recommendations = sum(count for _, count in modes)
    coverage = len({s["recommendationId"] for s in samples})
    recent_fields = ("recommendationId", "routeId", "routeLabel", "mode", "submittedAt", "completed",
                     "satisfactionScore", "notes", "predictedTravelMinutes", "actualTravelMinutes",
                     "predictedChargingCost", "actualChargingCost", "predictedWaitMinutes", "actualWaitMinutes")
    return {
        "totals": {"recommendations": recommendations, "selections": sum(n for _, n in choices),
                   "feedbackEntries": feedback_count, "retrainingSamples": 0,
                   "feedbackCoverage": round(100 * coverage / recommendations, 1) if recommendations else 0},
        "routeChoiceBreakdown": [{"routeLabel": label, "selections": n} for label, n in choices],
        "modeBreakdown": [{"mode": mode, "count": n} for mode, n in modes],
        "tripEvaluation": {"eligibleJourneys": len(eligible), "excluded": dict(Counter(
            s["evaluation"]["exclusionReason"] for s in samples if not s["evaluation"]["eligible"]))},
        "measuredTripPilot": {"savedTrips": measured_trips[0], "usableTrips": measured_trips[1]},
        "predictionAccuracy": accuracy, "matchedOutcomeCounts": counts,
        "legAccuracy": {key: {"matchedLegs": len(errors), "mae": round(sum(errors) / len(errors), 2) if errors else None}
                        for key, errors in leg_errors.items()},
        "recentOutcomes": [{**{k: s[k] for k in recent_fields},
                            "outcomeSource": (s["observation"] or {}).get("source", "unknown"),
                            "fieldStudyEligible": s["evaluation"]["eligible"]} for s in samples[:6]],
        "trainingExportUrl": "/api/analytics/training-data",
    }


def training_dataset() -> list[dict[str, Any]]:
    """No public-source trip observations have been approved for training yet."""
    return []


def field_study_dataset() -> list[dict[str, Any]]:
    """Read local self-reports for explicitly scoped field-study diagnostics."""
    with _connect() as connection:
        return evaluated_samples(_samples(connection))
