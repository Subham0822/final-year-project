# Normal Trip Planner: required GNN + LSTM

`POST /route/recommend` with `planningMode=normal` always loads the trained
GNN and **LSTM**, including requests with `syntheticWaitPrice=true`. It does
not use the old automatic simulation bundle, physics predictions, weighted
ranking or cached legacy results. The frontend rejects a normal response
without `prediction.basis=gnn_lstm`; its saved-route keys changed to discard
old stored recommendations.

## Interface

The routing service calls `services.ai.deep_routes.planner.planner_models(request)`:

- `predict_roads(roads)` receives the bounded directed provider road graph and
  returns one GNN time/energy outcome per road in input order, with
  `source=gnn_synthetic`. Shared endpoint coordinates form graph nodes, so
  connected roads provide neighboring context in a single model call. Graph
  inference runs before battery/charging feasibility. Provider geometry and
  raw ETA stay separate. Energy uncertainty uses the existing explicit spread
  (minimum 10%), with no physics prediction floor.
- `select_routes(candidates)` returns `(LSTM_ordered_candidates, metadata)`.
  Candidates include ordered `roadLegs` and `stops`. Every feasible candidate
  must appear exactly once; finalization preserves this order in all modes.

The GNN receives raw `providerDriveMinutes`, without the old departure-hour
multiplier. Returned drive-time provenance is `gnn_synthetic`. Battery reserve,
connector access and charging-power/duration constraints remain deterministic.
Gemini's grounded comparison continues to use displayed normal-route facts;
it cannot change selection. Gemini unavailability does not replace either model.

Model import/checkpoint/input/output failure produces HTTP 503 and a clear
GNN/LSTM unavailable message through gateway and frontend. No feasible candidates
returns an empty result and the battery/provider/coverage gap, without an old
physics preview. Normal requests bypass the legacy response cache entirely.

## Assumptions and limits

Normal requests without wait/rate inputs use **10 minutes per stop and ₹20/kWh**.
These are server planning assumptions, tagged `planner_assumption`, reported in
`assumptions.modelPlanningDefaults`, and disclosed in Route Options. Entered
values remain `user_assumption`; a valid posted tariff takes priority. Charging
cost includes billing losses/posted fees; the adapter supplies an effective
per-pack-kWh price to the LSTM so its cost feature includes those charges.

The adapter uses a generic weather scenario: 30 °C, 0 km/h wind, no rain,
150 kg payload. It reports this as an assumption, not a forecast. The model
uses synthetic training outcomes for a generic 75 kWh vehicle. Serving on
arbitrary roads is not measured-trip accuracy evidence. Online prediction
uses neighboring context only within the discovered, bounded provider graph;
roads outside it cannot contribute context. The LSTM consumes time/wait/cost
preferences; battery usage is not a trained selector-context input. The GNN
architecture retains its trained residual provider-time/nominal-energy
structure; it is not an inference fallback.

Search is bounded by eight corridor stations, 36 road checks, 128 expansions,
64 evaluated feasible candidates and 26 seconds. A candidate can contain at
most 18 charging stops.
All feasible candidates found within that search are returned (no four-route
truncation); `candidateSearch` reports limits. This is not an enumeration of
every possible road/charging policy. Runtime input limits still apply, including
2,000 km per supplied leg. Unsupported input fails explicitly.

Explicit `planningMode=demo` and the separately requested legacy simulation
remain isolated research/demo behavior. They cannot be selected by a normal
Trip Planner request.
