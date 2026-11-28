# VoltPath viva acceptance plan

The reference checkpoint is `3c506f9` (`checkpoint/voltpath-before-multistop`). The evidence below describes that revision. Re-run the acceptance cases on a single integrated commit before using them as implementation evidence. Treat the viva as a progress checkpoint.

## Current implementation addendum

The sections below preserve checkpoint `3c506f9` and its test results. The current platform uses a bounded multi-stop charger search, with offline coverage for a route that needs three compatible stops. Its eligibility filter rejects incompatible connectors, historical negative catalog flags and explicit closed, planned or unavailable status indicators. An entry with unknown current operation can still be planned when the catalog and forecast support it. Operator observations, when configured, are evaluated for freshness in station detail. The planner uses catalog inputs and simulated forecasts, so route feasibility establishes modeled battery reachability only.

The bundled catalog has 1,853 rows, with 1,802 historical operational flags, 958 historical source energy rates and 895 estimated base rates. Balugaon has documented equipment and coordinates. Its use as an independent backup still depends on public access and operation checks. The legacy `services/ai/` importer defaults missing connector data to CCS2 and is outside the current platform verification. [Charger catalog and corridor evidence](station-data-and-corridor.md)

## Acceptance cases

| Area | Test and pass criteria | Checkpoint evidence |
| --- | --- | --- |
| Primary multi-stop planning | Use a fixed road and station fixture where every path with fewer than three stops fails reserve and an ordered chain of at least three compatible, distinct stops succeeds. Assert the successful chain is a selectable primary recommendation with fallback off. Check origin-to-stop connectivity, battery reserve at every arrival and at the destination, positive and bounded charging, and matching totals for drive, charge, wait and cost. Exercise direct, one-stop, two-stop, incompatible connector, disconnected corridor and unreachable low-SoC cases. | The primary search generates up to two stops. The separate fallback can attempt up to 18. Existing offline fallback and battery tests passed. Primary routing with three or more stops remains open. |
| Verified charger operations | Test fresh operator-reported operational, explicit out-of-service, missing status and stale status with a fixed clock. Keep the source, verification timestamp and reason visible. Exclude a verified closed station from feasible choices. For unknown and stale entries, verify the documented routing policy and UI warning. Check connector-level availability only when the source provides it. | The bundled snapshot contains source operational flags and timestamps. The checkpoint route search did not enforce those flags as station eligibility. Current operation and occupancy remain unverified. |
| Time of day | Hold trip, vehicle, station set and scenario constant. Compare off-peak and peak departures in India time. Verify equivalent UTC and India timestamps produce the same result, arrival crosses midnight correctly, and prior driving, waiting and charging affect subsequent stop estimates. Repeat to detect stale cache reuse across hours or scenarios. Assert estimates change in the controlled fixture and explain any ranking change. | The platform offset-equivalence test and the fixed station forecast probe passed. Multi-stop arrival propagation and cache behavior through the full app remain open. |
| Source labels | Exercise Google success, OSRM fallback, heuristic fallback and unavailable station fields. Verify API and UI show the actual road source and approximate geometry, distinguish route feasibility from fallback, and preserve station provenance through route details. A registry snapshot status is historical. A price with a source-derived base still carries the simulated label when time-adjusted. Show unknown for missing or unverified current status, occupancy or tariff. | Mocked provider and cache tests passed. Network metadata indicates historical data and a source-priced station still returned a simulated forecast. The UI provenance and gateway-to-UI cases remain open. |
| Telemetry durability | In an isolated integrated stack, submit a recommendation, selection and outcome via the gateway. Record the IDs. Recreate the gateway container with its persistent storage, then query analytics and training export for the same matched rows. Retry an outcome update and verify a single row with the latest values. Check that unknown route IDs and missing actuals cannot produce evaluation samples or zero-error claims. | Local SQLite rows survived a fresh Python process in the same directory. The checkpoint has no gateway volume for container-recreation persistence. Full API persistence and invalid-feedback behavior remain open. |
| Baseline model evaluation | Compare models on the same chronological holdout, keeping identical timestamps in one partition. Fit baselines on training rows only. Report sample counts and coverage per target, data origin and test period, and compatible metrics such as MAE/RMSE for wait, price or volume. For observed availability, define the event and use a classification metric suited to the class balance. Compare wait and tariff forecasts with simple historical or static baselines when independently observed labels exist. Keep simulated benchmark outcomes separate. | The offline traffic-volume comparison below is available. It measures the historical dataset only. Charger wait, occupancy, tariff and Indian route accuracy remain unverified. |

For end-to-end evidence, capture the integrated commit ID, sanitized request/response JSON and a screenshot for each demo case. Record environment, fixture source, timestamp and expected versus observed result. Use the browser UI and the Next.js adapter as well as the gateway. Use a disposable gateway data store so the acceptance fixtures cannot enter real analytics.

## Checkpoint checks completed

Run the platform and frontend commands in the [README](../README.md) from the repository root. Python 3.13 with the repository service dependencies passed **68 platform tests**. Node 22.11.0 with `--experimental-strip-types` passed **4 frontend tests**. Compose configuration listed **6 services** using `env -u GOOGLE_MAPS_API_KEY -u OPEN_CHARGE_MAP_API_KEY docker compose --env-file /dev/null config --services`. This checks configuration rendering without starting containers.

The following probes used the checkpoint catalog and a disposable SQLite file:

- `load_stations()` and `get_dataset_metadata()` returned 1,872 stations, including 1,851 with `isOperational == True` and 1,090 with `priceSource == "source"`. The catalog reports `isRealtime == False`.
- Call `forecast_station()` for `ocm-103746` with `parse_datetime()` and a 30-minute offset. On 30 November 2026, departures at 02:00 and 18:00 India time produced simulated waits of 15 and 59 minutes, and predicted ₹4.11/kWh and ₹5.75/kWh respectively. The 02:00 departure and 29 November at 20:30 UTC produced identical output. The `priceSource` value describes the base price.
- In a temporary working directory with the repo on `PYTHONPATH`, call `log_recommendation`, `log_selection` and `log_feedback` from `services.platform.telemetry` for one synthetic route. Submit actual travel minutes 100, then 105 for the same recommendation and route. In a second process using the same directory, `analytics_summary` returned counts of 1 recommendation, 1 selection and 1 outcome, and `training_dataset` returned 105 as the actual time. In a new empty directory, the recommendation count was zero. This checks file-backed behavior without a running gateway.

## Offline traffic-model comparison

The checkpoint training script sorts by time and uses an 80% row split. On the bundled CSV, the two boundary rows share the timestamp `2017-11-01 20:00:00`. The comparison below keeps all rows at that timestamp in the holdout and refits the traffic model in memory. No model artifact was changed. The training window contains 38,562 rows from 2 October 2012 through 1 November 2017 at 19:00. The holdout contains 9,642 rows through 30 September 2018.

| Method | MAE (traffic volume) | RMSE (traffic volume) | R² |
| --- | ---: | ---: | ---: |
| Training mean | 1,722.45 | 1,967.58 | −0.000008 |
| Training mean by hour | 646.21 | 953.15 | 0.765331 |
| Hour-only random forest | 646.21 | 953.21 | 0.765299 |

The random forest offered no measurable improvement over the hourly mean in this check. These results concern historical traffic volume from the bundled Metro Interstate dataset. Local travel-time and charger forecast accuracy require independent observations matched to the planned routes and forecasts.

Reproduce from the repository root using the Python service dependencies:

```sh
python3 - <<'PY'
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

path = "services/ai/data/traffic/Metro_Interstate_Traffic_Volume.csv"
data = pd.read_csv(path, parse_dates=["date_time"]).sort_values("date_time")
data["hour"] = data.date_time.dt.hour
cutoff = data.iloc[int(0.8 * len(data))].date_time
train = data.loc[data.date_time < cutoff]
test = data.loc[data.date_time >= cutoff]
model = RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=-1)
model.fit(train[["hour"]], train.traffic_volume)
print("train rows", len(train), "test rows", len(test), "cutoff", cutoff)
predictions = {
    "Training mean": np.repeat(train.traffic_volume.mean(), len(test)),
    "Training mean by hour": test.hour.map(train.groupby("hour").traffic_volume.mean()),
    "Hour-only random forest": model.predict(test[["hour"]]),
}
for name, pred in predictions.items():
    actual = test.traffic_volume
    print(name, mean_absolute_error(actual, pred),
          np.sqrt(mean_squared_error(actual, pred)), r2_score(actual, pred))
PY
```

## Integration handoff

Combine Turnip's routing changes, Sunny's data and model changes and Atlas's acceptance work on an integration branch. Run the offline checks, then the gateway and frontend workflows against that one revision. Verify that route source, station status, time basis and forecast labels survive both response caching and frontend mapping. Test gateway recreation against an isolated telemetry volume.

A live Google Routes smoke test requires a configured backend key when that provider is part of the demo. Local charger validation depends on access to time-stamped operator observations or actual trip outcomes, with permission to use them. An Open Charge Map refresh can supply newer registry metadata. It cannot establish live port occupancy or current operator prices on its own.
