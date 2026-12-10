"""Freeze public Open-Meteo 2025 reanalysis for three India corridor points.

This is reanalysis (model-assisted historical weather), not a road sensor or
live forecast. Run once before training; the training script never downloads.
"""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

POINTS = {
    "bengaluru": (12.9716, 77.5946),
    "balugaon": (20.179, 85.103),
    "bhubaneswar": (20.2961, 85.8245),
}
OUTPUT = Path("data/india-weather-openmeteo-2025.json")


def main():
    result = {"source": "Open-Meteo Historical Weather API / ERA5 reanalysis",
              "documentation": "https://open-meteo.com/en/docs/historical-weather-api",
              "retrieved_at": datetime.now(timezone.utc).isoformat(),
              "period": ["2025-01-01", "2025-12-31"], "points": {}}
    for name, (lat, lng) in POINTS.items():
        query = urlencode({"latitude": lat, "longitude": lng, "start_date": "2025-01-01",
                           "end_date": "2025-12-31", "hourly": "temperature_2m,rain,wind_speed_10m",
                           "timezone": "Asia/Kolkata"})
        url = f"https://archive-api.open-meteo.com/v1/archive?{query}"
        with urlopen(url, timeout=40) as response:
            raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("Unexpectedly large weather response")
        payload = json.loads(raw)
        hourly = payload["hourly"]
        if len(hourly["time"]) < 8700 or any(len(hourly[key]) != len(hourly["time"])
                                              for key in ("temperature_2m", "rain", "wind_speed_10m")):
            raise ValueError(f"Missing hourly weather at {name}")
        result["points"][name] = {"coordinates": [lat, lng], "request_url": url,
                                  "response_sha256": hashlib.sha256(raw).hexdigest(),
                                  "hourly": hourly}
    OUTPUT.write_text(json.dumps(result, separators=(",", ":"), allow_nan=False) + "\n")
    print(json.dumps({"output": str(OUTPUT), "hours": {name: len(point["hourly"]["time"])
                                                    for name, point in result["points"].items()}}, indent=2))


if __name__ == "__main__":
    main()
