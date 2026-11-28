# Proposed corrections to the older VoltPath reports

Apply these edits when revising the Markdown interim report and regenerating the PDF. They describe the checkpoint at `3c506f9`. Both originals were reviewed and preserved, including the prototype screenshots. Refresh screenshots and evidence when the implementation branches have been integrated.

| Report location | Proposed edit |
| --- | --- |
| Section 1, Problem Identification (PDF p. 2) | Keep the project title and problem statement. Replace the claim that this work already integrates real-time decision-making with the **Prototype scope** paragraph below. |
| Section 2, Study of Existing Works and Feasibility (PDF p. 3) | Keep the related-work categories. Replace the prototype feasibility and scalability claim in the closing paragraph with **Architecture and data**. Describe the separated services as an architectural choice. Scalability would require a measured load test. |
| Section 3, Objectives and Methodology (PDF p. 4) | Keep the project objectives. Replace methodology items 2–5 with **Planning methodology**. Use **Architecture and data** in place of the seeded dataset and optional live integration description. |
| Section 4, Working Model (PDF pp. 4–5) | Use the planning and data wording below for the routing and forecasting bullets. Replace the six-test claim and the statement that different departures necessarily produce different recommendations with **Checkpoint evidence**. |
| Sections 5 and 6, Results and Conclusion (PDF p. 5) | Use **Results and next phase** below. Remove any implication of observed reliability improvement, lower charging cost or forecast accuracy. |
| Figures and references (PDF pp. 5–7 and Markdown placeholders) | Preserve existing figure content and identify it as prototype output. Caption the map “Route and charging-stop map.” A map can update in the app while the charger inputs remain a registry snapshot. Replace the unused `better-sqlite3` reference with the SQLite reference if the revised report discusses storage. |

## Current implementation addendum

The wording below preserves the older `3c506f9` checkpoint. For the current report, describe a bounded multi-stop planner with offline evidence for an itinerary requiring three compatible stops. The planner filters incompatible connectors, negative historical catalog flags and explicit closed, planned or unavailable catalog indications. A compatible station with unknown current operation can remain a planning candidate. Availability, queue and tariff values in route forecasts are simulated.

Use the current catalog counts of 1,853 stations, 1,802 historically flagged operational, 958 historical source energy rates and 895 estimated base rates. The 1,872 figure is the number of fetched OCM records. BPCL Balugaon is an equipment- and location-evidenced backup candidate whose public access and operation still need confirmation. Use the active platform services for charger evidence. The separate legacy `services/ai/` importer can default missing connectors to CCS2. [Current catalog and charger verification](station-data-and-corridor.md)

## Prototype scope

VoltPath AI is an intercity EV route-planning prototype for India. It evaluates candidate routes against vehicle and battery constraints, then ranks them using route distance, estimated travel time, expected charging wait and estimated cost. Time-dependent outputs illustrate how departure and projected charger-arrival times can affect the recommendation under the model assumptions.

## Architecture and data

The prototype uses a Next.js interface and Python FastAPI services for gateway access, station data, forecasting and routing. The checkpoint station catalog is a historical Open Charge Map India registry export imported on 25 August 2026. It contains 1,872 station records. Location, connector and registry status describe the source snapshot. A registry operational flag does not establish that a station is open or that a compatible port is free at the time of travel. The catalog includes both source-derived and estimated base rates. Time-adjusted charging prices, occupancy and queue times are simulated. Current charger operation, occupancy and tariffs require independently timestamped observations.

Redis supports caching when available. The gateway uses SQLite for local recommendations, selections and outcomes, and the checkpoint Compose configuration has no volume for gateway telemetry. The repository includes a starter PostgreSQL/PostGIS schema for later integration.

## Planning methodology

1. Use charger location, connector type and reachable battery range to select candidates.
2. Estimate occupancy, wait and price at the projected station arrival time with demand profiles and traffic assumptions. Use Google Routes or OSRM for available road estimates and identify heuristic geometry when used.
3. Generate direct, one-stop and two-stop routes in the checkpoint's primary planner. A separate bounded fallback can attempt longer charging chains. Validate reserve charge at the planned legs and destination.
4. Compare feasible candidates on the model's estimated time, cost, battery use and waiting time. Present the recommended route and alternatives with the relevant data-source labels.

## Checkpoint evidence

At checkpoint `3c506f9`, 68 platform regression tests and four frontend regression tests passed using offline fixtures. These checks cover aspects of battery and reserve math, provider fallback, time-of-day behavior and how the frontend displays feasible options. In a controlled forecast test, the same station received different simulated wait and price estimates at two India-time arrivals. A route can retain the same ranking as these estimates change. Local telemetry survived a new process using the same file. Refer to the [acceptance plan](acceptance.md) for test commands and remaining integration cases.

## Results and next phase

The viva demonstrates EV route generation, battery feasibility checks and route comparison using historical registry data and simulated charging estimates. An offline comparison on the bundled historical traffic-volume data found that the hour-only random forest performed about the same as an hourly average. This measures traffic volume for that dataset. Indian route performance and charger forecast accuracy still require local observations. The next phase will verify primary routes with three or more charging stops, carry source labels through the interface, test durable telemetry across container recreation and evaluate forecasts against recorded outcomes.

*Suggested SQLite reference for the revised report* [SQLite documentation](https://sqlite.org/docs.html).
