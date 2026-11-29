#!/usr/bin/env bash
set -euo pipefail

mode=${1:-}
if [[ "$mode" != saved && "$mode" != live ]]; then
  echo "Usage: bash scripts/run_demo.sh saved|live" >&2
  exit 2
fi

cd "$(dirname "$0")/.."
if [[ ! -d node_modules ]]; then
  echo "Install frontend dependencies first: npm ci" >&2
  exit 2
fi
python3 -c 'import fastapi, uvicorn, numpy, pandas, sklearn' || {
  echo "Install Python dependencies from services/requirements.txt first" >&2
  exit 2
}

front_port=${DEMO_FRONTEND_PORT:-13000}
gateway_port=${DEMO_GATEWAY_PORT:-18000}
data_port=${DEMO_DATA_PORT:-18001}
forecast_port=${DEMO_FORECAST_PORT:-18002}
routing_port=${DEMO_ROUTING_PORT:-18003}
osrm_port=${DEMO_OSRM_PORT:-18004}
export API_GATEWAY_URL="http://127.0.0.1:$gateway_port"
export DATA_SERVICE_URL="http://127.0.0.1:$data_port"
export FORECASTING_SERVICE_URL="http://127.0.0.1:$forecast_port"
export ROUTING_SERVICE_URL="http://127.0.0.1:$routing_port"
export ROUTING_PROVIDER=osrm
export VOLTPATH_ENABLE_SIMULATION_INFERENCE=0
export MAPBOX_ACCESS_TOKEN=
export REDIS_URL=redis://127.0.0.1:16379/0
export VOLTPATH_TELEMETRY_DIR="$(mktemp -d "${TMPDIR:-/tmp}/voltpath-demo-telemetry.XXXXXX")"

pids=()
cleanup() {
  trap - EXIT INT TERM
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if [[ "$mode" == saved ]]; then
  export OSRM_URL="http://127.0.0.1:$osrm_port"
  export OSRM_DATA_VERSION=approximate-fixture-v1
  python3 -m scripts.demo_osrm_fixture & pids+=("$!")
  echo "Saved approximate geometry: loopback only; no road-provider network"
else
  export OSRM_URL=https://router.project-osrm.org
  unset OSRM_DATA_VERSION
  echo "Live public OSRM: road-provider network required"
fi

python3 -m uvicorn services.data_service.main:app --host 127.0.0.1 --port "$data_port" & pids+=("$!")
python3 -m uvicorn services.forecasting_service.main:app --host 127.0.0.1 --port "$forecast_port" & pids+=("$!")
python3 -m uvicorn services.routing_service.main:app --host 127.0.0.1 --port "$routing_port" & pids+=("$!")
python3 -m uvicorn services.api_gateway.main:app --host 127.0.0.1 --port "$gateway_port" & pids+=("$!")
./node_modules/.bin/next dev -p "$front_port" & pids+=("$!")
echo "Open http://127.0.0.1:$front_port"
wait "${pids[${#pids[@]}-1]}"
