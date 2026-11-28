"""Route-response cache keying by resolved route source.

The routing service caches whole recommendation responses in Redis. Keying those
responses only by "is Google enabled?" is unsafe: when Google is enabled but
fails, the OSRM/heuristic fallback response would be stored under the Google
configuration and could later be served as if it came from Google.

Every cache entry is therefore namespaced by the source that actually produced
the response, plus the routing configuration that influences it.
"""

from __future__ import annotations

from typing import Any, Mapping

from .domain import stable_hash_payload

GOOGLE_SOURCE = "google"
OSRM_SOURCE = "osrm"
HEURISTIC_SOURCE = "heuristic"
FALLBACK_SOURCE = "fallback"

ROUTE_SOURCES = (
    GOOGLE_SOURCE,
    OSRM_SOURCE,
    FALLBACK_SOURCE,
    HEURISTIC_SOURCE,
)


def resolve_route_source(result: Any) -> str:
    """Return the source that produced a recommendation response.

    Anything that is not explicitly Google or OSRM is treated as heuristic
    (including the geometry-only ``fallback`` marker and unknown/missing
    values), which is always a non-Google bucket.
    """
    if not isinstance(result, Mapping):
        return HEURISTIC_SOURCE
    source = result.get("routeSource") or result.get("source")
    if source == GOOGLE_SOURCE:
        return GOOGLE_SOURCE
    if source == OSRM_SOURCE:
        return OSRM_SOURCE
    if source == FALLBACK_SOURCE:
        return FALLBACK_SOURCE
    return HEURISTIC_SOURCE


def candidate_sources(google_enabled: bool) -> tuple[str, ...]:
    """Sources that may be served for the current routing configuration.

    When Google is the active provider only Google-produced entries are
    eligible, so a fallback response can never be served as a Google result.
    When Google is inactive, prefer the real road provider, then the geometry
    fallback marker, then the pure heuristic.
    """
    if google_enabled:
        return (GOOGLE_SOURCE,)
    return (OSRM_SOURCE, FALLBACK_SOURCE, HEURISTIC_SOURCE)


def build_route_cache_key(
    payload: Mapping[str, Any],
    *,
    provider: str,
    google_enabled: bool,
    google_routes_url: str,
    resolved_source: str,
) -> str:
    """Build a stable response-cache key for one resolved source."""
    return stable_hash_payload(
        {
            **payload,
            "_planner_version": "charger-graph-v4",
            "_routing_provider": provider,
            "_google_routing_enabled": bool(google_enabled),
            "_google_routes_url": google_routes_url,
            "_resolved_source": resolved_source,
        }
    )
