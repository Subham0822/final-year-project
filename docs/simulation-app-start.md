# Run trained Simulation mode locally

From the repository root, use a Python interpreter with the pinned packages in
`services/requirements.txt` and install the frontend dependencies with `npm ci`
if needed. On the reviewed Mac, the system `python3` already had the required
versions, including scikit-learn 1.5.2. Use a trusted local model release folder
containing `bundle.json`, `selection.json` and `models.joblib`. Joblib loading
executes serialized code.

Check whether this project's services are listening before starting another
copy. The default local ports are 3000 (app), 8000 (gateway), 8001 (data),
8002 (forecasting), and 8003 (routing).

```sh
lsof -nP -iTCP:3000 -iTCP:8000 -iTCP:8001 -iTCP:8002 -iTCP:8003 -sTCP:LISTEN
VOLTPATH_SIMULATION_BUNDLE=/Users/subhamrakshit/voltpath-ml-phase-artifacts npm run dev:all:simulation
```

The simulation script sets `VOLTPATH_ENABLE_SIMULATION_INFERENCE=1` on the
routing process. If the other project services are already running, stop the
existing routing process and run only its replacement in a terminal.

```sh
VOLTPATH_SIMULATION_BUNDLE=/Users/subhamrakshit/voltpath-ml-phase-artifacts npm run dev:routing:simulation
```

Open [VoltPath](http://localhost:3000) once the gateway and routing service
are ready. [Gateway health](http://127.0.0.1:8000/health) reports dependency
status. Each response's prediction basis reports whether that trip used
the trained model.

## Run the preset

1. In the trip planner, select **Simulation (trained model)** and click **Load
   Tirupati–Kavali preset**. The preset uses the frozen eastbound endpoint
   pins for Statiq Marasa Sarovar Tirupati Station and Kavali Police Fuel
   Station. The departure is 05:00 India time on 29 November 2026. The
   scenario uses 65% starting charge, a 42 kWh usable pack, 30 °C,
   100 kg payload, dry conditions and lowest charging cost ranking.
2. Click **Run Simulation**. **Trained simulation applied** indicates a
   bundle-backed result. Expand **Model provenance** for the version,
   source and metadata digest. **View Details** shows leg timestamps and
   the energy values used by the battery guard.
3. To compare departures, return to the trip planner and set departure to
   18:00 on the same date. Keep the other inputs fixed.

The preset uses the reviewed route via Hyundai Sampoorna Bhavan
(`statiq-8337`). The planner still uses the configured road routing and
station catalog for each request. A changed provider response, an offline
preview or an additional unsupported candidate can cause **Baseline demo
fallback**. Results show the reason and keep the deterministic comparison
pool. The app labels the queue estimate as a baseline demo wait when that
estimate is used in the trained timeline. Availability, tariff and charging
cost shown in Simulation mode describe the simulated scenario.

Use **Standard** for ordinary trip planning and **Baseline demo** for demo
estimates without requesting the model. To return to the default local startup,
restart with `npm run dev:all` and leave
`VOLTPATH_ENABLE_SIMULATION_INFERENCE` unset.
