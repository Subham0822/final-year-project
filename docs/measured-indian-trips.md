# Measured Indian trips and charging sessions

## Gateway and frontend contract

The gateway keeps the request and original recommendation response together. Exported rows include the selected plannedRoute (including provider, objectives, stops and any provider/energy fields emitted), vehicle inputs, departureTime, plannedAt, plannedLegs, observation and legacy totals. Historical routes with no detailed legs expose ordered endpoints derived from the original stops. Missing ETA, raw provider time, energy and actuals stay unknown.

Turnip: extend RouteFeedbackPayload, the explicit allowlist in app/api/feedback/outcome/route.ts and the outcome form to forward an optional observation object. Require an affirmative opt-in before collecting measured fields. Carry the selected recommendationId and routeId through completion. Keep blank numeric inputs null, including queue time. Each submission replaces the entire report for this pair; prefill retained values for edits. Render null MAE as “No matched measurements” and show matchedOutcomeCounts per metric; true zero is a valid measurement. Keep fixture submissions marked synthetic.

| Field | Meaning |
| --- | --- |
| observation.consent, source, country | Boolean true, measured or synthetic, two uppercase country letters |
| observation.actualLegs[].legIndex | Zero-based position on the exact selected route |
| departedAt, arrivedAt | ISO timestamps with UTC offsets, departure from leg origin and arrival at leg destination, before queueing |
| departureSoc, arrivalSoc, batteryUsedKwh | SOC percent at those events and measured net battery energy used on the leg, if available |
| waitMinutes, billedKwh, billedInr | Queue until charging begins at this leg's destination, energy on receipt and total INR actually billed |
| actualTravelMinutes, actualChargingCost, actualWaitMinutes | Existing trip totals. Total elapsed time includes stop dwell. Sum cost/wait only when all relevant stops are known. |

Routing integration: emit raw providerDriveMinutes and routeSource (google or osrm) for the final selected waypoint sequence and totalDriveMinutes for the frozen VoltPath estimate. Provide ordered legs with distanceKm, durationMinutes, energyKwh, arrivalSoc and, where available at destination, waitMinutes and chargingCost. Keep the raw provider duration when a planner adjusts a duration. An identical heuristic/provider output is a tie. The checkpoint does not supply raw provider time on route options. Never substitute a heuristic or direct-route query for the chosen multi-stop provider estimate.

## Field collection

1. Obtain a consenting Indian EV driver or fleet custodian who can follow a saved route and supply time-stamped dashboard or trip-computer readings. Record vehicle model year, trim, usable versus nominal capacity, payload/AC conditions and the source of the vehicle settings in the restricted study log. Freeze the plan before departure. Record the app version and prediction provider. Use a study ID held by the custodian for linking repeat trips.
2. At each leg boundary record local time with offset, odometer and SOC from the vehicle. Record measured battery consumption only if the vehicle reports it. A change in SOC multiplied by nominal capacity is an estimate. Record reroutes, unplanned stops, interrupted trips and missing readings separately. Complete the matched-trip form only for the original itinerary; retain deviations as incomplete reports.
3. Ask the driver for the matching itemised charging receipt or the operator for a consented session export giving the station, plug-in/start/end times, delivered kWh, billed INR and fee/tax breakdown. Obtain observed arrival/queue time separately from the driver or station arrival log. A receipt alone cannot establish queue duration. Preserve an observed zero for immediate service.
4. Keep the raw export and receipts under custodian-controlled access; the current training export includes precise endpoints, geometry and free text. Use pseudonymous study IDs, redact names, plates, billing accounts and home coordinates before sharing. Use isolated study storage until restricted access, consent withdrawal and the retention period are agreed with participants.
5. Recruit across peak/off-peak, weekdays/weekends, vehicle trims, stations and corridors. Log attempted trips, incomplete measurements and exclusions. A single consenting participant can validate the collection workflow. Claims about generalisation require independent participants/operators and later journeys across the intended deployment conditions.

## Reproduce the comparison

Choose and record the holdout start **before** inspecting outcomes. Keep repeated submissions for one trip together and deduplicate physical trips across recommendations using the custodian's study log. Use earlier journeys for development. Reserve later journeys from unseen drivers or corridors separately for generalisation checks. Keep the test list, code commit, export hash and cutoff with each result. Run from the checkout with the gateway requirements installed.

```sh
python -m scripts.benchmark_trip_eta study-export.json --holdout-start 2027-01-01T00:00:00+05:30
```

The example cutoff is illustrative. On the same completed, opted-in Indian trips, score drive minutes against the sum of measured departure-to-arrival leg intervals. The three predictions are raw provider duration, planned road kilometres at a predeclared 40 km/h, and the frozen VoltPath drive estimate. The script reports matched trips, exclusion counts, MAE, median absolute error and signed bias in minutes. Charging and queue time belong to the separate end-to-end travel metric. Gateway totals report matched travel, cost and wait errors independently, including incomplete sets of optional fields. Leg metrics compare the same indexed leg and unit. Zero observations yields null error.

Keep Minnesota traffic-count and Belgian battery experiments in separate research reports. Their labels cannot validate Indian route ETA, queue, billing or energy. Synthetic fixtures exercise storage and scoring only. Before training, review matched counts by driver, corridor, trim and station, disclose uncertainty (resample by driver or trip group), and require sustained improvements against both baselines on the untouched holdout. Underpowered groups and missing provider durations leave comparisons inconclusive.

## Vehicle provenance

At this checkpoint the UI starts with generic editable values of 75 kWh, 6.5 km/kWh, 200 kW and CCS2. These have no named trim. For one Indian example, Tata lists the Nexon.ev medium range at 30 kWh and the 45 variant at 45 kWh, with CCS2. Its quoted charging time specifies a test charger and SOC window. The 60 kW charger rating cannot establish sustained vehicle input power. Capture the exact trim document for each participant and measure trip efficiency separately. [Tata Motors Nexon.ev MR and 45 brochure](https://ev.tatamotors.com/content/dam/tml/ev/products/nexon/year-2024/ev/promoting-vc/brochure/nexon-ev-mr-and-45-brochure.pdf)

## Durability check

The gateway uses VOLTPATH_TELEMETRY_DIR (default .voltpath relative to its working directory). Compose mounts gateway_telemetry at /var/lib/voltpath including SQLite's WAL files. Preserve the named volume and Compose project name across recreations. A fresh volume starts empty. Existing host databases stay in their original location. The tests construct temporary legacy and new databases and read the submitted report in a second Python process.

```sh
python -m unittest services.platform.tests.test_measured_telemetry
docker compose config --quiet
```
