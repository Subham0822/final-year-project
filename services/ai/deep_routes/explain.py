"""Grounded route explanation with optional LLM phrasing and local fallback.

The LLM cannot change the selected route or any numeric fact. If unavailable,
the same verified reason codes produce a deterministic explanation.
"""

import json
import os
from urllib.request import Request, urlopen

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
    api_key = api_key or os.getenv("OPENAI_API_KEY")
    model = model or os.getenv("VOLTPATH_LLM_MODEL")
    if not api_key or not model:
        return fallback
    # Only reason codes and route IDs leave the application. No detailed route,
    # location, battery or user data is sent to the language model.
    schema = {"type": "object", "properties": {
        "route_id": {"type": "string", "enum": [routes[0]["id"]]},
        "reason_codes": {"type": "array", "items": {"type": "string", "enum": reasons},
                         "minItems": 1, "maxItems": 2}},
        "required": ["route_id", "reason_codes"], "additionalProperties": False}
    body = {"model": model, "store": False, "max_output_tokens": 120,
            "instructions": "Select one or two supported reasons for the chosen route. Return JSON only. Do not change the route ID.",
            "input": json.dumps({"chosen_route_id": routes[0]["id"], "supported_reason_codes": reasons}),
            "text": {"format": {"type": "json_schema", "name": "route_explanation",
                                "strict": True, "schema": schema}}}
    request = Request("https://api.openai.com/v1/responses", data=json.dumps(body).encode(),
                      headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                      method="POST")
    try:
        with urlopen_fn(request, timeout=8) as response:
            payload = json.load(response)
        text = next(block["text"] for item in payload.get("output", [])
                    if item.get("type") == "message" for block in item.get("content", [])
                    if block.get("type") == "output_text")
        choice = json.loads(text)
        codes = choice["reason_codes"]
        if (choice["route_id"] != routes[0]["id"] or not 1 <= len(codes) <= 2
                or any(code not in reasons for code in codes)):
            return fallback
    except (OSError, ValueError, KeyError, StopIteration, TypeError):
        return fallback
    result = deterministic(routes, codes)
    result["source"] = "llm_selected_verified_reasons"
    return result
