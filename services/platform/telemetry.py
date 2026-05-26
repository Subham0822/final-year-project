from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def _storage_file() -> Path:
    storage_dir = Path.cwd() / ".voltpath"
    storage_dir.mkdir(parents=True, exist_ok=True)
    return storage_dir / "telemetry.sqlite"


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(_storage_file())
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode = WAL")
    connection.executescript(
        """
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
    return connection


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _new_id() -> str:
    return str(uuid.uuid4())


def _routes(response: dict[str, Any]) -> list[dict[str, Any]]:
    best_route = response.get("bestRoute")
    alternatives = response.get("alternatives") or []
    return ([best_route] if best_route else []) + list(alternatives)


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


def log_feedback(payload: dict[str, Any]) -> None:
    with _connect() as connection:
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


def analytics_summary() -> dict[str, Any]:
    with _connect() as connection:
        recommendations = connection.execute(
            "SELECT id, mode, payload_json, response_json FROM recommendations ORDER BY created_at DESC"
        ).fetchall()
        selections = connection.execute(
            "SELECT route_label, selection_source FROM route_selections ORDER BY created_at DESC"
        ).fetchall()
        feedback = connection.execute("SELECT * FROM route_feedback ORDER BY submitted_at DESC").fetchall()

    route_counts: dict[str, int] = {}
    for row in selections:
        route_counts[row["route_label"]] = route_counts.get(row["route_label"], 0) + 1

    mode_counts: dict[str, int] = {}
    for row in recommendations:
        mode_counts[row["mode"]] = mode_counts.get(row["mode"], 0) + 1

    route_lookup: dict[str, dict[str, Any]] = {}
    for row in recommendations:
        response = json.loads(row["response_json"])
        for route in _routes(response):
            if route:
                route_lookup[f"{row['id']}:{route.get('id')}"] = route

    recent_outcomes = []
    for row in feedback[:6]:
        route = route_lookup.get(f"{row['recommendation_id']}:{row['route_id']}")
        recent_outcomes.append(
            {
                "recommendationId": row["recommendation_id"],
                "routeId": row["route_id"],
                "routeLabel": route.get("label", "Unknown route") if route else "Unknown route",
                "submittedAt": row["submitted_at"],
                "completed": bool(row["completed"]),
                "satisfactionScore": row["satisfaction_score"],
                "predictedTravelMinutes": route.get("totalTravelMinutes", 0) if route else 0,
                "actualTravelMinutes": row["actual_travel_minutes"],
                "predictedChargingCost": route.get("totalChargingCost", 0) if route else 0,
                "actualChargingCost": row["actual_charging_cost"],
                "predictedWaitMinutes": route.get("totalWaitMinutes", 0) if route else 0,
                "actualWaitMinutes": row["actual_wait_minutes"],
                "mode": "balanced",
                "notes": row["notes"],
            }
        )

    def _mae(rows: list[dict[str, Any]], actual_key: str, predicted_key: str) -> float:
        pairs = [row for row in rows if row[actual_key] is not None]
        if not pairs:
            return 0
        return round(sum(abs(float(row[actual_key]) - float(row[predicted_key])) for row in pairs) / len(pairs), 1)

    coverage = 0 if not recommendations else round((len(feedback) / len(recommendations)) * 100, 1)
    return {
        "totals": {
            "recommendations": len(recommendations),
            "selections": len(selections),
            "feedbackEntries": len(feedback),
            "retrainingSamples": len(
                [
                    row
                    for row in feedback
                    if row["actual_travel_minutes"] is not None
                    or row["actual_charging_cost"] is not None
                    or row["actual_wait_minutes"] is not None
                ]
            ),
            "feedbackCoverage": coverage,
        },
        "routeChoiceBreakdown": [
            {"routeLabel": route_label, "selections": selections_count}
            for route_label, selections_count in route_counts.items()
        ],
        "modeBreakdown": [{"mode": mode, "count": count} for mode, count in mode_counts.items()],
        "predictionAccuracy": {
            "travelMinutesMae": _mae(recent_outcomes, "actualTravelMinutes", "predictedTravelMinutes"),
            "chargingCostMae": _mae(recent_outcomes, "actualChargingCost", "predictedChargingCost"),
            "waitMinutesMae": _mae(recent_outcomes, "actualWaitMinutes", "predictedWaitMinutes"),
        },
        "recentOutcomes": recent_outcomes,
        "trainingExportUrl": "/api/analytics/training-data",
    }


def training_dataset() -> list[dict[str, Any]]:
    with _connect() as connection:
        recommendations = connection.execute(
            "SELECT id, mode, payload_json, response_json FROM recommendations ORDER BY created_at DESC"
        ).fetchall()
        feedback = connection.execute("SELECT * FROM route_feedback ORDER BY submitted_at DESC").fetchall()

    recommendation_lookup = {row["id"]: row for row in recommendations}
    samples = []
    for row in feedback:
        recommendation = recommendation_lookup.get(row["recommendation_id"])
        if recommendation is None:
            continue
        payload = json.loads(recommendation["payload_json"])
        response = json.loads(recommendation["response_json"])
        route = next((entry for entry in _routes(response) if entry and entry.get("id") == row["route_id"]), None)
        if route is None:
            continue
        samples.append(
            {
                "recommendationId": recommendation["id"],
                "routeId": route["id"],
                "mode": recommendation["mode"],
                "origin": payload.get("origin"),
                "destination": payload.get("destination"),
                "vehicle": payload.get("vehicle"),
                "startingSoc": payload.get("startingSoc"),
                "reserveSoc": payload.get("reserveSoc"),
                "predictedTravelMinutes": route.get("totalTravelMinutes"),
                "predictedChargingCost": route.get("totalChargingCost"),
                "predictedWaitMinutes": route.get("totalWaitMinutes"),
                "actualTravelMinutes": row["actual_travel_minutes"],
                "actualChargingCost": row["actual_charging_cost"],
                "actualWaitMinutes": row["actual_wait_minutes"],
                "completed": bool(row["completed"]),
                "satisfactionScore": row["satisfaction_score"],
                "notes": row["notes"],
            }
        )
    return samples
