from __future__ import annotations

import json
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse
import joblib
from pathlib import Path

from .providers import google_routes

# Cache for route_waypoints to avoid duplicate road-provider requests
_route_waypoints_cache = {}

# Diagnostic counters for road-provider calls
_osrm_diagnostics = {
    "call_count": 0,
    "cache_hits": 0,
    "network_calls": 0,
    "timeouts": 0,
    "errors": 0,
    "total_time": 0.0,
    "slowest_call": 0.0,
    "call_times": [],
    "google_attempts": 0,
    "google_successes": 0,
    "google_errors": 0,
}

_CONFIG_ERRORS: list[str] = []


def _read_float_env(name: str, default: float) -> float:
    raw_value = os.getenv(name)
    if raw_value is None or not raw_value.strip():
        return default
    try:
        return float(raw_value)
    except ValueError:
        _CONFIG_ERRORS.append(f"{name} must be a valid number")
        return default


ROAD_MULTIPLIER = 1.18
INDIA_TIME = timezone(timedelta(hours=5, minutes=30))
OSRM_URL = os.getenv("OSRM_URL", "https://router.project-osrm.org")
OSRM_TIMEOUT_SECONDS = float(os.getenv("OSRM_TIMEOUT_SECONDS", "5.0"))
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
GOOGLE_ROUTES_URL = os.getenv(
    "GOOGLE_ROUTES_URL", "https://routes.googleapis.com/directions/v2:computeRoutes"
).strip()
GOOGLE_ROUTES_TIMEOUT_SECONDS = _read_float_env("GOOGLE_ROUTES_TIMEOUT_SECONDS", 8.0)
ROUTING_PROVIDER = os.getenv("ROUTING_PROVIDER", "google").strip().lower()
VALID_ROUTING_PROVIDERS = frozenset({"google", "auto", "osrm"})
GOOGLE_ROUTES_HOST = "routes.googleapis.com"
GOOGLE_ROUTES_PATH = "/directions/v2:computeRoutes"


def validate_google_routing_config(
    *,
    provider: str | None = None,
    api_key: str | None = None,
    url: str | None = None,
    timeout_seconds: float | None = None,
) -> list[str]:
    """Validate Google routing settings without making a network request.

    Raises ValueError for invalid configuration. Returns non-fatal warnings.
    Error and warning messages never include the API key value.
    """
    provider_value = (ROUTING_PROVIDER if provider is None else provider).strip().lower()
    api_key_value = (GOOGLE_MAPS_API_KEY if api_key is None else api_key).strip()
    url_value = (GOOGLE_ROUTES_URL if url is None else url).strip()
    timeout_value = (
        GOOGLE_ROUTES_TIMEOUT_SECONDS if timeout_seconds is None else timeout_seconds
    )

    errors = list(_CONFIG_ERRORS)
    warnings: list[str] = []

    if provider_value not in VALID_ROUTING_PROVIDERS:
        errors.append(
            "ROUTING_PROVIDER must be one of: "
            + ", ".join(sorted(VALID_ROUTING_PROVIDERS))
        )
    google_selected = provider_value in {"google", "auto"}

    if (
        not isinstance(timeout_value, (int, float))
        or isinstance(timeout_value, bool)
        or not math.isfinite(timeout_value)
        or timeout_value <= 0
        or timeout_value > 60
    ):
        errors.append(
            "GOOGLE_ROUTES_TIMEOUT_SECONDS must be a finite number greater than 0 "
            "and no more than 60 seconds"
        )

    try:
        parsed_url = urlparse(url_value)
    except ValueError:
        parsed_url = None
        errors.append("GOOGLE_ROUTES_URL must be a valid URL")
    if parsed_url is not None:
        if parsed_url.scheme != "https":
            errors.append("GOOGLE_ROUTES_URL must use https")
        if parsed_url.hostname != GOOGLE_ROUTES_HOST:
            errors.append(f"GOOGLE_ROUTES_URL host must be {GOOGLE_ROUTES_HOST}")
        if parsed_url.path != GOOGLE_ROUTES_PATH:
            errors.append(f"GOOGLE_ROUTES_URL path must be {GOOGLE_ROUTES_PATH}")
        if parsed_url.username or parsed_url.password:
            errors.append("GOOGLE_ROUTES_URL must not include embedded credentials")
        if parsed_url.query or parsed_url.fragment:
            errors.append("GOOGLE_ROUTES_URL must not include a query or fragment")

    if google_selected:
        if not api_key_value:
            warnings.append(
                "GOOGLE_MAPS_API_KEY is empty; Google Routes is disabled and OSRM "
                "will be used"
            )
        else:
            if any(character.isspace() for character in api_key_value):
                errors.append("GOOGLE_MAPS_API_KEY must not contain whitespace")
            if len(api_key_value) < 20:
                warnings.append(
                    "GOOGLE_MAPS_API_KEY looks unexpectedly short; verify the value "
                    "in your local environment"
                )
            elif not api_key_value.startswith("AIza"):
                warnings.append(
                    "GOOGLE_MAPS_API_KEY does not use the usual AIza prefix; verify "
                    "the value in your local environment"
                )
    elif api_key_value:
        warnings.append(
            "GOOGLE_MAPS_API_KEY is set but ROUTING_PROVIDER is not google or auto; "
            "the key will not be used"
        )

    if errors:
        raise ValueError("Invalid Google Routes configuration: " + "; ".join(errors))
    return warnings



# Traffic prediction model (hour-only) for ML-based traffic adjustment
_MODEL_PATH = Path(__file__).resolve().parents[2] / "services" / "ai" / "data" / "traffic" / "model_hour_only" / "traffic_model.joblib"
_METADATA_PATH = Path(__file__).resolve().parents[2] / "services" / "ai" / "data" / "traffic" / "model_hour_only" / "metadata.json"
_model = None
_metadata = None

def _load_model():
    global _model, _metadata
    if _model is None:
        try:
            _model = joblib.load(_MODEL_PATH)
            with open(_METADATA_PATH, 'r') as f:
                _metadata = json.load(f)
        except Exception as e:
            # If loading fails, keep _model as None and fallback will be used
            import traceback; traceback.print_exc()

def traffic_multiplier(hour: int) -> float:
    """Predict travel time multiplier based on hour of day using ML model. Returns a multiplier in [1.0, 1.4] (up to 40% increase over baseline). Falls back to heuristic if model unavailable."""
    _load_model()
    if _model is None:
        # Fallback to original heuristic
        if 8 <= hour <= 10 or 17 <= hour <= 21:
            return 1.35
        if 11 <= hour <= 16:
            return 1.12
        if hour >= 22 or hour <= 5:
            return 0.9
        return 1.0
    # Predict traffic volume
    try:
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            volume = _model.predict([[hour]])[0]
    except Exception:
        # Fallback to heuristic on prediction error
        if 8 <= hour <= 10 or 17 <= hour <= 21:
            return 1.35
        if 11 <= hour <= 16:
            return 1.12
        if hour >= 22 or hour <= 5:
            return 0.9
        return 1.0
    # Normalize to [0,1] using training set min/max
    min_vol = _metadata["normalization"]["min_volume"]
    max_vol = _metadata["normalization"]["max_volume"]
    if max_vol == min_vol:
        congestion_index = 0.0
    else:
        congestion_index = (volume - min_vol) / (max_vol - min_vol)
    # Clamp congestion index to [0,1]
    if congestion_index < 0.0:
        congestion_index = 0.0
    elif congestion_index > 1.0:
        congestion_index = 1.0
    # Map to travel time multiplier: 1.0 (free flow) to 1.4 (heavy congestion)
    multiplier = 1.0 + 0.4 * congestion_index
    return multiplier

def parse_datetime(value: str) -> datetime:
    """Resolve Indian trip times, including API timestamps supplied in UTC."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=INDIA_TIME)
    return parsed.astimezone(INDIA_TIME)


def clamp(value: float, minimum: float, maximum: float) -> float:
    return min(max(value, minimum), maximum)


def haversine_distance_km(a: dict[str, float], b: dict[str, float]) -> float:
    radius_km = 6371
    d_lat = math.radians(b["lat"] - a["lat"])
    d_lng = math.radians(b["lng"] - a["lng"])
    lat_1 = math.radians(a["lat"])
    lat_2 = math.radians(b["lat"])
    h = math.sin(d_lat / 2) ** 2 + math.sin(d_lng / 2) ** 2 * math.cos(lat_1) * math.cos(lat_2)
    return 2 * radius_km * math.asin(math.sqrt(h))


def road_distance_km(a: dict[str, float], b: dict[str, float]) -> float:
    return haversine_distance_km(a, b) * ROAD_MULTIPLIER


def average_speed(hour: int) -> float:
    return clamp(72 / traffic_multiplier(hour), 32, 88)


def heuristic_segment(a: dict[str, float], b: dict[str, float], fallback_hour: int) -> dict[str, Any]:
    distance_km = road_distance_km(a, b)
    return {
        "distanceKm": round(distance_km, 2),
        "durationMinutes": round((distance_km / average_speed(fallback_hour)) * 60, 2),
        "geometry": [a, b],
        "source": "heuristic",
    }


def google_routing_enabled() -> bool:
    return ROUTING_PROVIDER in {"google", "auto"} and bool(GOOGLE_MAPS_API_KEY)


def _routing_cache_key(waypoints: list[dict[str, float]], fallback_hour: int) -> tuple[Any, ...]:
    provider = "google" if google_routing_enabled() else "osrm"
    return (provider, tuple((wp["lat"], wp["lng"]) for wp in waypoints), fallback_hour)


def _record_google_call(start_time: float, success: bool) -> None:
    call_time = time.time() - start_time
    _osrm_diagnostics["call_count"] += 1
    _osrm_diagnostics["network_calls"] += 1
    _osrm_diagnostics["total_time"] += call_time
    _osrm_diagnostics["slowest_call"] = max(_osrm_diagnostics["slowest_call"], call_time)
    _osrm_diagnostics["call_times"].append(call_time)
    _osrm_diagnostics["google_attempts"] += 1
    if success:
        _osrm_diagnostics["google_successes"] += 1
    else:
        _osrm_diagnostics["google_errors"] += 1


def _try_google_route(waypoints: list[dict[str, float]]) -> dict[str, Any] | None:
    if not google_routing_enabled():
        return None

    start_time = time.time()
    try:
        result = google_routes.compute_route(
            waypoints,
            api_key=GOOGLE_MAPS_API_KEY,
            timeout=GOOGLE_ROUTES_TIMEOUT_SECONDS,
            url=GOOGLE_ROUTES_URL,
        )
    except Exception:
        _record_google_call(start_time, False)
        return None

    if result is None or len(result.get("geometry") or []) < 2:
        _record_google_call(start_time, False)
        return None

    _record_google_call(start_time, True)
    return result


def route_segment(a: dict[str, float], b: dict[str, float], fallback_hour: int) -> dict[str, Any]:
    # Check in-memory cache first (same cache used by route_waypoints)
    key = _routing_cache_key([a, b], fallback_hour)
    if key in _route_waypoints_cache:
        _osrm_diagnostics["cache_hits"] += 1
        cached = _route_waypoints_cache[key]
        result = {
            "distanceKm": cached["distanceKm"],
            "durationMinutes": cached["durationMinutes"],
            "providerDriveMinutes": cached.get("providerDriveMinutes"),
            "geometry": cached.get("geometry", [a, b]),
            "source": cached.get("source", "osrm"),
        }
        # Include legs information if present in cached data
        if "legs" in cached:
            result["legs"] = cached["legs"]
        return result

    google_result = _try_google_route([a, b])
    if google_result is not None:
        _route_waypoints_cache[key] = google_result
        result = {
            "distanceKm": google_result["distanceKm"],
            "durationMinutes": google_result["durationMinutes"],
            "providerDriveMinutes": google_result.get("providerDriveMinutes"),
            "geometry": google_result.get("geometry", [a, b]),
            "source": google_result.get("source", "google"),
        }
        if "legs" in google_result:
            result["legs"] = google_result["legs"]
        return result

    start_time = time.time()
    try:
        query = (
            f"{OSRM_URL}/route/v1/driving/{a['lng']},{a['lat']};{b['lng']},{b['lat']}"
            "?overview=full&geometries=geojson"
        )
        with urllib.request.urlopen(query, timeout=OSRM_TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
        route = payload["routes"][0]
        geometry = [{"lat": lat, "lng": lng} for lng, lat in route.get("geometry", {}).get("coordinates", [])]
        call_time = time.time() - start_time
        
        # Update diagnostics
        _osrm_diagnostics["call_count"] += 1
        _osrm_diagnostics["network_calls"] += 1
        _osrm_diagnostics["total_time"] += call_time
        _osrm_diagnostics["slowest_call"] = max(_osrm_diagnostics["slowest_call"], call_time)
        _osrm_diagnostics["call_times"].append(call_time)
        
        # Extract leg information if available
        legs = []
        if "legs" in route:
            for leg in route["legs"]:
                legs.append({
                    "distance": leg["distance"],  # in meters
                    "duration": leg["duration"]   # in seconds (without traffic)
                })
        
        result = {
            "distanceKm": round(route["distance"] / 1000, 2),
            "durationMinutes": round(route["duration"] / 60 * traffic_multiplier(fallback_hour), 2),
            "providerDriveMinutes": route["duration"] / 60,
            "geometry": geometry or [a, b],
            "source": "osrm",
        }
        
        # Add leg information if available
        if legs:
            result["legs"] = legs
            
        # Store in shared cache so route_waypoints can reuse it
        _route_waypoints_cache[key] = result
        return result
    except (urllib.error.URLError, TimeoutError) as error:
        call_time = time.time() - start_time
        if isinstance(error, TimeoutError):
            _osrm_diagnostics["timeouts"] += 1
        else:
            _osrm_diagnostics["errors"] += 1
        _osrm_diagnostics["call_count"] += 1
        _osrm_diagnostics["network_calls"] += 1
        _osrm_diagnostics["total_time"] += call_time
        _osrm_diagnostics["slowest_call"] = max(_osrm_diagnostics["slowest_call"], call_time)
        _osrm_diagnostics["call_times"].append(call_time)
        return heuristic_segment(a, b, fallback_hour)
    except (KeyError, IndexError, json.JSONDecodeError):
        call_time = time.time() - start_time
        _osrm_diagnostics["call_count"] += 1
        _osrm_diagnostics["network_calls"] += 1
        _osrm_diagnostics["total_time"] += call_time
        _osrm_diagnostics["slowest_call"] = max(_osrm_diagnostics["slowest_call"], call_time)
        _osrm_diagnostics["call_times"].append(call_time)
        return heuristic_segment(a, b, fallback_hour)


def route_waypoints(waypoints: list[dict[str, float]], fallback_hour: int = 12) -> dict[str, Any]:
    """Get route geometry, distance, and duration for a list of waypoints using OSRM.
    Falls back to straight line geometry if OSRM fails.
    Uses a cache to avoid duplicate requests.
    """
    if not waypoints:
        return {"geometry": [], "distanceKm": 0, "durationMinutes": 0, "source": "fallback"}
    if len(waypoints) == 1:
        return {
            "geometry": [waypoints[0]],
            "distanceKm": 0,
            "durationMinutes": 0,
            "source": "fallback",
        }
    # Create a cache key: provider, tuple of (lat, lng) tuples, and fallback_hour
    key = _routing_cache_key(waypoints, fallback_hour)
    if key in _route_waypoints_cache:
        _osrm_diagnostics["cache_hits"] += 1
        return _route_waypoints_cache[key]

    google_result = _try_google_route(waypoints)
    if google_result is not None:
        _route_waypoints_cache[key] = google_result
        return google_result

    start_time = time.time()
    try:
        # Format waypoints for OSRM: lng,lat pairs separated by semicolons
        coords = ";".join(f"{wp['lng']},{wp['lat']}" for wp in waypoints)
        query = (
            f"{OSRM_URL}/route/v1/driving/{coords}"
            "?overview=full&geometries=geojson"
        )
        with urllib.request.urlopen(query, timeout=OSRM_TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
        route = payload["routes"][0]
        geometry = [{"lat": lat, "lng": lng} for lng, lat in route.get("geometry", {}).get("coordinates", [])]
        # If OSRM returns empty geometry, fall back to straight line
        if not geometry:
            raise ValueError("Empty geometry from OSRM")
        
        # Extract leg information if available
        legs = []
        if "legs" in route:
            for leg in route["legs"]:
                legs.append({
                    "distance": leg["distance"],  # in meters
                    "duration": leg["duration"]   # in seconds (without traffic)
                })
        
        call_time = time.time() - start_time
        
        result = {
            "geometry": geometry,
            "distanceKm": round(route["distance"] / 1000, 2),
            "durationMinutes": round(route["duration"] / 60 * traffic_multiplier(fallback_hour), 2),
            "providerDriveMinutes": route["duration"] / 60,
            "source": "osrm",
        }
        
        # Add leg information if available
        if legs:
            result["legs"] = legs
        
        _route_waypoints_cache[key] = result
        
        # Update diagnostics
        _osrm_diagnostics["call_count"] += 1
        _osrm_diagnostics["network_calls"] += 1
        _osrm_diagnostics["total_time"] += call_time
        _osrm_diagnostics["slowest_call"] = max(_osrm_diagnostics["slowest_call"], call_time)
        _osrm_diagnostics["call_times"].append(call_time)
        
        return result
    except (urllib.error.URLError, TimeoutError) as error:
        call_time = time.time() - start_time
        if isinstance(error, TimeoutError):
            _osrm_diagnostics["timeouts"] += 1
        else:
            _osrm_diagnostics["errors"] += 1
        _osrm_diagnostics["call_count"] += 1
        _osrm_diagnostics["network_calls"] += 1
        _osrm_diagnostics["total_time"] += call_time
        _osrm_diagnostics["slowest_call"] = max(_osrm_diagnostics["slowest_call"], call_time)
        _osrm_diagnostics["call_times"].append(call_time)
        # Fallback to straight line geometry
        geometry = []
        for i in range(len(waypoints) - 1):
            start = waypoints[i]
            end = waypoints[i + 1]
            segments_per_leg = 10
            for step in range(segments_per_leg):
                if step == 0 and geometry:
                    continue
                ratio = step / segments_per_leg
                geometry.append(
                    {
                        "lat": round(start["lat"] + (end["lat"] - start["lat"]) * ratio, 6),
                        "lng": round(start["lng"] + (end["lng"] - start["lng"]) * ratio, 6),
                    }
                )
        geometry.append(waypoints[-1])
        # Calculate approximate distance and duration for fallback using road distance and average speed
        total_distance_km = 0.0
        for i in range(len(waypoints) - 1):
            total_distance_km += road_distance_km(waypoints[i], waypoints[i + 1])
        speed = average_speed(fallback_hour)
        total_duration_minutes = (total_distance_km / speed) * 60 if speed > 0 else 0
        result = {
            "geometry": geometry,
            "distanceKm": round(total_distance_km, 2),
            "durationMinutes": round(total_duration_minutes, 2),
            "source": "heuristic",
        }
        _route_waypoints_cache[key] = result
        return result
    except (KeyError, IndexError, json.JSONDecodeError, ValueError):
        call_time = time.time() - start_time
        _osrm_diagnostics["call_count"] += 1
        _osrm_diagnostics["network_calls"] += 1
        _osrm_diagnostics["total_time"] += call_time
        _osrm_diagnostics["slowest_call"] = max(_osrm_diagnostics["slowest_call"], call_time)
        _osrm_diagnostics["call_times"].append(call_time)
        # Fallback to straight line geometry
        geometry = []
        for i in range(len(waypoints) - 1):
            start = waypoints[i]
            end = waypoints[i + 1]
            segments_per_leg = 10
            for step in range(segments_per_leg):
                if step == 0 and geometry:
                    continue
                ratio = step / segments_per_leg
                geometry.append(
                    {
                        "lat": round(start["lat"] + (end["lat"] - start["lat"]) * ratio, 6),
                        "lng": round(start["lng"] + (end["lng"] - start["lng"]) * ratio, 6),
                    }
                )
        geometry.append(waypoints[-1])
        # Calculate approximate distance and duration for fallback using road distance and average speed
        total_distance_km = 0.0
        for i in range(len(waypoints) - 1):
            total_distance_km += road_distance_km(waypoints[i], waypoints[i + 1])
        speed = average_speed(fallback_hour)
        total_duration_minutes = (total_distance_km / speed) * 60 if speed > 0 else 0
        result = {
            "geometry": geometry,
            "distanceKm": round(total_distance_km, 2),
            "durationMinutes": round(total_duration_minutes, 2),
            "source": "heuristic",
        }
        _route_waypoints_cache[key] = result
        return result


def stable_hash_payload(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def encode_query(params: dict[str, Any]) -> str:
    return urllib.parse.urlencode({key: value for key, value in params.items() if value is not None})


def get_osrm_diagnostics():
    """Get current road-provider diagnostics and reset counters."""
    global _osrm_diagnostics
    diagnostics = _osrm_diagnostics.copy()
    # Reset counters for next request
    _osrm_diagnostics = {
        "call_count": 0,
        "cache_hits": 0,
        "network_calls": 0,
        "timeouts": 0,
        "errors": 0,
        "total_time": 0.0,
        "slowest_call": 0.0,
        "call_times": [],
        "google_attempts": 0,
        "google_successes": 0,
        "google_errors": 0,
    }
    return diagnostics
