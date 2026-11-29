# Demo modes

Install dependencies once with `npm ci` and `python3 -m pip install -r services/requirements.txt`.
Run from the repository root. The launcher uses isolated ports 13000 and
18000–18004 by default and stops only the services it started when interrupted.

| Mode | One command | Road source in route UI | Limits |
| --- | --- | --- | --- |
| Saved approximate geometry | `bash scripts/run_demo.sh saved` | **Saved approximate geometry** | No external road-provider network. The bundled fixture derives waypoint lines from great-circle distance × 1.18 at 60 km/h; it is not a measured or archived OSRM road trace. Charger listings remain historical and live status is unknown. |
| Live public OSRM | `bash scripts/run_demo.sh live` | **OSRM · Unpinned** when a road response succeeds | Needs network access to `router.project-osrm.org`. If unavailable, the app gives an infeasible approximate preview for long trips. Public OSRM does not pin a graph version. |

Open the printed local URL and use **Find Routes**. The saved mode returns a
modeled route on the Bengaluru–Bhubaneswar corridor without external road calls.
Its geometry is approximate and should not be presented as an actual driveable
path. Set `DEMO_FRONTEND_PORT`, `DEMO_GATEWAY_PORT`, `DEMO_DATA_PORT`,
`DEMO_FORECAST_PORT`, `DEMO_ROUTING_PORT`, or `DEMO_OSRM_PORT` to select other
free ports before running either command. The saved fixture is committed at
`scripts/demo_osrm_fixture.py`; it reuses the deterministic response generator
in `services/platform/tests/offline_osrm.py`.
