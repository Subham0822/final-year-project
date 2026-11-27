# VoltPath station catalog and Bengaluru–Bhubaneswar corridor

The default data service reads [stations.india.json](../data/stations.india.json). It contains 1,837 Open Charge Map (OCM) stations and 16 additional sites. Four public listings match existing OCM stations and add source IDs and evidence to those same rows. The supplemental evidence, station selection and OSRM measurements are recorded in [corridor.bengaluru-bhubaneswar.json](../data/corridor.bengaluru-bhubaneswar.json). The synthetic fixture remains available through `STATION_DATASET_PATH`.

## Rebuild and verify

From the VoltPath worktree, clone the public OCM export into a temporary directory and build the catalog. An existing checkout at the same revision can be used in place of the clone. The importer verifies the pinned India records and reference data against a SHA-256 hash. The output includes the pinned import reference time and a separate hash of the supplemental input.

```sh
ocm_dir="$(mktemp -d)"
git clone --filter=blob:none --sparse https://github.com/openchargemap/ocm-export.git "$ocm_dir"
git -C "$ocm_dir" checkout --detach 8e3bedca48ca94807d96b2f5e7ee02cffe63ae54
git -C "$ocm_dir" sparse-checkout set data/IN
python3 scripts/import_ocm_stations.py --source-dir "$ocm_dir/data/IN" --output "$ocm_dir/stations.india.json"
cmp "$ocm_dir/stations.india.json" data/stations.india.json
python3 -m pytest -q services/platform/tests
```

OCM data is attributed to its contributors. Preserve `sourceDataProviderId` and review the relevant provider license before redistributing a refresh. The active snapshot contains provider ID 1. [Pinned OCM export](https://github.com/openchargemap/ocm-export/tree/8e3bedca48ca94807d96b2f5e7ee02cffe63ae54) · [OCM data terms](https://www.openchargemap.org/about/terms)

## What the catalog represents

- Source IDs survive conservative deduplication. A record must match the location, address, operator, source reference, access, status and equipment details to collapse automatically. Ambiguous matches and distinct hardware remain separate. Existing IDs continue to resolve via `/stations/{station_id}`. The former bundled `stations.ocm.india.json` override resolves to the default when the old copy is absent.
- The India export is checked against its country code and a broad coordinate envelope. One OCM record is quarantined with its original coordinates and the reason. This check has limited precision near national borders.
- The original connector names and codes, rated power and quantities are stored in `equipment`. A site with missing connector information has an empty compatibility list. `totalPorts` is a model input that can be derived from plug counts. Two plugs on a shared charger can have a single simultaneous session, and the peak rating can be shared. Station-level `maxPowerKw` may be a fallback or the rating for a different plug at a multi-connector site.
- `catalogStatus` distinguishes historical operational states, temporary unavailability, planned sites, decommissioning and unknown state. `stationType` captures confirmed fixed supplemental sites and explicitly named mobile charging services. Remaining OCM site types are unknown. `liveStatus` is a compatibility field containing the historical OCM label. Supplemental stations use `catalogStatus: "listed"` and `isOperational: null`. The catalog declares `isRealtime: false`.
- `sourceUsageCost` holds source wording. A single parseable charge with an explicit unit gets separate amount, currency, unit and tax treatment fields. An unmarked currency in the India export is assumed to be INR. The original unit text is available, including where the importer interprets “unit” as kWh. Only energy rates enter `sourcePricePerKwh`. Ambiguous amounts and display prices from public locator pages leave it unset. The planning price remains an estimate where an energy rate is missing. Even a historical source rate with a stated unit may exclude tax, fees or discounts.

## Corridor review on 28 November 2026 India time

The ordered CCS2 listing chain measures **1,504.1 km** between Bengaluru and Bhubaneswar city-centre waypoints. The longest leg in the chain is **173.5 km** from Highway Star, Kolar, to Marasa Sarovar, Tirupati. With the Brahmapur listing, Ichchapuram to Brahmapur measures **44.0 km** and Brahmapur to Khordha **153.3 km**. Leaving out Brahmapur produces a **193.0 km** Ichchapuram–Khordha leg. The review found no second public CCS2 listing with sufficient evidence between those waypoints. The Maa Adishakti listing in Chatrapur provided a location without charger details.

Public-network listings establish listed connectors and power as of the review. Where the listing panel showed a placeholder 0 kW at Dion Automotives or DN Regalia, the BEE registry supplies the 25 kW CCS2 rating and coordinates. The Brahmapur CCS2 entry stays separate from the co-located OCM Type 2 entry. Same-day public access at the workshop remains unconfirmed. Nexus Esplanade publishes site hours of 10:00–21:00 local time. [Zeon Highway Star](https://zeoncharging.com/ev-charging-kolar-highway-star-46q5-gpq-vadagur-karnataka-india-563103) · [Statiq Marasa Sarovar](https://www.statiq.in/Marasa-Sarovar-Tirupati-Charging-Station-ev-charging-station-id-6764) · [Dion Automotives listing](https://www.statiq.in/tata-power-tml-dion-automotives-25kw-ev-charging-station-id-4164) · [BEE registry](https://www.beeindia.gov.in/WriteReadData/RTF1984/RTF-PDF-e1b78a871e013df5_1776149188.pdf) · [Nexus Esplanade](https://www.statiq.in/nexus-esplanade-charging-station-ev-charging-station-id-2054)

The optional substitutes include Murugan Idli Station near Highway Star, Ekante Bliss near Marasa Sarovar, GSR Vana Durga near Vijayawada, Nalam Appalaraju near Rajahmundry, Lakshmi Hyundai near Visakhapatnam and DN Regalia near Bhubaneswar. The manifest also records substitutes that use an adjacent stop already on the chain. Those provide less redundancy. Substituting Kavali for Ongole leaves a **236.7 km** leg to Krishna Volvo, so the planner must check the vehicle's energy budget and reserve against each leg. [Statiq Murugan Idli](https://www.statiq.in/statiq-x-tata-ev-murugan-idli-station-ev-charging-station-id-18111) · [Zeon Ekante Bliss](https://zeoncharging.com/ev-charging-tirupati-ekante-bliss-renigunta-road-517501) · [HPCL EV charging directory](https://www.hindustanpetroleum.com/pages/ev-charging)

The manifest contains the OSRM Route and Table URLs, directional backup distances, waypoint snap offsets and the timestamp. The largest snap offset was **147.8 m** at Hyundai Sampoorna Bhavan. Verify driveway access and the correct side of the divided road before using it. Reopen the recorded URLs to reproduce the requests. Distances use the service's OpenStreetMap snapshot and may change. [FOSSGIS routing service](https://routing.openstreetmap.de/) · [OSRM API](https://project-osrm.org/docs/v5.24.0/api/)

## Collecting actual availability, queues and rates

1. Obtain written permission and an operator-managed read-only interface for the selected networks, such as OCPI or a data-sharing export. Map each VoltPath site to the provider's location, EVSE and connector IDs. Store the source timestamp, retrieval time and freshness threshold. Record each EVSE's connector and simultaneous-session limits. Report observations as unknown when the feed is stale, the connector mapping is missing or a status cannot be interpreted. [OCPI specification](https://github.com/ocpi/ocpi)
2. Measure queue waits separately from EVSE availability. For consented test visits, record arrival at the queue, start of charging, abandonment and session end in local time with a UTC offset. Include time windows and venues, and report sample size, missing observations and the distribution of observed wait durations. Use the collection form only for the team and voluntary participants.
3. Collect effective rates from a dated operator quote or tariff response and, for a completed session, a redacted receipt. Store billed kWh, line-item prices, taxes, fees and discounts, effective date, charger and payment plan. Compute the realized INR/kWh only when both energy delivered and total were recorded. Keep minute, session and idle fees in their original units.
4. The demo dependency is operator or on-site confirmation of public access at Dion Automotives and an independent CCS2 fallback between Ichchapuram and Khordha. The production data dependency is a permitted provider feed or enough dated, consented field observations. Until then, expose the listing evidence and label availability, wait times and trip costs as model outputs where applicable.
