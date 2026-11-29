# Hybrid energy v1 — simulated model card

This model estimates road-leg battery energy for supported India Simulation scenarios. It adds a scikit-learn histogram gradient boosting residual to a declared nominal traction plus HVAC physics baseline. A separate 3,000-row synthetic calibration split sets a relative absolute-error width. The route planner uses the upper bound for battery feasibility, with a minimum **10%** margin above the point estimate and a physics floor. Training uses 12,000 synthetic road scenarios. Train and calibration seeds and the model digest are in `services/ai/data/hybrid-energy-v1/card.json`.

The regional ridge model remains the drive-time estimator and the fallback if this trusted local residual artifact fails to load or its features are unsupported. Normal routes retain the regional ridge energy estimator until measured validation supports a wider rollout. Charger wait and price are not inputs to this energy model; their simulated targets do not become live observations.

The calibration split is separate from training, but **coverage and error are simulated evidence only**. It has no measured-trip accuracy, real-road coverage, or safety guarantee. The Stage 3 comparison uses another fixed synthetic holdout. A measured comparison requires consented rows from `measured_trips` and the precommitted study split in `ml-validation-plan.md`.
