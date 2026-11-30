# Route Options Compare follow-up — 30 November 2026

Base: 0d54caa on ui/redesign. Closed the outstanding separate Compare action gap from the original brief. Frontend only; Page 4 not started. Existing dependency pin edits remain excluded.

## Behavior
Compare routes appears when more than one route exists. It expands all returned routes in a semantic table in planner rank order; highlights selection with text, and retains per-column Simulation labels when applicable. Metrics: drive + charging (excludes wait), distance, charging stops, lowest arrival charge, energy, charging cost, wait and feasibility. Existing source chips expose provenance; no score or ranking is generated. Missing/nonfinite values stay Unknown; zero is preserved. No planner or API request behavior changed. View details uses the existing selection/feedback/navigation flow.

Enter activated Compare, aria-expanded changed to true, and focus moved to the heading. Opening centers the heading below the sticky mode banner. Close collapsed the panel and returned focus to Compare routes. It is an inline section, not a modal, so no focus trap or Escape interception is added. The semantic table uses row/column headers and a caption.

Browser reviewed 1440×900 and 390×844 CSS layouts using the real saved-mode normal response (four routes). Phone page has no horizontal overflow; only the focusable table scrolls. ArrowRight moved the table by 40px, and metric labels remained sticky. View details for rank 2 opened /route/1-stop-route-ocm-472326 and persisted that route selection. The first returned route was restored afterward. Compared displayed numbers against existing returned route data. The table remains outside the phone List/Map panels so Compare is accessible in either view (code inspection).

## Checks
All 46 frontend tests pass (44 existing + 2 comparison tests covering zero, unknown/nonfinite values, source categories and excluding wait from drive/charge). TypeScript no-emit and git diff --check pass. Log: /Users/subhamrakshit/voltpath-compare-tests.txt. No production build/deploy or new live-road/model evaluation.

## Exact screenshot dimensions and Browser limitation
The mounted Browser view is 1280×800 and exposes no viewport-resize or export-resolution control. An unscaled 1440×900 frame was attempted: screenshot output was automatically reduced to 1267×792, with content outside the Browser view clipped. That attempted image is not supplied as review evidence. The complete desktop captures retained below are 1238×774 PNGs of a 1440×900 CSS layout, scaled uniformly at capture. They have not been enlarged to claim 1440×900 pixel exports.

The Browser does export the narrow frame at exactly 390×844 pixels. New captures are saved with those dimensions in their filenames. Its visible painting area is 800px high, so the bottom 44px of the unscaled narrow capture can be blank; supplementary scrolled stop/listing captures show the relevant content within that visible area. This is a capture limitation, not additional page padding. The earlier scaled 351×759 images remain available for an entire painted narrow viewport.

Files in /Users/subhamrakshit/:
- voltpath-page3-desktop-1238x774-top.png
- voltpath-page3-desktop-1238x774-stop.png
- voltpath-page3-phone-390x844-top.png
- voltpath-page3-phone-390x844-stop.png
- voltpath-page3-phone-390x844-listing.png
- voltpath-compare-desktop-1238x774.png

The prior Page 3 review remains a record of its original checks; its missing-Compare finding is superseded by this follow-up. Page 3 still awaits Subham's screenshot approval before Page 4.
