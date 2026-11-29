# Measured Indian trips and charging sessions

## Gateway and frontend contract

The gateway keeps the request and original recommendation response together. Exported rows include the selected plannedRoute (including provider, objectives, stops and any provider/energy fields emitted), vehicle inputs, departureTime, plannedAt, plannedLegs, observation and legacy totals. Historical routes with no detailed legs expose ordered endpoints derived from the original stops. Missing ETA, raw provider time, energy and actuals stay unknown.

In Trip Feedback, select the route and opt in to per-leg measurements. Enter timestamps in India time and leave unmeasured fields blank. Mark test trips as synthetic. Each submission replaces the previous report for the selected recommendation and route. The form retains entered values while it stays open. Analytics displays “No matched measurements” for an unavailable error and preserves measured zeros.

| Field | Meaning |
| --- | --- |
| observation.consent, source, country | Boolean true, measured or synthetic, two uppercase country letters |
| observation.journeyId | Custodian-issued opaque, case-sensitive physical journey code. Use a new code per departure and reuse it across replans and retries. Use 1–128 ASCII letters, digits, underscores or hyphens. Omit it when identity is unknown. |
| observation.actualLegs[].legIndex | Zero-based position on the exact selected route |
| departedAt, arrivedAt | ISO timestamps with UTC offsets, departure from leg origin and arrival at leg destination, before queueing |
| departureSoc, arrivalSoc, batteryUsedKwh | SOC percent at those events and measured net battery energy used on the leg, if available |
| waitMinutes, billedKwh, billedInr | Queue until charging begins at this leg's destination, energy on receipt and total INR actually billed |
| actualTravelMinutes, actualChargingCost, actualWaitMinutes | Existing trip totals. Total elapsed time includes stop dwell. Sum cost/wait only when all relevant stops are known. |

The active planner stores `providerEtaVersion: 1` on route options. Each selected road leg records its source and raw duration in minutes in `providerDriveMinutes`. The planner adjusts OSRM durations with an hour-of-day heuristic and uses Mapbox fallback durations as supplied. A feasible route aggregates raw minutes whenever all legs have a supported duration, including mixed OSRM/Mapbox routes. A road-backed preview can retain the direct provider duration, and incomplete leg coverage gives a null aggregate. Older snapshots can lack the field or record Google as a historical source. `totalDriveMinutes` freezes the planner estimate separately. The existing benchmark includes eligible mixed routes. For provider-specific evaluation, report each homogeneous cohort separately and keep mixed itineraries as their own cohort.

## Which reports count

Submit the physical journey code in the existing outcome request, for example `"journeyId": "pilot-7d83505e"` inside `observation`. This is an illustrative code. Issue codes from the study log independently of route searches. One recommendation/route pair holds one replaceable report. Once explicitly linked, the pair rejects a different code. Use a fresh recommendation for another departure. A replacement with no code remains unclassified, and historical reports can be corrected when a custodian verifies their identity. No identity is inferred from route, time, driver or recommendation.

Every export row carries `evaluation.eligible` and `evaluation.exclusionReason`. Eligibility requires consent, measured Indian baseline travel, explicit completion and feasibility, a known journey code and a timestamped observation covering each planned leg exactly once. The saved plan must strictly precede the first actual departure. Each leg must have positive elapsed time, legs must be ordered without overlap, and final arrival must precede or equal feedback submission. Timestamps need offsets. Unknown chronology or feasibility excludes the report. Partial and legacy reports remain available in the export for inspection.

For each journey, the earliest otherwise eligible frozen recommendation supplies all metrics. Equal plan timestamps break ties by recommendation ID and route ID. This rule runs before filtering on holdout, provider availability or optional labels. All other eligible reports for that code carry `duplicateJourney`. Report one primary exclusion per row. Analytics exposes those counts under `tripEvaluation.excluded` and the unique eligible count under `tripEvaluation.eligibleJourneys`. Each metric separately counts pairs with both a prediction and measurement. A missing energy reading contributes zero **pairs** and retains a null value. The benchmark recomputes eligibility over the full export, then reports holdout and missing-baseline exclusions for the three-way comparison. Use the full export so all recommendations for each journey are represented.

## Field collection

1. Obtain a consenting Indian EV driver or fleet custodian who can follow a saved route and supply time-stamped dashboard or trip-computer readings. Record vehicle model year, trim, usable versus nominal capacity, payload/AC conditions and the source of the vehicle settings in the restricted study log. Freeze the plan before departure. Record the app version and prediction provider. Use a study ID held by the custodian for linking repeat trips.
2. At each leg boundary record local time with offset, odometer and SOC from the vehicle. Record measured battery consumption only if the vehicle reports it. A change in SOC multiplied by nominal capacity is an estimate. Record reroutes, unplanned stops, interrupted trips and missing readings separately. Complete the matched-trip form only for the original itinerary; retain deviations as incomplete reports.
3. Ask the driver for the matching itemised charging receipt or the operator for a consented session export giving the station, plug-in/start/end times, delivered kWh, billed INR and fee/tax breakdown. Obtain observed arrival/queue time separately from the driver or station arrival log. A receipt alone cannot establish queue duration. Preserve an observed zero for immediate service.
4. Keep the raw export and receipts under custodian-controlled access; the local field-study dataset includes precise endpoints, geometry and free text. Use pseudonymous study IDs, redact names, plates, billing accounts and home coordinates before sharing. Use isolated study storage until restricted access, consent withdrawal and the retention period are agreed with participants.
5. Recruit across peak/off-peak, weekdays/weekends, vehicle trims, stations and corridors. Log attempted trips, incomplete measurements and exclusions. A single consenting participant can validate the collection workflow. Claims about generalisation require independent participants/operators and later journeys across the intended deployment conditions.

## Reproduce the comparison

Choose and record the holdout start **before** inspecting outcomes. Reconcile journey codes against the custodian’s study log before exporting. Use earlier journeys for development. Reserve later journeys from unseen drivers or corridors separately for generalisation checks. Keep the test list, code commit, export hash and cutoff with each result. Run from the checkout with the gateway requirements installed.

```sh
python -m scripts.benchmark_trip_eta study-export.json --holdout-start 2027-01-01T00:00:00+05:30
```

The example cutoff is illustrative. On the same completed, opted-in Indian trips, score drive minutes against the sum of measured departure-to-arrival leg intervals. The three predictions are raw provider duration, planned road kilometres at a predeclared 40 km/h, and the frozen VoltPath drive estimate. The script reports matched trips, exclusion counts, MAE, median absolute error and signed bias in minutes. Charging and queue time belong to the separate end-to-end travel metric. Gateway totals report matched travel, cost and wait errors independently, including incomplete sets of optional fields. Leg metrics compare the same indexed leg and unit. Zero observations yields null error.

Keep Minnesota traffic-count and Belgian battery experiments in separate research reports. Their labels cannot validate Indian route ETA, queue, billing or energy. Synthetic fixtures exercise storage and scoring only. The canceled [20-usable-trip pilot](measured-trip-pilot-v1.md) is retained as a future protocol with a fixed journey split and a proposed energy-only holdout comparison; it has no participant results. The [later evaluation](ml-validation-plan.md#recruitment-and-split) is also a future protocol with separate recruitment and matched-count targets. Before any future training, review matched counts by driver, corridor, trim and station, disclose uncertainty (resample by driver or trip group), and require sustained improvements against both baselines on an untouched holdout. Underpowered groups and missing provider durations would leave comparisons inconclusive.

## Vehicle provenance

New entries in the separate measured-trip form require one of two pilot vehicle codes. Tata Nexon.ev MR (30 kWh) uses `tata-nexon-ev-30-india` and Tata Nexon.ev 45 uses `tata-nexon-ev-45-india`. The gateway rejects other values. Older records retain their original values. These capture codes identify the declared trim for the pilot.

At this checkpoint the UI starts with generic editable values of 75 kWh, 6.5 km/kWh, 200 kW and CCS2. These have no named trim. For one Indian example, Tata lists the Nexon.ev medium range at 30 kWh and the 45 variant at 45 kWh, with CCS2. Its quoted charging time specifies a test charger and SOC window. The 60 kW charger rating cannot establish sustained vehicle input power. Capture the exact trim document for each participant and measure trip efficiency separately. [Tata Motors Nexon.ev MR and 45 brochure](https://ev.tatamotors.com/content/dam/tml/ev/products/nexon/year-2024/ev/promoting-vc/brochure/nexon-ev-mr-and-45-brochure.pdf)

## Durability check

The gateway uses VOLTPATH_TELEMETRY_DIR (default .voltpath relative to its working directory). Compose mounts gateway_telemetry at /var/lib/voltpath including SQLite's WAL files. Preserve the named volume and Compose project name across recreations. A fresh volume starts empty. Existing host databases stay in their original location. The tests construct temporary legacy and new databases and read the submitted report in a second Python process.

```sh
python -m unittest services.platform.tests.test_measured_telemetry
docker compose config --quiet
```
