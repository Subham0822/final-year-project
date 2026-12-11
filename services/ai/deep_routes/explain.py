"""Grounded route explanation with optional Gemini reason selection.

The LLM cannot change the selected route or any numeric fact. If unavailable,
the same verified reason codes produce a deterministic explanation.
"""

import json
import os
import re
from pathlib import Path
from urllib.request import Request, urlopen

from dotenv import dotenv_values

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
PROJECT_ENV = Path(__file__).resolve().parents[3] / ".env"

REASONS = {
    "shortest_distance": "It has the shortest distance among the feasible options.",
    "lowest_drive_time": "It has the lowest predicted driving time among the feasible options.",
    "fewest_stops": "It needs the fewest modeled charging stops among the feasible options.",
    "lower_energy": "It has the lowest predicted driving energy among the feasible options.",
    "balanced_tradeoff": "Its route score reflects the selected time, wait and cost preferences.",
}


def supported_reasons(routes):
    chosen = routes[0]
    return [code for code, field, key in (
        ("shortest_distance", "distanceKm", "min"),
        ("lowest_drive_time", "predictedDriveMinutes", "min"),
        ("fewest_stops", "chargingStops", "len"),
        ("lower_energy", "predictedEnergyKwh", "min"),
    ) if (len(chosen[field]) if key == "len" else chosen[field])
    <= min(len(item[field]) if key == "len" else item[field] for item in routes)] or ["balanced_tradeoff"]


def deterministic(routes, reasons):
    chosen = routes[0]
    return {"routeId": chosen["id"], "summary": (
        f"The model selected {chosen['id']} from {len(routes)} feasible route options. "
        + " ".join(REASONS[code] for code in reasons[:2])),
        "reasonCodes": reasons[:2], "source": "verified_template"}


def explain(routes, *, api_key=None, model=None, urlopen_fn=urlopen):
    if not routes:
        return {"routeId": None, "summary": "No feasible route was found.",
                "reasonCodes": [], "source": "verified_template"}
    reasons = supported_reasons(routes)
    fallback = deterministic(routes, reasons)
    local_config = dotenv_values(PROJECT_ENV) if PROJECT_ENV.is_file() else {}
    api_key = api_key if api_key is not None else (os.getenv("GEMINI_API_KEY") or local_config.get("GEMINI_API_KEY"))
    model = model or os.getenv("VOLTPATH_GEMINI_MODEL") or local_config.get("VOLTPATH_GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    if not api_key or not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        return fallback
    # Only supported reason codes leave the application. Route IDs include city
    # names, so no route ID, location, battery or user value is sent to Gemini.
    schema = {"type": "OBJECT", "properties": {
        "reason_codes": {"type": "ARRAY", "items": {"type": "STRING", "enum": reasons},
                         "minItems": 1, "maxItems": 2}},
        "required": ["reason_codes"]}
    body = {"contents": [{"role": "user", "parts": [{"text": (
        "Select one or two supported reasons for the already selected EV route. "
        "Return only JSON reason_codes. Do not infer any other facts. "
        f"Supported reason codes: {json.dumps(reasons)}") }]}],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": schema,
                             "maxOutputTokens": 120}}
    request = Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                      data=json.dumps(body).encode(),
                      headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                      method="POST")
    try:
        with urlopen_fn(request, timeout=8) as response:
            payload = json.load(response)
        candidate = payload["candidates"][0]
        if candidate.get("finishReason") != "STOP":
            return fallback
        text = next(part["text"] for part in candidate["content"]["parts"] if "text" in part)
        choice = json.loads(text)
        codes = choice["reason_codes"]
        if (not isinstance(codes, list) or not 1 <= len(codes) <= 2
                or len(set(codes)) != len(codes) or any(code not in reasons for code in codes)):
            return fallback
    except (OSError, ValueError, KeyError, IndexError, StopIteration, TypeError):
        return fallback
    result = deterministic(routes, codes)
    result["source"] = "gemini_selected_verified_reasons"
    return result
