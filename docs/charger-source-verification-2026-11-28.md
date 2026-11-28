# Bengaluru–Bhubaneswar charger source verification

Public-source checks ran on **28 November 2026, 09:46:45–09:50:49 UTC (15:16:45–15:20:49 India time)** against the catalog at `aa533fd`. These are review times. Where a result came from a cached locator page, its crawl age is given separately if it affects interpretation. The BEE equipment registry rows do not supply an inspection timestamp, gate hours, charger status, or tariffs. [Existing corridor review](station-data-and-corridor.md) · [Corridor manifest](../data/corridor.bengaluru-bhubaneswar.json) · [BEE equipment registry][bee]

**Balugaon is the strongest independently operated backup candidate for Dion Automotives.** A BEE row confirms BPCL equipment at the exact coordinates already in VoltPath. The 60 kW site splits the Ichchapuram–Khordha route into 112.2 km and 79.6 km legs. The open questions are current public access, EVSE identity and whether the charger can deliver a session. Chatrapur has enough equipment evidence to correct the exclusion note, with a cached fault indication and no current operational confirmation.

## Dion Automotives, Brahmapur

| Source checked | Supported fields | Open questions |
| --- | --- | --- |
| [BEE equipment registry][bee], Tata Power / Odisha / Ganjam / Brahmapur, search `19.298988` | Ankuli outlet near 7RXJ+MM4, **19.298988, 84.831762**, 25 kW CCS-II + CHAdeMO combo, two connectors in the registry. The column containing “Private” is headed Govt/Private and describes the operator category. | Concurrent charging and allocated power for each gun are unknown. Entry hours and public access require separate evidence. |
| [Statiq station 4164][dion] and [alternate URL for the same ID][dion-alt] | A populated indexed version, reported as crawled three weeks earlier, described the Ankuli site as public and listed 24-hour access. The reopened pages rendered blank access/hours and an undefined station template. The prior manifest also recorded a 0 kW placeholder. | Keep public/24-hour as a dated locator claim. The current rendered pages did not substantiate it. The zero figure carries no equipment evidence. |
| [Dion dealership contact page][dion-host] and [Tata Power EZ Charge][tata] | Dion lists a Berhampur showroom at Plot 643/4557, NH5 Bypass Road, Ambapura, and publishes general sales hours. Tata Power describes public charger discovery, status and pricing in EZ Charge. | The dealership page gives no charger gate policy, and the accessible Tata Power locator text supplied no station-specific record for Ankuli. Confirm exact driveway, after-hours entry, non-Tata and non-service-customer access, and app/payment requirements directly with the host and Tata Power for the Ankuli pin. |

Keep the 25 kW DC listing `statiq-4164` distinct from the historical 7.4 kW Type 2 `ocm-479107`, whose pin is about 20 m away. Keep `ocm-479117` (alias `ocm-479207`) separate too. That record has a Dion bypass-road address and a similar 25 kW CCS2/CHAdeMO configuration, but its pin at 19.315211, 84.858144 is about 3.3 km from the BEE Ankuli pin. The underlying OCM entries were verified in the source on 1 March 2026. Require Tata Power's location and EVSE IDs, or direct confirmation of both pins, before treating the second DC record as an independent site or merging it. The [Tata Motors announcement for Dion in Samantarapur][tata-press] describes a Bhubaneswar site. [Pinned OCM India records][ocm]

## Ichchapuram–Khordha backup candidates

| Candidate | Primary evidence | Proposed catalog action and remaining check |
| --- | --- | --- |
| **BPCL Balugaon**, `ocm-479129` (alias `ocm-479219`) | BEE BPCL row for AT/PO Balugaon on NH-5, **19.749316, 85.207598**, 60 kW charger and connector rating, two connectors. BEE calls this connector `CCS`. The exact-match OCM row resolves the CCS2 label and also records two plugs. [BEE registry][bee] · [Pinned OCM India records][ocm] | Attach the BEE row as additional equipment and location provenance to `ocm-479129`. Preserve the alias and label BPCL as the operator supported by BEE. Keep two listed plugs and unknown simultaneous capacity. Add to backup candidates as **registry-confirmed equipment, access and operation unverified**. Obtain BPCL eDrive location/EVSE IDs, public hours, connector standard, latest charger state and access from the correct carriageway before treating it as a dependable stop. The [BPCL eDrive web page][bpcl-web] returned HTTP 403 in this check. The [operator's app listing][bpcl-app] describes availability search but supplied no Balugaon record. |
| **BPCL Maa Adishakti, Chatrapur**, `statiq-7130` | [Statiq 7130][maa] equipment panel shows one **30 kW CCS2** and the page labels the site public/24 hours. The same cached view, reported as crawled about seven months earlier, showed the connector faulted and the nearby card unavailable. BEE has a matching BPCL NH-5 Chatrapur row at **19.347100, 84.957948**, CCS, 30 kW, one connector. The identity match is based on locality, road, operator context and equipment. [BEE registry][bee] | Replace the manifest's “no charger or connector details” reason with the equipment evidence and dated status caveat. Retain exclusion from dependable backups pending a fresh operator or site check. [Alias-like Statiq station 4182][maa-other] showed an unpopulated template, so hold it as an unresolved association without counting another site or EVSE. |
| **BPCL Jagannathpur, Jankia and Dalaiput** | The same BEE registry lists 60 kW CCS and two connectors each at **19.323519, 84.869240**, **20.047727, 85.532615** and **20.151610, 85.602813** respectively. Jagannathpur is listed on NH-5, Jankia and Dalaiput on NH-16. [BEE registry][bee] | Keep as registry leads. No station-specific operator cross-check, road snap, access or fresh equipment state was established here. |
| **ZECONEX Balugaon** | The developer describes a site under development near Solari Railway Station and Hotel Samuka, with planned 120 kW dual-gun CCS2 equipment. [Project page][zeconex] | Keep as proposed and separate from the BPCL Balugaon pin. Revisit after commissioning evidence. |

The BEE E Mobility page links a separately named [26 October 2025 public charging PDF][bee-other]. Its available text did not return Balugaon, Chatrapur or Ankuli, and reopening it through the index returned an extraction error. The checks above rely on the BEE equipment PDF cited per row. That PDF's relevant rows give no per-site inspection date. [BEE E Mobility index][bee-index]

### Routed distances

OSRM car routing used the manifest's Shanti and Bhagabati endpoint pins and the BEE middle waypoint. These are one-way modeled road distances from the listed pins. The waypoint snap measures proximity to the route network. Public entry, driveway approach and physical accessibility remain unverified.

| Variant | Checks (UTC) | Legs (km) | Middle waypoint snap |
| --- | --- | --- | --- |
| [Direct][osrm-direct] | 09:49:01 | 193.0 | — |
| [Via Balugaon][osrm-balu] | 09:49:03 | 112.2 + 79.6 | 15.5 m |
| [Via Chatrapur][osrm-chat] | 09:49:01 | 57.7 + 141.3 | 2.4 m |

The quickest route via Balugaon was slightly shorter than the direct query's quickest route. OSRM optimizes travel time, so the selected roads may differ. Treat the two routed legs as separate energy checks for the selected vehicle and reserve. This check did not recalculate the rest of the corridor.

## Representative checks across the corridor

| Site | Location, access and equipment evidence | Proposed correction or open field |
| --- | --- | --- |
| **Highway Star, Kolar**, `ocm-308879` | Zeon lists a public, 24-hour station at 46Q5+GPQ Vadagur with four CCS2 points and 120 kW peak. Its directions target **13.1388375, 78.2093594**. [Zeon station][zeon] · [Zeon directions target][zeon-pin] | The operator list corroborates four plugs. The active OCM row records two equipment groups with quantity two each but stores a source port count of two. Preserve both source values and confirm simultaneous EVSE count and power sharing before changing a capacity field. OCM's historical `21.9/kWh` text is not a verified present tariff. |
| **Marasa Sarovar, Tirupati**, `statiq-6764` | Statiq lists the driveway on Karakambadi Road, public/24-hour access, one 120 kW DC unit showing two CCS2 plugs and one 22 kW Type 2 AC point. [Statiq station][marasa] | Equipment panels support the manifest. The generic station summary displayed zero AC/DC chargers despite the populated equipment panels. Use the panels as listing evidence and leave simultaneous power unknown. |
| **HPCL Nalam Appalaraju, Rajahmundry**, `statiq-12744` | HPCL SAP **41051862** names Axonify, 30 kW, Y Junction, and **17.01214, 81.78225**, about 1.3 m from the manifest pin. Statiq lists one 30 kW CCS2, public and 24 hours. [HPCL EV directory][hpcl] · [Statiq station][nalam] | The connector panel said charging while the station card said available. Neither had an observation timestamp. Preserve the source split and leave live availability unknown. |
| **Shanti, Ichchapuram**, `statiq-12217` | The address lists Jadupudi, Kanchili Mandal, Srikakulam, with two CCS2 plugs on a 120 kW unit and 24-hour listing. The city heading says Vizag. [Statiq station][shanti] | Keep Ichchapuram/Jadupudi for the stop instead of taking the city heading literally. The pin used for routing came from the existing manifest. |
| **Bhagabati Highway, Khordha**, `ocm-479253` / `statiq-7126` | Statiq's 30 kW CCS2 panel and 24-hour public listing support the existing evidence. The pin used for routing came from the manifest. [Statiq station][bhagabati] | The OCM status and locator state lack fresh EVSE evidence. Confirm the payment network and entry for the route direction before relying on the facility. |
| **Nexus Esplanade, Bhubaneswar**, `ocm-479276` / `statiq-2054` | Statiq lists Unit 32, 721 Puri–Cuttack Road, two separate 60 kW units with one CCS2 plug each and site hours **10:00–21:00**. [Statiq station][nexus] | Preserve site hours even if cached connector badges show available. The two display prices carry no effective date or billing terms. |
| **DN Regalia, Bhubaneswar**, `ocm-479261` / `statiq-4176` | At **20.240903, 85.758056**, BEE lists one 25 kW CCS-II, two 7.4 kW Type II AC rows and one 15 kW Bharat DC-001 row. Statiq lists one CCS2 and two Type 2 connectors, each with a zero-power and zero-price placeholder, and a public/24-hour claim. [BEE registry][bee] · [Statiq station][dn] | Fill `sourcePowerKw: 7.4` for the two Type 2 plugs in the supplemental evidence and cite the BEE rows. Record the 15 kW Bharat DC-001 as separate BEE-only equipment evidence pending current equipment confirmation. Verify mall parking access and actual public hours. |

## Active catalog and fixture inventory

Counts below come from the files at `aa533fd`. The bundled default is a seeded, historical catalog. The station service can choose a different file via `STATION_DATASET_PATH`. [Service catalog loader](../services/platform/repository.py)

| Input | Observed coverage |
| --- | --- |
| [India catalog](../data/stations.india.json) | 1,853 active rows, comprising 1,837 OCM and 16 added public listing rows. 1,672 have connector info, 1,480 list CCS2, and 1,772 have source power. 1,802 carry historically operational labels. 958 have a source energy-rate value and 895 use estimated pricing. Historical labels and prices are unsuitable as current readings. |
| [Pinned OCM export][ocm-rev] | 1,872 fetched OCM records, 34 duplicate records recorded by the importer and one quarantined coordinate outlier `ocm-301542`. The pinned import reference is `2026-08-25T09:24:57.136907Z`. The 1,837 retained OCM `sourceVerifiedAt` values range from `2017-09-10T11:46:00Z` through `2026-04-20T11:07:00Z`. OCM detail pages for 479129 and 479107 could not be opened in the public text view, so OCM facts here use the repository's pinned import. |
| [Corridor supplement](../data/corridor.bengaluru-bhubaneswar.json) | 20 dated public listings. Four augment existing OCM IDs and 16 add rows. The previous checks were `2026-11-27T19:02:36Z` or `19:06:02Z` (28 November India time). These review times describe source listing evidence only. |
| [Synthetic station fixture](../data/stations.synthetic.json) | 69 stations across 13 states and union territories, including 8 in Karnataka, 3 in Andhra Pradesh and 5 in Odisha. Use for fixtures via the environment override. Simulated sites and values carry no corridor evidence. |

## External requirements for live availability and tariffs

- **Dion gate and backup access.** Tata Power EZ Charge and Dion must confirm the Ankuli EVSE, correct driveway, gate hours and whether public, non-Tata and non-service visitors can initiate a session. BPCL eDrive and the Balugaon outlet must confirm the mapped EVSE is usable and publicly accessible from the planned direction. A same-day operator reading or a timestamped on-site check would establish the sampled state. Chatrapur requires the same site confirmation plus a fresh status check because of the cached fault marker. [Tata Power charger guide][tata-guide] · [BPCL eDrive app][bpcl-app]
- **Availability feed.** Obtain written permission from Tata Power EZ Charge and BPCL eDrive for those networks, plus Statiq, Zeon and HPCL/Axonify as needed for their selected sites. Request issued read-only access to OCPI Locations/EVSE status and Tariffs or equivalent documented exports. Confirm each operator's interface version, data coverage, update cadence, redistribution rights and support contact. Require the operator/party, location ID, EVSE ID and connector ID, connector standard and power limits, EVSE status with source time, and timestamped retrieval. Preserve EVSE-level granularity when plugs share one charger. Apply the station service's five-minute freshness cutoff to availability and report unknown for stale or unmapped observations. No actual connector-status feed was inspected. Tata Power reports OCPI-based fleet integration, which establishes an integration precedent. [Tata Power FY25 annual report][tata-report] · [OCPI specification][ocpi]
- **Effective tariffs.** Require a tariff ID linked to the connector, currency, billing dimensions and steps, effective interval, user/roaming plan, taxes, session or time/idle charges and applicable discounts. A dated operator quote or redacted session receipt can fill an individual evidence gap. The rate computed from a receipt requires billed kWh and the total. Public price badges and zero placeholders do not establish applicable tariffs. [Tata Power EZ Charge][tata] · [OCPI specification][ocpi]
- **Queue waits.** A free or occupied EVSE state supplies no queue length or wait duration. A permitted queue feed or field observations with arrival, charging start or abandonment, and timestamps are required for measured waits. [Existing observation and collection guidance](station-data-and-corridor.md#collecting-actual-availability-queues-and-rates)

[bee]: https://www.beeindia.gov.in/WriteReadData/RTF1984/RTF-PDF-e1b78a871e013df5_1776149188.pdf
[bee-index]: https://beeindia.gov.in/show_content.php?lang=1&level=2&lid=67&ls_id=345
[bee-other]: https://beeindia.gov.in/WriteReadData/RTF1984/EV_PCS_Data_29277.pdf
[dion]: https://www.statiq.in/tata-power-tml-dion-automotives-25kw-ev-charging-station-id-4164
[dion-alt]: https://www.statiq.in/Tata-Power--TML-Dion-Automotives-%2825kw%29-ev-charging-station-id-4164
[dion-host]: https://www.dionautomotives.com/contact-us/
[tata]: https://www.tatapower.com/ezcharge
[tata-press]: https://www.tatamotors.com/press-releases/tata-motors-and-tata-power-install-high-speed-ev-charging-stations-in-bhubaneshwar-and-cuttack/
[tata-guide]: https://www.tatapower.com/blogs/how-to-use-tata-power-ez-charge-app-for-ev-charging
[tata-report]: https://www.tatapower.com/company-financials/annual-reports/106AnnualReport-2024-25.pdf
[ocm-rev]: https://github.com/openchargemap/ocm-export/tree/8e3bedca48ca94807d96b2f5e7ee02cffe63ae54
[ocm]: https://github.com/openchargemap/ocm-export/tree/8e3bedca48ca94807d96b2f5e7ee02cffe63ae54/data/IN
[bpcl-web]: https://www.bharatpetroleum.in/our-businesses/fuels-and-services/edrive
[bpcl-app]: https://play.google.com/store/apps/details?hl=en-IN&id=com.edrive.bpcl
[maa]: https://www.statiq.in/2002584-MAA-ADISHAKTI-FILLING-STATION-ev-charging-station-id-7130
[maa-other]: https://www.statiq.in/BPCL--MAA-ADISAKTI-ev-charging-station-id-4182
[zeconex]: https://zeconex.in/balugaon-ev-charging-station.html
[osrm-direct]: https://routing.openstreetmap.de/routed-car/route/v1/driving/84.619084,19.029866;85.726762,20.223621?overview=false&steps=false&alternatives=false
[osrm-balu]: https://routing.openstreetmap.de/routed-car/route/v1/driving/84.619084,19.029866;85.207598,19.749316;85.726762,20.223621?overview=false&steps=false&alternatives=false
[osrm-chat]: https://routing.openstreetmap.de/routed-car/route/v1/driving/84.619084,19.029866;84.957948,19.347100;85.726762,20.223621?overview=false&steps=false&alternatives=false
[zeon]: https://zeoncharging.com/ev-charging-kolar-highway-star-46q5-gpq-vadagur-karnataka-india-563103
[zeon-pin]: https://www.google.com/maps/dir/?api=1&destination=13.1388375%2C78.2093594
[marasa]: https://www.statiq.in/Marasa-Sarovar-Tirupati-Charging-Station-ev-charging-station-id-6764
[hpcl]: https://www.hindustanpetroleum.com/pages/ev-charging
[nalam]: https://www.statiq.in/HPCL-Nalam-appalaraju-ev-charging-station-id-12744
[shanti]: https://www.statiq.in/shanti-filling-station-ev-charging-station-id-12217
[bhagabati]: https://www.statiq.in/2002422-BHAGABATI-HIGHWAY-SERVICE-STATION-ev-charging-station-id-7126
[nexus]: https://www.statiq.in/nexus-esplanade-charging-station-ev-charging-station-id-2054
[dn]: https://www.statiq.in/Tata-Power--DN-Regalia-Mall-%2825kw%29-ev-charging-station-id-4176
[ocpi]: https://github.com/ocpi/ocpi
