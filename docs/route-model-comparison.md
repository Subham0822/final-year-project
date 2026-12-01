# Route model comparison on Trip Outcomes

For each returned route, Trip Outcomes displays the planner's saved driving-energy
and drive-time estimates. When the pinned regional model accepts the selected
road legs, the backend also records the sum of its physics floor and regional
ridge energy outputs for those **same legs**. The pinned experimental
gradient-boosted hybrid is calculated as display-only evidence on supported
normal and Simulation routes. If its artifact cannot load or a leg is outside
its support, its cell says Unavailable. Provider minutes and regional ridge minutes supply the time
comparison. Charging, waits and route ranking are deliberately separate.

`modelComparison` is display-only. Its `evidence` value is
`synthetic_model_scenario`; it is not a measurement or a claim that every
candidate model served the route. A failure to obtain side-by-side predictions
does not change the recommended route or weaken the energy-bound reserve check.
The comparison is calculated before departure from the pinned releases and
stored with that recommendation; changing models later does not rewrite an
older route's prediction.

The page's 3,000-row energy table is an independent synthetic holdout for
physics, regional ridge and hybrid residual. Ridge had lower point MAE; hybrid
had higher interval coverage with wider intervals. Separate validation results
for boosting and MLP on the frozen corridor are linked as model cards. These
cohorts have different targets and scope, so their scores must not be ranked
against each other. No measured Indian-trip accuracy has been established.
