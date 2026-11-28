# VoltPath AI

VoltPath AI is a final-year project prototype for planning intercity EV trips in India. It ranks routes using road distance, departure time, vehicle and battery constraints, compatible charging locations, and estimated charging costs and waits. The viva is a progress checkpoint. See the [acceptance plan and evidence](docs/acceptance.md) for the checks completed and the criteria still open.

## What the prototype supports

- A bounded search for direct and multi-stop routes. Feasibility depends on the vehicle, energy reserve on each road leg and compatible catalog coverage.
- Balanced, fastest and cheapest ranking, with a map and battery and charging estimates.
- Google Routes when configured, with OSRM and heuristic fallback. Provider road geometry and approximate geometry can both appear, independently of whether the battery model finds a route feasible.
- Simulated charging wait and price based on projected arrival time, demand profiles and traffic assumptions.

## Data and estimates

| Output | Current prototype data |
| --- | --- |
| Charger location and connector | The data service reads a local JSON catalog. The catalog has 1,853 stations. It combines 1,837 stations retained from the pinned Open Charge Map India export with 16 additional public-listing stations. The 1,872 figure counts fetched OCM records before deduplication and quarantine. |
| Reported operational status | The catalog carries historical operational flags for 1,802 stations. Those entries reflect the registry snapshot. Current operator status, opening hours and compatible-port occupancy require separate verification. |
| Price | The catalog includes 958 base rates derived from historical listings and 895 estimated base rates. The forecast applies a simulated time-of-day adjustment even when the base price came from the registry. A current tariff requires a timestamped operator source with clear currency and units. |
| Available ports, wait and forecast price | The current forecasting path derives these from profiles and assumptions. It returns `isSimulated: true`. The forecast timestamp represents projected arrival. Forecast confidence is a model score. |
| Road distance and time | Google Routes or OSRM may provide road geometry, distance and time. Heuristic fallback values are approximate. Historical traffic modeling and simulator scenarios do not observe conditions during the trip. |
| Trip outcomes | The gateway writes recommendations, selections and submitted outcomes to local SQLite. Reported outcomes may support later evaluation when they can be matched to the original predictions. The Compose configuration mounts a named volume for gateway telemetry. |

The active data service uses `data/stations.india.json` or a file configured with `STATION_DATASET_PATH`. The legacy engine in `services/ai/` defaults missing OCM connector information to CCS2. The current charger-data verification covers the platform services, and the legacy engine is unsupported for charger-data validation.

## Run the app locally

Install the frontend dependencies from the repository root with `npm ci`. Run `npm run dev` for the Next.js frontend, which usually serves on port 3000. It needs the Python API gateway at `http://127.0.0.1:8000` by default. Set the server-side `API_GATEWAY_URL` if your gateway uses another address.

Choose one way to run the backend:

### Docker Compose

```sh
docker compose up --build api-gateway
```

Compose starts the gateway and its dependencies, including Redis. The database service is optional for this checkpoint. Its PostGIS schema is available for future integration, and the active station catalog and telemetry use JSON and SQLite respectively. Docker Desktop supplies the Docker engine.

### Python in terminals

Create a virtual environment and install the Python dependencies:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r services/requirements.txt
```

Run one command per terminal from the repository root with the environment active:

```sh
uvicorn services.data_service.main:app --reload --port 8001
uvicorn services.forecasting_service.main:app --reload --port 8002
uvicorn services.routing_service.main:app --reload --port 8003
uvicorn services.api_gateway.main:app --reload --port 8000
```

Redis can be supplied separately. The services continue with Redis caching disabled when Redis is unavailable. The full Compose stack and these terminals use the same ports, so running both together can cause address conflicts.

### Optional Google Routes setup

For Compose, copy `.env.example` to the ignored `.env` file and set `ROUTING_PROVIDER=google` and the backend-only `GOOGLE_MAPS_API_KEY` there. For the terminal setup, export the key and provider in the routing service's terminal before starting it. The other services and Next.js do not need the key. Use `ROUTING_PROVIDER=osrm` or leave the key empty to use the OSRM/heuristic path. Keep provider credentials in the local runtime configuration. The routing service also accepts `GOOGLE_ROUTES_URL`, `GOOGLE_ROUTES_TIMEOUT_SECONDS`, `OSRM_URL` and `OSRM_TIMEOUT_SECONDS`. See `.env.example` for the checkpoint defaults and variable names.

## Health checks and tests

- Gateway health is at `http://127.0.0.1:8000/health` and the frontend adapter health is at `http://localhost:3000/api/health`. Check the reported dependency statuses.
- The gateway serves `POST /route/recommend`, `GET /stations/nearby` and `GET /forecast/station/{id}`. See the [gateway API schema](docs/openapi.gateway.json) for request shapes.
- From the repository root, run the platform and frontend regression suites:

```sh
env -u GOOGLE_MAPS_API_KEY -u OPEN_CHARGE_MAP_API_KEY \
  REDIS_URL=redis://127.0.0.1:1/0 OSRM_URL=http://127.0.0.1:1 \
  python3 -m unittest discover -s services/platform/tests
node --experimental-strip-types --test tests/route-feasibility.test.mjs
```

The Node test command was checked with Node 22.11.0. The platform checks exercise mocks and local fixtures and require no live account.

## Project layout

| Path | Purpose |
| --- | --- |
| `app/`, `components/`, `lib/` | Next.js UI, shared types and API adapters |
| `data/` | Bundled station snapshot |
| `services/api_gateway/` | Frontend-facing API and telemetry |
| `services/data_service/` | Station catalog and lookup |
| `services/forecasting_service/` | Profile-based charging estimates |
| `services/routing_service/`, `services/platform/` | Route orchestration and shared domain logic |
| `services/ai/` | Legacy single-service engine and historical traffic-model code |
| `infra/` | Starter PostgreSQL/PostGIS schema |
