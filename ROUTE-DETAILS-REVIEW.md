# Route Details review — 30 November 2026

Base: ui/redesign at 948f08f. Frontend only. Page 3 implemented; Page 4/5 were not started. Existing package.json/package-lock.json TypeScript pin changes are preserved and excluded from this work.

## Pages 1 and 2 review
Inspected Home.tsx, Results.tsx, source/metric/map components and DESIGN.md against Cocoa's supplied full kickoff brief and the saved approved follow-up decisions. Exercised the actual normal-mode Find Routes → Route Options → stop-by-stop details journey. Existing detailed checks are in ../TRIP-PLANNER-REVIEW.md and ../ROUTE-OPTIONS-REVIEW.md; prior screenshots include desktop and phone Route Options plus planner desktop/1920. The six earlier reference screenshots are in ../voltpath-references (ABRP, Google Maps, Tesla, Linear, Stripe, Mapbox). No fresh external-reference audit was performed or needed.

Present: searchable cities/swap/departure/battery/vehicle chooser, one primary Find Routes action, required positive Tata inputs or explicit generic assumptions, source honesty, real health check, recommended hero, battery chart/reserve, compact alternatives, responsive Leaflet and failure recovery, source details, simulated/approximate labels. Feedback and pilot forms already reside outside the main nav at /research, with the cancellation note retained; not expanded here.

Concrete differences from the original kickoff:
- Original fixed demo journey has been superseded by Subham's later Run simulation action on the selected trip; preserved.
- Energy range is visible once beside the chart rather than repeated in the collapsed estimate section; documented prior decision preserved.
- Alternatives show comparable metrics but there is no separate Compare action. Reported as an outstanding brief gap; no new comparison interaction was introduced during Page 3 work.
- Charger credit/licence wording remains provisional, as documented previously.
No new clear regression requiring a Pages 1/2 implementation change was found in this review. This was a source review plus the live normal journey, building on the previous responsive/state evidence; it was not a complete rerun of every earlier test scenario.

## Page 3 implementation
components/voltway/pages/RouteDetails.tsx: ordered start/stops/destination timeline, collapsible driving legs, returned charge values, charging duration, complete connector list, listed power, verified date, availability, per-stop cost/wait and source disclosures, listing URL, reserve context, recovery states. Removed the old page's absolute /100 score, inactive navigation action and scenario simulator from this screen; underlying modules untouched.
components/voltway/details.css and app/globals.css: approved Teal Ink styles, four text sizes (12/14/18/32), tabular values inherited from shell, visible keyboard focus, source details that expand in flow, responsive single-column layout. DESIGN.md records scope and field decisions.

## Fresh data checks and missing API information
Using the real existing recommendation endpoint in saved launcher mode (approximate-fixture-v1 geometry, not live roads), normal, demo and timeline-enabled requests each returned four routes. Full mapped results and submitted requests: /Users/subhamrakshit/voltpath-route-details-api-checks.json. Browser's normal response: /Users/subhamrakshit/voltpath-route-details-response.json.
- Normal Bhopal→Jaipur: Ishyu Restaurant Jetcharge, 27.8% arrival, 82% departure, 23 min charging, CCS2, listed 120 kW, listing verified 1 Feb 2026. Price/wait/timestamps absent: Unknown. Availability unknown.
- Demo: simulated price/wait/availability correctly labelled; physics energy remains physics.
- Timeline-enabled saved request: actual returned stop times 29 Nov 2026 05:00/05:30 India time, connector list CCS2 and Type 2, destination timestamp retained. This uses a historical departure from the prior reproducible request and establishes formatting, not current journey performance.
- A separate charging-duration provenance field is absent. The UI shows the returned duration and an unknown-source disclosure rather than calling it published or physics.
- No live availability field is established by these checks. Listing verification is not treated as live availability.

## Verification
Before: all 42 frontend tests passed. After: all 44 pass, including two new API mapping tests protecting catalogue/model power distinctions, full connectors, listing date/source, returned timestamps, zero values and absent fields. npx tsc --noEmit and git diff --check passed. Test log: /Users/subhamrakshit/voltpath-route-details-tests.txt. Existing Node module-type warning remains.

Browser reviewed at CSS viewport sizes 1440×900, 1920×1080, 390×844 and 360×844 through same-origin review frames; no page horizontal overflow. Four text sizes confirmed, minimum 12 px. Source disclosure focused with visible outline and opened using Enter. Restored timeline simulation showed persistent amber Simulation header, simulated availability, price/wait, and returned timestamps; normal restoration cleared Simulation.

Recovery checks used explicitly local review fixtures: empty route gave Choose a route; infeasible/no-stops showed a real problem without claiming direct feasibility; missing fields produced Unknown; a held planner request verified aria-busy/loading; injected HTTP 503 verified error and Return to Trip Planner. Fixtures were removed and real normal data restored. No feedback submission, navigation service, backend, routing or model change.

Screenshot files under /Users/subhamrakshit/:
- voltpath-route-details-1440.png (top)
- voltpath-route-details-1440-stop.png (charger details)
- voltpath-route-details-phone.png (390 px charger details)
- voltpath-route-details-phone-top.png (390 px page top)
- voltpath-route-details-1920.png
- voltpath-route-details-timeline-phone.png (returned timestamps / simulation)
These are browser captures of scaled review frames, not native-resolution exports. Final 1440/phone captures reflect final code; supplementary 1920/timeline captures precede a copy-only clarification in the reserve note. No production build/deploy or trained-model/live-road evaluation was performed.

Page 3 is ready for Subham's screenshot review. Do not start Page 4 before that approval.
