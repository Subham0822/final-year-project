# Optional Simulation serving release

This folder contains the serving files copied unchanged from the reviewed
`/Users/subhamrakshit/voltpath-ml-phase-artifacts` release on 29 November 2026.
It does not contain training candidates or datasets. Normal route planning uses
the checked-in regional release in `../simulation-india-v3/`; this bundle is
loaded only when Simulation inference is explicitly enabled.

| File | SHA-256 |
| --- | --- |
| `bundle.json` | `bdc134a8d43ff68dca49c82d7cdac526db896cff26e99408d916468fa328d958` |
| `selection.json` | `dcabf5ffa00bae5361de4f4806b7cd1978de0a7e90182df9b7a88c0befd53b3f` |
| `models.joblib` | `3e19443067744a67c2e57eba9cf75b76602a7da854e79a738a3a4c4f8f8a3eb2` |

The release and dataset provenance are recorded in `bundle.json` and
`docs/ml-phase-integration.md`. Only load this trusted, hash-checked Joblib
release; Joblib deserialization can execute code.
