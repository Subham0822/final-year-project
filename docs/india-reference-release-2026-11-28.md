# VoltPath India reference release 2026-11-28.1

Proceed with the Bengaluru–Bhubaneswar CCS2 planning prototype using dated station evidence, a replayable road estimate and an editable Tata Nexon.ev 45 preset. Hold all supervised targets. Leave live availability, waits, confirmed access and effective prices unknown. Treat predicted stop feasibility as conditional on access, charger operation, trip conditions and sufficient reserve.

The [source register](../data/india-source-register.2026-11-28.1.json) pins the input and output hashes, exact request URLs and redirects, UTC acquisition and review times, source rights, field classes and per-target decisions. The [evidence snapshot](../data/india-reference-evidence.2026-11-28.1.json) records observations from the downloaded files, route responses and derived sample profiles. The [vehicle preset](../data/vehicle-presets.india.2026-11-28.1.json) records the specification fields and editable assumptions. These versioned files are evidence inputs for review. The existing runtime catalog and supplement remain the pinned source inputs. The runtime has to consume the evidence explicitly before product behavior can reflect it.

## Corridor reconciliation

The two BEE download URLs returned **byte-identical** 7,942,286-byte PDFs, SHA-256 `f519218fa96a04f57b3c56e919a8045133e7df1307a77710cca0076ab25b6882`. The BEE index identifies the list as through 26 October 2025. PDF metadata dates creation to February 2026. That metadata and the April HTTP modification dates describe file handling. Individual inspection timestamps were absent. The 1,159-page table has CPO, CPO classification, location, coordinates, connector label, ratings and connector count. BEE's copyright policy allows accurate, attributed reproduction and excludes identified third-party material. The release uses limited listing facts and records the CPO/operator evidence separately. [BEE index](https://beeindia.gov.in/show_content.php?lang=1&level=2&lid=67&ls_id=345) · [Published list](https://beeindia.gov.in/WriteReadData/RTF1984/EV_PCS_Data_29277.pdf) · [BEE copyright policy](https://www.beeindia.gov.in/show_content.php?lang=1&level=1&lid=232&ls_id=379)

The row check used the committed pins and, where unavailable for an exclusion, the public locator pin. It scanned paired numeric columns across the PDF within **300 m** and reviewed names, operator, address and equipment for identity. A nearby record or even a shared pin alone leaves EVSE identity unresolved. Some PDF objects produced parser recovery warnings. The listed matched rows were checked against the relevant pages. No match means none qualified within this bounded pass. Statiq and Zeon restrict automated retrieval in their terms. Individual listing evidence below came from a bounded feasibility review and is recorded for source comparison only. Raw HTML and bulk reuse remain outside the release. [Statiq terms](https://www.statiq.in/termsandconditions-page) · [Zeon terms](https://zeoncharging.com/terms_and_conditions) · [Open Charge Map terms](https://www.openchargemap.org/about/terms)

Power figures are kW per listed charger/rating. A plug count is a count of listed plugs. Four shared-pin sites disagree on power (60 BEE versus 120 locator). Preserve both ratings and use neither as confirmed delivered power. BEE spells out CCS-II at some sites and prints generic CCS elsewhere. Compare the literal labels and retain the cited CCS2 listing where available.

| Corridor row | Operator / locator evidence | BEE check and decision |
| --- | --- | --- |
| `zeon-kolar-highway-star` | 4 CCS2, peak 120 | Pages 403 and 590 have different CPO/equipment about 49 m and 83 m away (Sharify and BPCL). Leave distinct. Retain Zeon reference. |
| `zeon-tirupati-ekante-bliss` | 2 CCS2, peak 24 | Page 8 has IOCL LEV AC about 104 m away. Leave distinct. |
| `statiq-6764` Marasa Sarovar | 2 CCS2 at 120 and 1 Type 2 at 22 | No BEE identity match. Retain listing. |
| `statiq-8337` Sampoorna | 2 CCS2 at 180 and 1 at 60 | No BEE identity match. Largest route snap, 148 m from the pin. Driveway remains unverified. |
| `statiq-8800` Kavali Police | 2 CCS2 at 120 | Page 24 exact pin, BPCL generic CCS, 2 at 60. Power disputed. |
| `zeon-ongole-guntur-chennai-hwy` | 2 CCS2, peak 120 | No BEE identity match. Retain listing. |
| `statiq-12187` Krishna Volvo | 2 CCS2 at 120 | Page 17 BPCL generic CCS listed about 128 m away at Nidamanuru. EVSE identity unverified. Leave distinct. |
| `statiq-8786` Vana Durga | 2 CCS2 at 120 | Page 14 exact pin, BPCL generic CCS, 2 at 60. Power disputed. |
| `statiq-10728` Motilal Rupchand | 2 CCS2 at 60 | No BEE identity match. Retain listing. |
| `statiq-12744` HPCL Nalam | 1 CCS2 at 30 | Page 3 Ather LEV DC about 74 m away. Leave distinct. |
| `statiq-11094` DSR Energy | 2 CCS2 at 120 | No BEE identity match. Retain listing. |
| `statiq-10750` Vizag Automobiles | 2 CCS2 at 120 | Page 18 exact pin, BPCL generic CCS, 2 at 60, plus separate 3 kW Bharat AC. Power disputed. |
| `statiq-8946` Lakshmi Hyundai | 2 CCS2 at 120 | No BEE identity match. Retain listing. |
| `statiq-12206` Kannevalasa | 2 CCS2 at 120 | Page 17 exact pin, BPCL generic CCS, 2 at 120. Page 19 has another BPCL listing about 6 km north. Leave it distinct. |
| `statiq-12217` Shanti | 2 CCS2 at 120 | Page 17 exact pin, BPCL generic CCS, 2 at 60, plus separate 3 kW Bharat AC. Power disputed. |
| `statiq-7126` Bhagabati | 1 CCS2 at 30 | Page 848 exact pin, BPCL generic CCS, 1 at 30. Access and operation unknown. |
| `statiq-2054` Nexus Esplanade | 2 CCS2 listed across two 60 kW chargers | No BEE identity match. Retain listing. |
| `statiq-18111` Murugan Idli | 4 CCS2 across two 240 kW chargers | No BEE identity match. Retain listing. |
| `statiq-4164` Dion, Ankuli | Direct read returned an unpopulated template. Historical reference remains. | Page 841 exact pin, Tata Power 25 kW CCS-II/CHAdeMO combo and two total plugs. Keep separately the Type 2 OCM entry and the unresolved, differently pinned 25 kW OCM record. A separate BEE Dion bypass row at 19.305687, 84.801336 lists Bharat DC-001 at 15 kW. Do not merge it. |
| `statiq-4176` DN Regalia | Direct read returned an unpopulated template. Indexed historical panel had 0 kW/₹0 placeholders. | Page 842 exact pin, Tata Power 25 kW CCS-II, two 7.4 kW Type II entries, separate 15 kW Bharat DC-001. Keep BEE-only DC-001 evidence. Page 843 Hotel Vivanta is distinct at 126 m. |
| `bee-bpcl-balugaon` / `ocm-479129` | Exact-pin OCM listing spells out CCS2. Independent operator EVSE identity unavailable. | Page 845 exact pin, BPCL generic CCS, 60 kW and two connectors. Retain as a backup candidate with unknown access, power sharing and operation. |
| `statiq-7130` Chatrapur, excluded | Site resolves and claims 24-hour access. No equipment panel in the direct read. Prior cached evidence listed 1 CCS2 at 30 and a fault. | Page 846 exact pin, BPCL generic CCS, 1 at 30. Keep exclusion from dependable planning. Current access and state unknown. |
| `statiq-7120` BP Ongole, excluded | 1 CCS2 at 30. Embedded status and error fields used different fault/disconnect labels. | Page 20 exact pin, BPCL generic CCS, 1 at 30. Preserve exclusion pending reliable state and access evidence. |
| `statiq-12559` Dattathreya, excluded | 2 CCS2 at 60. Embedded available and fault flags conflict. | No BEE identity match. Retain exclusion. Live state unknown. |
| `statiq-12108` Mango Hyundai, excluded | 2 CCS2 at 120. Fault annotation lacked a confirmed observation time. | No BEE identity match. Retain exclusion. Live state unknown. |
| `statiq-6950` Vijayawada Club, excluded | 2 Type 2 AC at 22, no listed CCS2. | No BEE identity match. Retain exclusion for the CCS2 DC chain. |

## Road baseline and route reserve

FOSSGIS OSRM responses were captured on 28 November 2026 against 16 stored corridor waypoints, forward and reverse, and the three-point Balugaon detour forward and reverse. The exact per-direction query, snap and raw drive seconds are in the snapshot. Each is a car-profile provider estimate and excludes dwell or charging. The API responses supplied no graph revision. The frozen replay reproduces those outputs offline without a route-provider call. [FOSSGIS routing](https://routing.openstreetmap.de/) · [OpenStreetMap copyright and ODbL](https://www.openstreetmap.org/copyright)

| Replay | Road km | Raw drive time | Longest leg |
| --- | ---: | ---: | ---: |
| Bengaluru → Bhubaneswar via corridor stops | 1,504.1 | 18 h 55 min | 173.5 km |
| Bhubaneswar → Bengaluru via reversed stops | 1,484.6 | 18 h 45 min | 178.5 km |
| Shanti → Balugaon → Bhagabati | 191.9 | 2 h 23 min | 112.2 km |
| Bhagabati → Balugaon → Shanti | 190.2 | 2 h 21 min | 111.1 km |

Geofabrik's [India snapshot dated 27 November 2026](https://download.geofabrik.de/asia/india/india-261127.osm.pbf) had a publisher MD5 of `65a1c203a43d1fef948ac62e8af75d16`. Its first 4 KiB were reachable via range. The full 1.72 GB extract, a local OSRM build and the profile hash were outside this check. A bounded [Balugaon OpenStreetMap sample](https://api.openstreetmap.org/api/0.6/map?bbox=85.203,19.745,85.212,19.753) was acquired (239,498 bytes, 438 nodes, 63 ways, six relations and 37 highway-tagged ways). All references from those ways to nodes are present. It covers a small viewport only. Attribute © OpenStreetMap contributors with the ODbL link, plus Geofabrik where its processing is used. The base commit also pins an explicitly heuristic offline fallback of `great-circle km × 1.18` and a local-hour speed band. That fallback provides no road snap or access evidence. [Publisher checksum](https://download.geofabrik.de/asia/india/india-261127.osm.pbf.md5) · [OpenStreetMap attribution](https://www.openstreetmap.org/copyright)

Tata's October 2026 brochure, PDF page 38, gives an advertised 45 kWh pack, CCS2, 489 km on MIDC Parts 1 + 2 and an estimated 40 minutes for 10–80% on a 60 kW charger under test conditions. Its actual usable capacity is unknown. With assumed **42 kWh usable**, **150 Wh/km**, an **80%** mid-trip departure and **15%** reserve, the maximum modeled leg is **182 km**. The longest eastbound and westbound legs arrive at **18.0%** and **16.2%** respectively in that scenario. At **180 Wh/km**, the maximum is **151.7 km** and both directions have legs over that limit. The Balugaon split fits both distances under those scenario inputs, conditional on reaching and using the station. No independent charger access, session or trip outcome has been established. [Tata Nexon.ev India brochure](https://ev.tata.cars/content/dam/tml/ev/products/nexon/year-2026/ev/promoting-vc/brochures/october/nexon-ev-brochure.pdf)

## Per-target release decisions

| Target | Proceed in the prototype | Public evidence and training decision |
| --- | --- | --- |
| Drive ETA | Use raw car-provider minutes or the explicit heuristic fallback. Keep time-band adjustments separate. | **HOLD.** A 32 KiB [Uber ZIP prefix](https://zenodo.org/records/10479336/files/uber.zip?download=1) yielded 219 complete Bengaluru 2019 ward/hour aggregate rows in the decoded 8 KiB prefix. CC BY-NC 4.0. Fields cover source/destination ward ID, hour, mean and spread of travel time. A 32 KiB [Delhi bus ZIP prefix](https://zenodo.org/records/21738157/files/july_19_corrected.zip?download=1) yielded a partial SQLite file with actual vehicle/route/trip IDs, lat/lng, speed and timestamp columns. It lacks a complete member, passenger-car mode and cleared rights. Neither source qualifies actual corridor passenger-EV drive boundaries. [Delhi transit terms](https://otd.delhi.gov.in/static/assets/terms-and-conditions.pdf) |
| Net pack energy and arrival SOC | Use the editable preset and sensitivity ranges. | **HOLD.** [Tata brochure](https://ev.tata.cars/content/dam/tml/ev/products/nexon/year-2026/ev/promoting-vc/brochures/october/nexon-ev-brochure.pdf) supplies specification/conditional test fields. No licensed linked Indian trip net pack kWh and start/arrival SOC sample was found. |
| Connector availability | Unknown. Preserve operator links. | **HOLD.** [EV Yatra](https://evyatra.beeindia.gov.in/) timed out. [Delhi Open EV](https://ev.delhi.gov.in/openev/) failed certificate validation. The [Delhi order](https://www.bsesdelhi.com/documents/73527/75029/Mandatory_EV.pdf) specifies registration, a data request, a private key for dynamic access and an authorization decision. Current locator responses lack independent, usable historical timestamps and reuse rights. |
| Queue wait | Unknown or a user-selected buffer. | **HOLD.** No public sample of paired arrival and service start, including zero waits, abandonment or failures. Delhi's request-gated database and IGC's invitation-only dataset store offered no such sample. [Delhi order](https://www.bsesdelhi.com/documents/73527/75029/Mandatory_EV.pdf) · [IGC terms of access](https://www.theigc.org/initiatives/data-and-tools) |
| Actual INR bill | Unknown or a user-entered quote, clearly marked. | **HOLD.** IGC describes session/payment holdings behind per-dataset approval. Delhi has a requested-access database. No released joined kWh and final receipt with tax/fees and usable rights. Neither locator figures nor regulatory supply prices are amounts paid. [IGC catalogue](https://www.theigc.org/initiatives/data-and-tools) · [Delhi order](https://www.bsesdelhi.com/documents/73527/75029/Mandatory_EV.pdf) |
| Charging transfer time | Give a conditional estimate for the stated SOC, power and taper scenario. | **HOLD.** The OEM point is an estimate under test conditions. Delhi and IGC produced no downloadable session with metered active start/end, kWh and applicable vehicle/EVSE information. [Tata brochure](https://ev.tata.cars/content/dam/tml/ev/products/nexon/year-2026/ev/promoting-vc/brochures/october/nexon-ev-brochure.pdf) · [IGC catalogue](https://www.theigc.org/initiatives/data-and-tools) |
| Station listing | Use the 21 dated corridor references, five retained exclusions and per-field caveats. | **GO for the scoped reference. HOLD** for bulk import or operating labels. The [merged Zenodo CSV](https://zenodo.org/api/records/18818786/files/EV_merged_India_full.csv/content) contained 1,547 rows and 1,203 distinct coordinate pairs as strings, with name/address, coordinates, encoded type and joined state/year counts. Deposit says CC BY 4.0. Mixed upstream rights and absent EVSE identity block production import. [BEE index](https://beeindia.gov.in/show_content.php?lang=1&level=2&lid=67&ls_id=345) |

The [source register](../data/india-source-register.2026-11-28.1.json) includes exact URL, byte scope, SHA-256 and receipt name for each acquired file and error for each failed request. Rights and field relevance were assessed separately. A partial ZIP checksum describes the downloaded range. No recorded outcome was promoted into training.

## Reproduce and verify

The [qualification helper](../scripts/qualify_india_reference.py) uses Python 3.10+ with PyMuPDF 2.2. It compares the pinned catalog and corridor inputs, checks the downloaded response hashes, reproduces the evidence and verifies coverage of all 26 adjudications. Raw material stays in the reviewer's local sample folder because of source rights, size and potential upstream metadata. Keep that folder private. Use matching `sampleFilename` files from the registered receipts. Mutable URLs can change, in which case a new acquisition belongs in a new release.

```sh
python3 scripts/qualify_india_reference.py /path/to/source-samples
python3 scripts/qualify_india_reference.py /path/to/source-samples --emit
```

For the bounded review on this machine the sample directory was `/Users/subhamrakshit/voltpath-india-reference-samples-2026-11-28`. The offline replay values are usable from the committed evidence even when those local raw files are unavailable. Runtime integration, full national data clearance, exact OSRM graph reproduction and on-site verification remain outside this evidence release.
