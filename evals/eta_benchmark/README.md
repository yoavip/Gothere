# ETA benchmark replay — issue #39

One reference observation can contain several departures, and each matched departure can be evaluated against arbitrarily many algorithm versions **offline**, using the same frozen input cutoff. A reference forecast is not an actual arrival.

## Storage boundary
This repository is public. Do not commit third-party screenshots, OCR dumps, provider ETA rows, signed links, credentials, private DB exports, or other restricted content. Store permitted observations in the authorized private project database under a documented retention basis; a private database does not itself confer permission to retain content. For Google Maps, use only limited authorized manual QA and retain only permitted metadata/aggregates unless the right to retain the actual observations has been established. No scraping or persistent reference dataset built from restricted content. The checked-in example is synthetic and must never count as live evidence.

A private capture record should identify:
- capture ID, source, acquisition timestamp UTC/offset and precision (exact or approximate; no invented precision), reference kind live prediction vs schedule/route estimate, and permission/retention basis;
- if separately authorized, a private artifact ID pointing to the screenshot (not the image in GitHub), and rows transcribed with original displayed timezone, minute resolution, stop/line/direction, candidate trip proof and ambiguity;
- links to internal captured GPS/GTFS input-event IDs, immutable input cutoff by **receive time**, and eventual arrival evidence (actual or bounded GPS passage, not a provider forecast).

A single capture can have many rows; create one test case per matched trip/stop. Hold out later days or entire trips; repeated algorithms and repeated observations of the same vehicle are not independent trips. Exclude ambiguous trip matches or leakage from paired accuracy scores. Keep missing/ambiguous coverage visible. Use only the authorized DB data for real cases.

## Executable comparison
`python -m evals.eta_benchmark.score evals/eta_benchmark/synthetic_example.json`

The scorer accepts a case exported by an authorized private process (never commit that export). Versions share one reference and target. Replay uses exactly the reference acquisition time as virtual issuance time and may read only inputs received no later than that time. The scorer reports absolute error ranges against the later arrival interval and marks a winner only if error bounds are disjoint. No reference = no comparison; ambiguous identity = no score. Synthetic cases are explicitly labeled. For real forecasts record the actual live issuance and a separate replay result, not fake backdated live predictions. Storage integration and actual/Google matched coverage gates remain open under #39/#11.

## Private database adapter (operator only)
With the existing authorized `DATABASE_URL` and psycopg installed:
- `python -m evals.eta_benchmark.store init` creates the private schema tables.
- `python -m evals.eta_benchmark.store put /path/to/authorized-private-case.json` stores immutable capture/case/run rows. Reusing the same capture for multiple cases or adding new algorithm versions is supported, with idempotent exact duplicates and conflicts rejected. Use opaque artifact IDs only when separate storage rights exist. No public write endpoint.
- `python -m evals.eta_benchmark.store score CASE_ID` reads the private case and scores it offline. Do not commit its exported input/output.
- Real case files add `source` and `retention_basis`; reference data must be authorized for retention. This is an operator assertion and must be backed by actual permission; software cannot determine legal rights. No screenshot bytes or OCR dumps accepted. Synthetic cases remain offline. A later correction or arrival label requires a new versioned case ID; never silently rewrite prior evidence.
