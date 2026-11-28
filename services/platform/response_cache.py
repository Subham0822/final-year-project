"""Cache primary route results by catalog and routing configuration."""

from hashlib import sha256
from typing import Any, Mapping

from .domain import stable_hash_payload


def build_route_cache_key(
    payload: Mapping[str, Any],
    *,
    resolved_source: str,
    catalog_sha256: str,
    routing_identity: tuple[str, ...],
) -> str:
    encoded = stable_hash_payload(
        {
            **{key: value for key, value in payload.items() if key != "simulationInference" or value is not None},
            "_planner_version": "india-planning-v2",
            "_resolved_source": resolved_source,
            "_catalog_sha256": catalog_sha256,
            "_routing_identity": routing_identity,
        }
    )
    return f"{resolved_source}:{sha256(encoded.encode()).hexdigest()}"
