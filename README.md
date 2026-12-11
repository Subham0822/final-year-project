# VoltPath AI

VoltPath AI is a final-year project prototype for planning intercity EV trips in India. It ranks routes using road distance, departure time, vehicle and battery constraints, compatible charging locations, and estimated charging costs and waits. The viva is a progress checkpoint. See the [acceptance plan and evidence](docs/acceptance.md) for the checks completed and the criteria still open.

## What the prototype supports

- A bounded search for direct and multi-stop routes. Feasibility depends on the vehicle, energy reserve on each road leg and compatible catalog coverage.
- A map and battery and charging estimates for the routes found within the search budget.
- OSRM road routing with optional Mapbox fallback. Normal planning requires verified provider roads; unavailable roads do not become a model recommendation.
- One Find Routes flow for entered city pairs: a trained directed-edge GNN predicts road-leg time and energy, battery and charging rules reject infeasible candidates, and a trained attention LSTM ranks the feasible routes. The models were tested on synthetic outcomes from a limited set of corridors; accuracy on arbitrary entered pairs has not been established.

## Data and estimates

| Output | Current prototype data |
| --- | --- |
| Charger location and connector | The data service reads a local JSON catalog. The catalog has 1,853 stations. It combines 1,837 stations retained from the pinned Open Charge Map India export with 16 additional public-listing stations. The 1,872 figure counts fetched OCM records before deduplication and quarantine. |
| Reported operational status | The catalog carries historical operational flags for 1,802 stations. Those entries reflect the registry snapshot. Current operator status, opening hours and compatible-port occupancy require separate verification. |
| Price | The catalog includes 958 base rates derived from historical listings and 895 estimated base rates. A valid posted quote or entered price takes priority; otherwise normal planning uses a disclosed ₹20/kWh assumption. |
| Available ports, wait and forecast price | Live availability is unknown in normal planning. Without a usable wait value, normal planning uses a disclosed 10-minute-per-stop assumption. These are not observed queues or current tariffs. |
| Road distance and time | OSRM and Mapbox can provide road geometry, distance and raw ETA. The GNN predicts planned driving time and energy on the discovered road graph. It does not receive live traffic observations in the normal flow. |
| Trip outcomes | The gateway writes recommendations, selections and submitted outcomes to local SQLite. Reported outcomes may support later evaluation when they can be matched to the original predictions. The Compose configuration mounts a named volume for gateway telemetry. |

The active data service uses `data/stations.india.json` or a file configured with `STATION_DATASET_PATH`. The legacy engine in `services/ai/` defaults missing OCM connector information to CCS2. The current charger-data verification covers the platform services, and the legacy engine is unsupported for charger-data validation.

### Source credits and reuse

- Charger listings: [Open Charge Map](https://www.openchargemap.org/) India export, © Open Charge Map contributors and named source providers, with [OCM terms](https://www.openchargemap.org/about/terms) and CC BY 4.0 attribution for user contributions. Each retained station keeps its source ID or URL. Third-party listing rights may differ.
- Equipment comparison: [Bureau of Energy Efficiency public charging list](https://beeindia.gov.in/show_content.php?lang=1&level=2&lid=67&ls_id=345), Ministry of Power, Government of India. The [BEE copyright policy](https://www.beeindia.gov.in/show_content.php?lang=1&level=1&lid=232&ls_id=379) calls for accurate, prominent attribution and excludes third-party material. The repository uses limited factual comparisons, not a redistributed PDF.
- Roads: © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), data under ODbL 1.0. Live route estimates come from the [public OSRM service](https://router.project-osrm.org/) when available; the reference corridor also cites [FOSSGIS routing](https://routing.openstreetmap.de/). Offline fixture geometry is generated and approximate, not OSM road geometry. Geofabrik is credited in the [reference evidence](docs/india-reference-release-2026-11-28.md) where its processed extract is discussed.
- Published EV road-test figures in `data/reference_trips.csv` are attributed per row to [Autocar India](https://www.autocarindia.com/) and [Team-BHP](https://www.team-bhp.com/). They are comparison references, not training observations. The India simulation training rows are generated synthetic scenarios; their public input receipts and rights review are in the [source register](data/india-source-register.2026-11-28.1.json). Other reviewed public datasets were not imported for production training.

## Run the app locally

Clone the repository, install Node.js and Python 3.11+ locally, then install the frontend dependencies with `npm ci` and the Python dependencies with `python -m pip install -r services/requirements.txt -r services/ai/deep_routes/requirements.txt` from the repository root. Run `npm run dev:all` once to start the frontend and four services together. The frontend serves on port 3000 and the gateway on port 8000; a second launch fails instead of taking another port. Development uses `.next-dev`, separate from the `.next` production build directory. Set `API_GATEWAY_URL` if the gateway uses another address. The model checkpoints, station snapshot, frozen public inputs, package lockfile and dependency lists are committed; teammates do not need a separate ZIP or retraining run. Internet access to a road provider is needed for normal live routes. See the [normal neural planner contract](docs/normal-neural-planner-2026-12-11.md) and [model/data audit](docs/model-data-and-demo-audit-2026-12-11.md) for serving scope and synthetic-only evaluation.

Copy `.env.example` to a local `.env` for optional configuration. Each teammate must supply their own `GEMINI_API_KEY` to obtain Gemini-written route explanations; without it, the app uses a local fact-based explanation. `MAPBOX_ACCESS_TOKEN` is optional for the road-provider fallback. Keep `.env` private; it is intentionally ignored by Git. Python/Node packages, local telemetry, build outputs, and any personal API keys are installed or created locally rather than stored on GitHub.

For one-command presentations, use the [saved approximate or live public OSRM demo modes](docs/demo-modes.md).

The normal Trip Planner uses the GNN and LSTM for entered pairs when provider and charger coverage allow it. A separate research endpoint retains frozen named-corridor experiments; it is not the normal route flow. Route Options sends returned feasible route facts to Gemini for a short, checked comparison when a key is configured. Gemini cannot change the model-selected route.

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

### Optional Mapbox fallback

OSRM is the primary road provider. Set the backend-only `MAPBOX_ACCESS_TOKEN` for fallback routing. Without a usable road response, routes show approximate preview geometry. Use `ROUTING_PROVIDER=offline` for previews with no network calls. See `.env.example` for provider configuration.

## Health checks and tests

- Gateway health is at `http://127.0.0.1:8000/health` and the frontend adapter health is at `http://localhost:3000/api/health`. Check the reported dependency statuses.
- The gateway serves `POST /route/recommend`, `GET /stations/nearby` and `GET /forecast/station/{id}`. See the [gateway API schema](docs/openapi.gateway.json) for request shapes.
- From the repository root, run the platform and frontend regression suites:

```sh
python3 -m pytest services/platform/tests services/ai/tests tests
python3 -m scripts.check_multistop
node --experimental-strip-types --test tests/*.test.mjs
npx tsc --noEmit
```

The Node test command was checked with Node 22.11.0. The platform checks exercise mocks and local fixtures and require no live account. Install pytest and the dependencies in `services/ai/requirements.txt` to run the legacy AI tests.

## Run the India simulation and training

From the repository root with Python 3.11+ and the dependencies in
`services/ai/requirements.txt` installed:

```sh
python -m services.ai.simulation.pipeline run --output .voltpath/india-simulation-v2
```

Use `generate`, `validate`, or `train` in place of `run` to run an individual stage.
Generation accepts a JSON `--config`. Use a fresh directory for each new run.
The manifest records the public reference inputs and hashes. Generated labels
and model reports carry `label_source: synthetic_simulation`. Drive and station
rows for the same scenario share a split. The report records each target's
validation-based predictor choice and a separate final test score. See the [simulation workflow](docs/india-simulation-ml.md)
for the fields, assumptions and outputs.

The v2 artifacts stay under the chosen output directory. The checked-in v3 regional bundle is available for explicitly enabled simulation inference; normal planning does not load it automatically. Its training inputs, coverage limits and synthetic holdout metrics are documented in [the regional model release](docs/india-regional-simulation.md). Synthetic holdout scores do not establish field accuracy. The canceled 20-trip pilot is retained as a [future protocol](docs/ml-validation-plan.md); no participant trips or measured model evaluation have been completed.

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
