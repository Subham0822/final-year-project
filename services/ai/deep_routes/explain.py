"""Explain the selector's choice by comparing every feasible route plan.

Gemini receives the complete displayed candidate metrics, but never chooses
the route. Its structured comparison claims are checked against those metrics.
"""

import json
import math
import os
import re
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from dotenv import dotenv_values

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
PROJECT_ENV = Path(__file__).resolve().parents[3] / ".env"
METRICS = {
    "total_minutes": ("modeledTotalMinutes", "estimated total time", "minutes"),
    "drive_minutes": ("predictedDriveMinutes", "predicted driving time", "minutes"),
    "energy_kwh": ("predictedEnergyKwh", "predicted driving energy", "kWh"),
    "wait_minutes": ("modeledWaitMinutes", "estimated charging wait", "minutes"),
    "charging_cost_inr": ("modeledChargingCostInr", "estimated charging cost", "INR"),
    "distance_km": ("distanceKm", "distance", "km"),
    "stop_count": ("chargingStops", "charging stops", "stops"),
}


def _metric(route, key):
    field = METRICS[key][0]
    value = route.get(field)
    return len(value) if key == "stop_count" and isinstance(value, list) else value


def _relation(a, b):
    return "lower" if a < b else "higher" if a > b else "equal"


def _checked_relation(a, b):
    if not all(isinstance(value, (int, float)) and not isinstance(value, bool)
               and math.isfinite(value)
               for value in (a, b)):
        return None
    return _relation(a, b)


def _route_table(routes):
    """Send all feasible plans with simple ranks and all compared measurements."""
    return [{
        "route_rank": index,
        "route_label": route.get("label") or f"Route {index}",
        "via": route.get("waypoints", []),
        "charge_target_soc": route.get("chargeTargetSoc"),
        "selector_score": route.get("selectorScore"),
        **{key: _metric(route, key) for key in METRICS},
    } for index, route in enumerate(routes, 1)]


def _candidate_claims(routes):
    claims = []
    for rank, route in enumerate(routes[1:], 2):
        for metric in METRICS:
            selected, other = _metric(routes[0], metric), _metric(route, metric)
            relation = (_relation(_shown(selected, metric), _shown(other, metric))
                        if _checked_relation(selected, other) is not None else None)
            if relation in {"lower", "higher"}:
                claims.append({"route_rank": rank, "metric": metric, "relation": relation})
    return claims


def _choose_comparisons(routes, suggested=(), selection_context=None):
    """Keep distinct, useful factors and include a real tradeoff when one exists."""
    mode = (selection_context or {}).get("mode")
    priority = (["charging_cost_inr", "total_minutes"] if mode == "cheapest"
                else ["total_minutes", "charging_cost_inr"])
    priority += ["wait_minutes", "energy_kwh", "drive_minutes", "distance_km", "stop_count"]
    available = _candidate_claims(routes)
    picks = []
    tradeoffs = [claim for claim in available if claim["relation"] == "higher"]
    tradeoffs.sort(key=lambda claim: (priority.index(claim["metric"]), claim["route_rank"]))
    tradeoff = next((claim for claim in suggested if claim in tradeoffs), None)
    tradeoff = tradeoff or next(iter(tradeoffs), None)

    def add(claim):
        if claim and claim["metric"] not in {item["metric"] for item in picks}:
            picks.append(claim)

    for nearest_only in (True, False):
        for metric in priority:
            if tradeoff and metric == tradeoff["metric"]:
                continue
            options = [claim for claim in available if claim["metric"] == metric
                       and claim["relation"] == "lower"
                       and (not nearest_only or claim["route_rank"] == 2)]
            selected = next((claim for claim in suggested if claim in options), None)
            add(selected or next(iter(options), None))
            if len(picks) == 2:
                break
        if len(picks) == 2:
            break

    add(tradeoff)
    if len(picks) < 3:
        for metric in priority:
            add(next((claim for claim in available if claim["metric"] == metric
                      and claim["relation"] == "lower"), None))
            if len(picks) == 3:
                break
    if not picks:
        add(next(iter(available), None))
    return picks[:3]


def _number(value, decimals=1):
    formatted = f"{value:,.{decimals}f}"
    return formatted if decimals == 0 else formatted.rstrip("0").rstrip(".")


def _shown(value, metric):
    decimals = 0 if metric == "stop_count" else 2 if metric in {
        "charging_cost_inr", "energy_kwh", "distance_km"} else 1
    return Decimal(_number(value, decimals).replace(",", ""))


def _amount(value, metric):
    if metric == "charging_cost_inr":
        return f"₹{_number(value, 2)}"
    if metric == "energy_kwh":
        return f"{_number(value, 2)} kWh"
    if metric == "distance_km":
        return f"{_number(value, 2)} km"
    if metric == "stop_count":
        return f"{int(value)} stops"
    return f"{_number(value)} min"


def _render_comparisons(routes, claims, selector):
    if not claims:
        return f"The {selector} ranked Route 1 first, but the available route estimates do not show a clear numerical difference."
    sentences = [f"The {selector} ranked Route 1 first."]
    for claim in claims:
        metric, rank, relation = claim["metric"], claim["route_rank"], claim["relation"]
        selected, other = (_shown(_metric(routes[0], metric), metric),
                           _shown(_metric(routes[rank - 1], metric), metric))
        difference = _amount(abs(selected - other), metric)
        values = f"(Route 1: {_amount(selected, metric)}; Route {rank}: {_amount(other, metric)})"
        if metric == "charging_cost_inr":
            benefit = f"Route 1 saves {difference} in charging cost versus Route {rank} {values}."
            tradeoff = f"Route {rank} saves {difference} in charging cost versus Route 1 {values}."
        elif metric == "energy_kwh":
            benefit = f"Route 1 uses {difference} less driving energy than Route {rank} {values}."
            tradeoff = f"Route {rank} uses {difference} less driving energy than Route 1 {values}."
        elif metric == "stop_count":
            benefit = f"Route 1 needs {int(other - selected)} fewer charging stops than Route {rank} {values}."
            tradeoff = f"Route {rank} needs {int(selected - other)} fewer charging stops than Route 1 {values}."
        else:
            subject = {"total_minutes": "total trip time", "drive_minutes": "driving time",
                       "wait_minutes": "charging wait", "distance_km": "distance"}[metric]
            benefit = f"Route 1 has {difference} less {subject} than Route {rank} {values}."
            tradeoff = f"Route {rank} has {difference} less {subject} than Route 1 {values}."
        sentences.append(benefit if relation == "lower" else "The tradeoff: " + tradeoff)
    return " ".join(sentences)


def _fallback(routes, selector, selection_context=None):
    chosen = routes[0]
    if len(routes) == 1:
        summary = f"The {selector} selected {chosen.get('label') or chosen['id']}. It is the only battery-feasible plan returned."
        claims = []
    else:
        claims = _choose_comparisons(routes, selection_context=selection_context)
        summary = _render_comparisons(routes, claims, selector)
    return {"routeId": chosen["id"], "summary": summary, "comparisons": claims,
            "source": "verified_local_comparison"}


def explain(routes, *, api_key=None, model=None, urlopen_fn=urlopen, selector="model",
            selection_context=None):
    if not routes:
        return {"routeId": None, "summary": "No feasible route was found.",
                "source": "verified_local_comparison"}
    fallback = _fallback(routes, selector, selection_context)
    if len(routes) == 1:
        return fallback
    local_config = dotenv_values(PROJECT_ENV) if PROJECT_ENV.is_file() else {}
    api_key = api_key if api_key is not None else (os.getenv("GEMINI_API_KEY") or local_config.get("GEMINI_API_KEY"))
    model = model or os.getenv("VOLTPATH_GEMINI_MODEL") or local_config.get("VOLTPATH_GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    if not api_key or not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        return fallback

    route_table = _route_table(routes)
    checked_facts = {}
    for rank, route in enumerate(routes[1:], 2):
        for metric in METRICS:
            selected, other = _metric(routes[0], metric), _metric(route, metric)
            relation = (_relation(_shown(selected, metric), _shown(other, metric))
                        if _checked_relation(selected, other) is not None else None)
            if relation is not None:
                fact_id = f"r{rank}_{metric}_{relation}"
                checked_facts[fact_id] = {"route_rank": rank, "metric": metric,
                                          "relation": relation}
    if not checked_facts:
        return fallback
    schema = {"type": "OBJECT", "properties": {
        "fact_ids": {"type": "ARRAY", "items": {"type": "STRING", "enum": list(checked_facts)},
                     "minItems": 1, "maxItems": 3}},
        "required": ["fact_ids"]}
    prompt = (
        "You explain an EV route selector's already final choice to a driver. "
        "Route 1 is the already selected plan; routes 2 onward are feasible alternatives. "
        "Read and compare EVERY route below. Select 1–3 meaningful, checked comparisons "
        "that explain Route 1's visible advantages and any important tradeoff versus named "
        "alternatives. Return only their IDs in fact_ids. Relation describes Route 1 relative "
        "to the other route. Prefer an advantage (lower) when one exists. Do not claim to know "
        "the selector's internal causal reason. The selector score is only a rank. "
        "Choose distinct metrics: do not repeat charging stops or another single factor "
        "against multiple routes. Prioritize total time, charging cost, wait and energy; "
        "include a tradeoff if an alternative is better on a meaningful metric. "
        "Do not treat a different charging target alone as an advantage. All these metrics "
        "are better when lower. Use only the supplied checked comparisons. "
        f"Selection context: {json.dumps(selection_context or {}, separators=(',', ':'))}. "
        f"Route facts: {json.dumps(route_table, separators=(',', ':'))}. "
        f"Checked facts by ID: {json.dumps(checked_facts, separators=(',', ':'))}"
    )
    retry_facts = [fact_id for fact_id, claim in checked_facts.items()
                   if claim["route_rank"] == 2 and claim["relation"] != "equal"][:3]
    retry_prompt = (
        "Your earlier comparisons could not be verified. Select up to two of these "
        "checked fact IDs about Route 1 relative to Route 2 and copy them exactly into "
        "fact_ids. Return only that array inside the JSON object. "
        f"Checked fact IDs: {json.dumps(retry_facts, separators=(',', ':'))}. "
        f"All route facts: {json.dumps(route_table, separators=(',', ':'))}"
    )
    for current_prompt in (prompt, retry_prompt):
        body = {"contents": [{"role": "user", "parts": [{"text": current_prompt}]}],
                "generationConfig": {"responseMimeType": "application/json",
                                     "responseSchema": schema, "maxOutputTokens": 350}}
        request = Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          data=json.dumps(body).encode(),
                          headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                          method="POST")
        try:
            with urlopen_fn(request, timeout=8) as response:
                payload = json.load(response)
            candidate = payload["candidates"][0]
            if candidate.get("finishReason") != "STOP":
                continue
            response_text = next(part["text"] for part in candidate["content"]["parts"] if "text" in part)
            choice = json.loads(response_text)
            fact_ids = choice.get("fact_ids") if isinstance(choice, dict) else None
            if (isinstance(fact_ids, list) and 1 <= len(fact_ids) <= 3
                    and len(set(fact_ids)) == len(fact_ids)
                    and all(fact_id in checked_facts for fact_id in fact_ids)):
                suggested = [checked_facts[fact_id] for fact_id in fact_ids]
                claims = _choose_comparisons(routes, suggested, selection_context)
                source = ("gemini_route_comparison" if any(claim in suggested for claim in claims)
                          else "verified_local_comparison")
                return {"routeId": routes[0]["id"], "summary": _render_comparisons(routes, claims, selector),
                        "comparisons": claims, "source": source}
        except HTTPError as error:
            if error.code in {429, 500, 502, 503, 504}:
                continue
            break
        except (OSError, ValueError, KeyError, IndexError, StopIteration, TypeError):
            break
    return fallback


def explain_planner_response(result, *, origin_label, destination_label, mode,
                             api_key=None, urlopen_fn=urlopen):
    """Compare the displayed feasible plans for the person's entered trip."""
    options = [result.get("bestRoute"), *(result.get("alternatives") or [])]
    routes = []
    for option in options:
        if not isinstance(option, dict) or option.get("feasible") is not True:
            continue
        stops = option.get("stops") or []
        energy = option.get("energyEstimateKwh") or {}
        routes.append({
            "id": option["id"], "label": option.get("label") or option["id"],
            "waypoints": [origin_label, *[stop.get("station", {}).get("name", "Charging stop")
                                            for stop in stops], destination_label],
            "distanceKm": option.get("totalDistanceKm"),
            "predictedDriveMinutes": option.get("totalDriveMinutes"),
            "predictedEnergyKwh": energy.get("value"),
            "modeledWaitMinutes": option.get("totalWaitMinutes"),
            "modeledChargingCostInr": option.get("totalChargingCost"),
            "modeledTotalMinutes": option.get("totalTravelMinutes"),
            "chargingStops": stops, "chargeTargetSoc": None,
            "selectorScore": option.get("weightedScore"),
        })
    if not routes:
        return None
    return explain(routes, api_key=api_key, urlopen_fn=urlopen_fn, selector="planner",
                   selection_context={"mode": mode,
                                      "preference_weights": (result.get("optimization") or {}).get("preferences")})
