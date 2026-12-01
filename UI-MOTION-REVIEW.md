# VoltPath UI motion and async loading review

Branch: `feat/ui-motion-loading`, based on main `a50ddbf`.
Worktree: `/Users/subhamrakshit/voltpath-ui-motion`.

## Changes

- Page changes mount immediately with a 260ms slide/fade entrance, replacing the sequential exit/entry fade. Heading focus and immediate scroll to top follow navigation.
- Buttons, navigation and interactive vehicle/route cards gain 150ms hover/focus feedback and quick press feedback. Map canvas controls are excluded from transforms; disabled controls stop moving immediately.
- Find Routes and Run simulation have action-specific spinners and polite, persistent live status outside the busy fieldset. No fake progress or artificial delay.
- Controls lock while pending. A synchronous form guard prevents rapid repeated submits, and a provider single-flight guard shares an active request across planner remounts. Both success and errors release it.
- System reduced-motion preference disables page/spinner/CSS decorative animations and transitions, retaining status text, outlines and color feedback.

## Checks

- `node --experimental-strip-types --test tests/*.test.mjs`: 58 passed, zero failed (56 existing plus two request-guard tests).
- `npx tsc --noEmit`: passed.
- `npm run build`: passed, including Next lint/type validation and all 14 generated pages.
- `git diff --check`: passed.

## Browser review

Used the mounted Browser with the isolated production build on local ports 3107 (initial) and 3108 (final). Desktop viewport 1280x800; phone tested in a same-origin 390x844 CSS-pixel iframe, not a physical device.

- Two synchronous form submissions yielded exactly one intercepted recommendation request.
- Pending Find Routes: spinner animates, both actions disabled, fieldset busy, live status visible. Final disabled computed styles have no transform and zero transition duration.
- Controlled 503: spinner clears, controls re-enable, error receives focus; retry works.
- Simulation retry: demo request preserved, simulation-specific label/status shown; controlled successful response opens Route Options and removes spinner.
- Phone pending simulation and successful navigation checked; heading focus is Route Options and no horizontal overflow.
- Keyboard Tab gives a visible solid focus outline.
- Reduced-motion CSS media rules were temporarily forced active in the browser CSSOM: computed page and spinner animations were `none`. Restoring the rules restores `vp-spin`. Native OS preference switching and screen-reader spoken output were not exercised.

Local services were unavailable (station GET returned 500; service health unavailable). Recommendation responses were held/released in browser memory; successful route data was a deliberately minimal review fixture, not measured trip evidence. No feedback/pilot records were submitted. Live planning and service integration remain unverified.

## Screenshots

- `/Users/subhamrakshit/voltpath-motion-desktop-pending.png`: final desktop pending state, full-page PNG 1261x945 (browser scales the 1274x955 CSS page at 0.99).
- `/Users/subhamrakshit/voltpath-motion-phone-pending.png`: 390x844 phone frame scrolled to the simulation action/status, reduced-motion rules active; the browser may leave the bottom strip unpainted.

Frontend only. No main merge, backend/provider changes, or service configuration changes.
