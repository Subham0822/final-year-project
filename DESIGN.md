# VoltPath AI — Design rules

Status: DESIGN.md and style tile approved. Trip Planner and Route Options authorised 30 November 2026.
Source: Subham Rakshit's brief in this conversation. These rules apply to every page.
Product name: VoltPath AI. Rename all user-visible VoltWay text; internal components/voltway paths remain unchanged.

## Palette — Teal Ink (decided)

| Token | Value | Use |
| --- | --- | --- |
| Ink | #0E1B1A | Header, headings, primary text |
| Teal | #0F766E | Buttons, links, selected route, key accents; the main accent |
| Mint | #5EEAD4 | Accent on dark backgrounds only |
| Page background | #F4F6F3 | Page canvas |
| Surface | #FFFFFF | Cards and panels |
| Border | #DCE3DF | Thin borders |
| Muted text | #4B5A58 | Secondary text |
| Amber / caution background | #B45309 / #FEF3C7 | Cautions and simulated tags |
| Red / problem background | #B91C1C / #FEE2E2 | Real problems only, such as an infeasible route |
| Green / safe background | #15803D / #DCFCE7 | Safe and OK states |

- One main accent colour. Amber and red appear only when meaningful.
- Mint appears only against a dark background, never as text on white or the pale page background.
- Thin borders and very light shadows. No gradients or glowing shadows.
- Text contrast is at least 4.5:1, including muted text, chips and tooltips.
- Never rely on colour alone: add a text label. Icons supplement labels.
- Unknown source chips use a neutral treatment, using muted text and the existing neutral background/border tokens.
- Do not silently substitute palette values. Ask before changing this brief.

## Fonts and typography

All three families are free on Google Fonts:

- Space Grotesk: headings and big numbers only. Fallback: "Space Grotesk", system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif.
- Inter: body, controls, labels and explanatory text. Fallback: "Inter", system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif.
- JetBrains Mono: small data values such as actual IDs and coordinates. Fallback: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, system-ui, sans-serif.

| Level | Size / line height | Weight | Family |
| --- | --- | --- | --- |
| Display | 56 / 60 px | Bold (700) | Space Grotesk |
| H1 | 32 / 40 px | Bold (700) | Space Grotesk |
| H2 | 24 / 32 px | Semibold (600) | Space Grotesk |
| H3 | 18 / 26 px | Semibold (600) | Space Grotesk |
| Body | 16 / 24 px | Regular (400) | Inter |
| Small | 14 / 20 px | Regular (400) | Inter |
| Caption | 12 / 16 px | Medium (500) | Inter; JetBrains Mono for small data values |

- Never use text smaller than 12 px.
- Enable tabular numerals so figures line up: font-variant-numeric: tabular-nums.
- Use at most four or five size/weight styles per product page, selected from this scale.
- Keep body lines under about 75 characters.
- The style tile is a type-scale inventory, so it explicitly displays every defined level; this does not add styles to product pages.
- Do not invent IDs or coordinates just to demonstrate the mono family. Its font name is sufficient in the style tile.

## Source chips and estimate disclosure

Every estimate carries a chip with a visible category and source text. Each chip has a tooltip explaining its source; expose the same information to keyboard focus and touch users.

| Category | Source labels in the brief | Tooltip content |
| --- | --- | --- |
| Road | OSRM, Mapbox, approximate, approximate (saved OSRM geometry), mixed | Identify the actual routing source and whether the road route is approximate. |
| Energy | physics, physics (fallback), simulated, simulated (experimental hybrid), mixed | Derive from all per-leg sources. Published energy appears only on the model-evidence page, never planner results. |
| Price | published, assumed, unknown, simulated, none needed, mixed | Identify the published price or assumption; if unavailable, say that the price is unknown. |
| Wait | assumed, unknown, simulated, none needed, mixed | Explain the wait source or assumption; if unavailable, say that the wait is unknown. |

- Simulated uses the amber tint and the word "simulated". Unknown uses neutral grey and the word "unknown".
- Do not label a source as published, physics, OSRM or Mapbox without evidence from the API or the supplied data.
- Chip specimens on the style tile are explicitly labelled examples of treatments, not provenance claims about a trip.
- Missing road or energy provenance is an unresolved data requirement: report it before a result screen is implemented; do not guess a category or change planner behaviour.

## Content rules — non-negotiable

- Use real data, not lorem ipsum or invented numbers.
- Subham supplied this reference example: Bhopal to Jaipur; 590 km; 9h 49m; 1 charging stop; lowest arrival charge 21.1%; energy 90.7 kWh, range 81.7 to 99.8; charging cost Unknown; wait Unknown.
- Those values are user-supplied reference content, not a fresh API response. No road or energy provenance was supplied with them. Do not infer their sources or service health.
- Show missing values as "Unknown". Never fill them with a guess, zero or a fake score.
- Do not describe results using the words "validated", "accurate" or "accuracy".
- Scores, when available, must be relative, such as "best of 4 options"; never use an absolute score out of 100. A relative statement also needs evidence of the option count and comparison.
- Show each fact once. Avoid repeated sentences or duplicate metrics.
- No warning icon that contradicts a safe state.
- A status indicator reflects real service health. Never hard-code "Connected". If health cannot be checked, state that it is unknown or not checked, without suggesting an outage.
- Any design needing a field the API does not return must be raised with Subham instead of being populated with invented data.

## Layout and states

- Support 1440x900, 1920x1080 and phone widths.
- Design loading, error and empty states for every page, including narrow layouts.
- Loading communicates the operation in progress without inventing progress percentages or timing.
- Empty states explain what is missing and provide a relevant next action.
- Errors describe actual problems and provide an appropriate recovery action. Keep unknown information distinct from a real failure.
- Use visible labels, accessible tooltips and clear hierarchy across all widths.

## Tools, implementation and approval gates

1. Use Google Stitch through its connected service to design screens. Stitch produces designs only.
2. First deliver this DESIGN.md and one style tile showing palette swatches, the full type scale, a button, a card and source-chip specimens.
3. The style tile is approved. Implement the authorised Trip Planner and Route Options pages on ui/redesign.
4. After approval, work one page at a time, beginning with the Trip Planner only when its page brief arrives.
5. Implement approved designs in the existing Next.js and Tailwind frontend, components/voltway/, using existing components and the real planner API.
6. Frontend only. Do not alter planner, routing or model behaviour.
7. Preserve the existing 27 frontend tests and TypeScript check. Run the appropriate checks when implementation begins; documentation and a Stitch-only tile do not modify frontend behaviour.
8. Self-review Trip Planner at 1440x900, 1920x1080 and phone width. Screenshot approval is not required for this page. Wait for the next page brief before proceeding.
9. VoltPath AI rename is approved. Ask before further changes to the brief.

## Current handoff notes

- Frontend located at /Users/subhamrakshit/Desktop/coding/final-year-project/backend. Implementation uses an isolated ui/redesign worktree. API provenance inspected in source; live planner services were unavailable during UI checks.
- Source-chip labels on the style tile are component specimens. The tile contains no live service-health claim.
- Palette, fonts, DESIGN.md and style tile are approved. Trip Planner uses self-review; later pages require their own brief.
- Stitch project: projects/79852607769598152; reviewed screen: projects/79852607769598152/screens/260f6031dc12460cbc9bc8ebe0232dbc. The exported style-tile preview includes small tooltip wrapping/alignment corrections because the Stitch export did not retain the requested fixes. This is a review artifact, not application frontend implementation.
- Calculated text contrast ratios: Ink/page 16.23:1; muted/page 6.66:1; white/teal 5.47:1; mint/Ink 11.93:1; amber/caution background 4.51:1; red/problem background 5.30:1; green/safe background 4.57:1. Preserve the specified pairs; amber has little margin above the requirement.

## Approved source mapping — 30 November 2026

Road: `osrm` → OSRM; `mapbox` → Mapbox; `heuristic` → approximate; `frozen_osrm` → approximate (saved OSRM geometry); `mixed` → mixed, with each leg in the tooltip. Read routeSource/roadProvenance and roadLegs.

Energy: `physics` → physics; `physics_fallback` → physics (fallback), explaining that the trained model was not used; `ridge_simulated` → simulated; `hybrid_simulated` → simulated (experimental hybrid). Derive the whole-route label from all per-leg energyEstimateKwh.source values, never the first-leg aggregate. Differing sources → mixed with each leg in the tooltip. Missing source → unknown. prediction fields appear only in tooltips. No invented provenance. Published energy is restricted to road-test comparison figures on the model-evidence page, never planner results.

Vehicle cards: generic CCS2 defaults to assumed 75 kWh, 6.5 km/kWh and 200 kW. Tata profiles show unpublished usable battery and maximum DC acceptance as Unknown. Selecting one clears these two inputs and requires positive user inputs, or explicit Use generic assumptions (75 kWh, 200 kW), tagged assumed in fields and overview. Advertised pack capacity and reference charger power are not substitutes. No published efficiency exists in these profiles; derived consumption is a planning assumption, not a published efficiency. Retain an explicitly labelled generic efficiency assumption until edited.

Price API: stops[].costBasis (posted_quote, user_assumption, unknown, simulated, no_charging), chargingCost, pricePerKwh, postedQuote; route chargingCostEstimateInr.source/value/low/high/as_of and totalChargingCost. Wait API: stops[].waitBasis (user_assumption, unknown, simulated, no_charging), waitMinutes; route waitEstimateMinutes.source/value/low/high/as_of and totalWaitMinutes. Aggregate sources can be mixed. No published wait basis exists. Route Options maps these values; published is allowed only for posted price quotes, never wait.

Trip Planner Stitch design: projects/79852607769598152/screens/3f1f9fdb744045c3853aa41f22cd3ead (30 November 2026), followed by a correction pass removing invented values. Implementation follows the two-column form/overview layout and exact approved tokens rather than generated extraneous content.

## Trip Planner follow-up — 30 November 2026
The existing demo action is labelled **Run simulation**. Keep its helper explaining simulated charging price and wait. Results returned with planningMode=demo carry a persistent amber **Simulation** label across Route Options, Route Details, Trip Outcomes and Trip Insights, including restored trips. The label clears when a normal-mode result replaces the simulation. Trip Overview shows usable battery value and its assumption tag, or Unknown.


## Route Options — 30 November 2026
Stitch screen: projects/79852607769598152/screens/586c3ab2d80d4b90bf43d76e43e572bc. Follow its two-column hero/map and compact alternatives layout, preserving the exact approved palette/type scale instead of generated token variants. Discard the generated Kota Hub name and engine identifier: these were not supplied by the API.

Starting charge and reserve come only from the saved request (route.plan.startingSoc and route.plan.reserveSoc), labelled “Starting charge (your input)” and “Reserve (your setting)”. No defaults. Stop arrival uses stops[].expectedArrivalAt, formatted in India time, or Unknown; never calculate timestamps in the frontend.

OSRM can report geometryBasis=approximate_waypoint_lines even when routeSource=osrm. Show the approximate geometry banner for this condition as well as heuristic/frozen_osrm and any approximate leg. Keep mode disclosure visible while scrolling. Simulation price/wait labels do not imply that physics energy is simulated.

Display drive + charging excluding wait using returned totalDriveMinutes + totalChargingMinutes. Unknown components remain Unknown. Do not substitute totalTravelMinutes, which includes wait and may be null. The numeric time-of-day multiplier is not in the route response; do not hard-code 1.35. When etaBasis=time_band_assumption_v1, explain that the traffic factor is chosen from the departure hour and applied across the whole route, without a numeric factor. State that it is a planning assumption, not a measured or time-varying traffic forecast, and show providerDriveMinutes beside totalDriveMinutes.

Use prediction.reason only when returned; translate recognized reasons without inventing one. For the saved launcher normal run, reason=disabled means the trained model is disabled for that run. A missing reason produces the physics fact only. Road/energy chips aggregate all legs; price/wait aggregate all stops. Posted-price details include URL and effective/expiry dates. No published wait or energy chips.

Charger data credit text is provisional, held in lib/dataSources.ts pending the manager’s wording/licence links. Leaflet keeps its OpenStreetMap attribution. Feedback and measured-trip forms move intact to /research, outside main navigation; pilot cancellation remains stated. Route Details is not redesigned in this step.

## Route Details — 30 November 2026
Page 3 continuation requested by Subham through Cocoa. Only Route Details is in scope; Page 4/5 remain gated on Page 3 screenshot approval. Google Stitch was unavailable among the mounted services for this continuation; implementation directly follows the approved Teal Ink rules and existing components.

Use an ordered vertical timeline: saved starting location/departure/input charge; returned road legs; numbered charger stops; destination/returned final arrival charge. Show arrival/departure charge, charging duration, connectors, listed peak power, listing verification date, listing source and availability state. Missing values stay Unknown; never infer live availability from catalogue status or verification, use modeled charging power as listed peak power, or calculate missing timestamps. Stop duration has no separate returned calculation-source field, so its source disclosure is unknown. Road and energy provenance follow the existing all-leg rules; price/wait at each stop use that stop's basis. Retain persistent Simulation disclosure for restored demo routes.

No route efficiency score, inactive navigation action or scenario simulator is included in the new Route Details page. The planner and simulator modules and backend behavior are unchanged. Trip Outcomes and Trip Insights have not been redesigned in this continuation.

## Route comparison follow-up — 30 November 2026
The separate Compare routes button expands all returned routes in a semantic comparison table, retaining planner rank and selected-route labels. Compare returned drive-plus-charge (excluding wait), distance, stops, lowest arrival charge, energy, price, wait and feasibility with existing source chips. Missing estimates stay Unknown, zero remains zero, and no score or new ranking is calculated. View details uses the existing selection/navigation flow. Opening focuses the heading; Close restores focus to Compare routes. On phones only the table scrolls horizontally, with sticky metric labels and a focusable scroll region.

## Trip Outcomes / Model evidence — 30 November 2026
Page 4 continuation follows approval of Route Details, requested through Cocoa. Only Trip Outcomes is redesigned; Page 5 remains unstarted. Stitch is unavailable among the mounted services, so this page follows the approved Teal Ink rules directly.

Model evidence separates the archived 3,000-row synthetic holdout, stored comparison against published road-test figures, and the existing live analytics API. Simulated tables retain the final corrected report values, reserve-miss denominators, interval width alongside coverage, holdout seed and correction history. Downloads are exact copies of the source artifacts, checked by frontend tests. The Harrier comparison is from the stored report, with fixed scenario assumptions, synthetic-training disclosures and the unresolved 167 Wh/km versus 5.89 km/kWh discrepancy. Published figures are explicitly not our measurements. Sierra energy stays Unknown; no conversion from battery percentage without usable capacity. Publisher pages were checked directly on 30 November 2026.

Live trip observations retain /api/analytics and its eligibility rules. Each metric needs its own nonnegative integer count and finite nonnegative mean. Missing count/mean stays Unknown; zero count shows no matched measurements; an observed zero difference stays zero. Loading, failure with Retry, Refresh and empty states are explicit. Source disclosures use native details controls for keyboard/touch. Phone tables scroll within focusable named regions and keep metric labels visible. No backend, routing or model changes, new evaluation runs, or measured-trip claims.

## Trip Insights — 30 November 2026
Page 5 replaces the old frontend scores and unsupported cruising-speed advice with the returned battery margin and energy interval. Stitch is unavailable among mounted services; implementation follows the approved Teal Ink design directly. No Research tools or next-page work is included.

Use route.minimumArrivalSoc and the saved route.plan.reserveSoc; the displayed margin is their labelled arithmetic difference in percentage points. No final-SOC substitution, default reserve, clamping, confidence score, or new feasibility decision. An explicit infeasible flag stays infeasible even when the displayed margin is positive. Modelled charge is explicitly not measured vehicle telemetry. Describe the actual backend guard: each driving leg consumes its upper energy bound, including charging between legs, checked against reserve. Missing per-leg bounds are stated as incomplete, never reconstructed from the aggregate interval.

Use returned energyEstimateKwh.low/value/high only, with all-leg energy source chips. Missing/nonfinite/negative fields show Unknown; inconsistent bounds suppress the range graphic. Equal bounds do not imply certainty. The range is a planning allowance, not a real-trip probability or measured charger electricity. Published road-test evidence remains on Model evidence. Existing Simulation and approximate-geometry disclosures persist; a demo route with physics energy still has physics chips. Loading/error/empty states use the actual trip context without the old artificial analysis timer. Backend, planner and model behaviour are unchanged.

## Research tools — 30 November 2026
Page 6 finishes the already-moved forms on /research. The page is excluded from Main navigation; a secondary sidebar footer link is always available and the Route Options source footer links to it. Trip feedback and Log a trip (pilot form) preserve their existing API inputs, consent, unknown/zero handling and normal-mode feasible-route eligibility. A selected route's recommendation ID takes priority for feedback, matching the pilot form and avoiding a stale context ID after restore. Pilot saves retain the existing record readback verification.

The planned 20-trip pilot was cancelled before participant trips and was not executed. Record capture alone establishes no measured model performance. Native required-field validation, visible focus, named sections, responsive single-column phone inputs, submission busy/disabled states, status/error messages and retained inputs after failure are preserved or improved. No backend, planner, routing or model changes. Stitch was unavailable; the page follows Teal Ink directly. Stop after Page 6 for review; map restyle remains unstarted.

## Leaflet map restyle — 30 November 2026
Existing OpenStreetMap tiles remain the provider, muted in CSS. Selected route draws last in solid teal; alternatives use dashed grey, with no geometry or planner-order changes. Start/end names remain visible in a separate map key above the canvas, paired with S/E markers; charging stops retain numbered markers. The key is independent of marker overlap and panning. Stop popups show returned connectors, listed peak power, listing verification time, planned arrival, availability category and listing source; missing values remain Unknown. Listing status is not live availability. Longer popups scroll in a named keyboard-focusable region. Zoom controls move to the lower right to avoid popup headings.

Tile failure produces a status message and retry above the canvas, leaving controls, route lines and stop popups available. Keyboard/touch focus, phone controls, responsive sizes and map resize handling are preserved. Stitch was unavailable; Teal Ink rules followed directly. No provider switch, Mappls work or backend change. Standard OSRM's departure-hour traffic factor (including the identified 1.35 case) remains a separate backend ETA limitation; this task does not alter it. Stop for screenshot review.
