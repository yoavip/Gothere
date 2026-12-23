# ETA recorder (#28)

Standalone research collector, not a production transit promise. It imports only the GPS adapters from live_gateway.py, not the journey router or the Google integrations. The only network operations are OpenBus raw SIRI, Stride, Stride Lite, and optional Autoto stop arrival MCP. No Google APIs or keys are used.

## Run for 24 hours

```sh
python -m pip install 'brotli>=1.1,<2' 'mcp>=1.12,<2'
python tools/eta_recorder.py --hours 24 \
  --pair 19732:52395 --pair 15826:52395 --pair 36699:52395:15826 \
  --output eta-recording
```

Pairs are MOT lineRef, public stop code, optional explicitly configured alternate GTFS route template. Current targets: 840 northbound from Tel Aviv, 959 northbound from Jerusalem, both at stop 52395 (Beit Keshet junction). Historical/available GTFS shows approximately 137 and 107 minutes from the origin respectively. The 36699 variant was actually observed live at night, but the official GTFS query for the exact variant returned no trips during the initial time window. Using route 15826 as an explicit 36699 template is experimental and **not** an official schedule match: the prediction uses remaining scheduled time along the template, but no official arrival/delay is asserted. Additional night candidates queried (480/405/910/947/845/370/301/542/469/401) returned no trips in this data window; this does not prove they do not operate.

The local DB uses append-only events and full synchronous SQLite WAL. The journal includes minute tick, local and UTC timestamps, raw filtered provider responses rather than only normalized vehicle rows, source lineage, response times/errors, GTFS schedule and stop geometry, forecasts including intermediate values, missing-trip samples, explicit gaps, passage estimates, separate Autoto results, algorithm/config hash. The route geometry is a polyline through published stops; the exact road shape isn't exposed by the Stride endpoints used. A projection more than 750m from the stop polyline or with ambiguous segments is rejected. A near-target chronological GPS bracket (maximum 3 minutes) is an **inferred passage**, not validated ground truth. GPS providers share the same MOT lineage.

Autoto: set GitHub repository Actions secret AUTOTO_TOKEN (valid authorized token) and optionally AUTOTO_MCP_URL; the public gateway currently returns HTTP 401 without credentials. Never commit a token. Calls are once per distinct station every 10 min and kept out of ETA computation. No auth retry storm. The connected interactive Autoto tool can be used for individual comparison samples independently.

## GitHub Actions

The workflow starts on creation or manual dispatch. It verifies at least six real minute ticks, then uses sequential <=300-minute jobs with an artifact checkpoint between jobs. The overall deadline is 24h after the first recorder start, not 24h CPU time. Runner queue/setup transitions can cause gaps, recorded explicitly on resume. Download latest eta-state-N artifact containing events.sqlite and summary.json. Artifacts expire after 30 days; archive final data before expiration. On failure the workflow uploads the latest data where available. For zero transition gaps deploy the same script on a persistent worker rather than hosted Actions.

summary.json contains forecast evolution per vehicle/run, inferred passage intervals, horizon-binned signed/absolute ETA error when ground truth brackets are available, source counts/coverage, matched-time Autoto comparisons where authorized, and DB storage size. Never report absence of a GPS fix or a predicted arrival as actual passage.

Run tests:
```sh
PYTHONPATH=tools python -m unittest discover -s tools -p test_eta_recorder.py -v
```
