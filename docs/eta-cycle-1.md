# ETA improvement #39: cycle 1 — recorder reliability

23 Dec 2026, Israel. Scope: measurement reliability and safe abstention, not a proven improvement in ETA accuracy. Code stays separate from the production ETA endpoint.

## Replay evidence

Source: GitHub Actions [run 51208150374](https://github.com/yoavip/Gothere/actions/runs/51208150374), artifact eta-state-3 (17677737171); 907 minute ticks, 02:26–17:33 Israel time. Input journal kept unchanged; no raw vehicle coordinates committed.

- 8,163 GPS requests, 7,860 successful responses, 502 position records (not unique trips). 112 projected forecasts: 105 already past target, 1 off-polyline, 6 emitted ETAs. Only 3 recorder trip keys and 1 key producing ETA; all 6 ETAs use template geometry. 0 verified arrivals, 0 inferred passage events, 0 matched competitor forecasts. All 91 Autoto baseline calls failed with ExceptionGroup.
- A crossing candidate was rejected because cross-track distance was 152.14 m vs. the existing 150 m threshold. Do not tune that cutoff to this single sample.
- Old estimator clamped one expired prediction to issuance time, presenting "now" despite a remaining distance ~1.28 km at the last GPS point. New estimator abstains and still retains geometry for later auditing.
- Replay 112/112 events: 105 after_target unchanged, 1 off_stop_polyline unchanged, 5 ok unchanged, 1 ok -> expired_prediction. No accuracy statistic is warranted.

Reproduce: `python tools/eta_replay.py /path/to/events.sqlite`. It reads captured route versions in chronological event order; no network or DB writes.

## Active pair 14026:52394 — 959 toward Jerusalem

Production capability probe (22:15 Israel): 3 GPS vehicles in OpenBus raw, age 95–100 s, Stride Lite no fresh results, Stride timeout. Production advertises live_arrivals but current client cannot call it; GPS explicitly eta_available=false. See #19/#35.

Confirmed Databus GTFS query returned 4 stop rows with NULL trip start/end times. Ride 167283615 had 42 stop rows and first departure 21:30, target scheduled 21:54:06 (24m06s from origin). Recovering origin departure from the same ride permits this cohort at `--min-origin-minutes 20`; the old 30-minute default excluded it. Captured GPS for a reported 21:30 departure projected after target at stop sequence position ~25 versus target ~15; this is a consistent projection, NOT an exact execution ID or actual time. Official trip mapping remains #38.

Run a **new** recorder journal for this pair, with explicit cohort configuration:
```
python tools/eta_recorder.py --pair 14026:52394 --min-origin-minutes 20 --hours 24 --output eta-959-south
```
Do not resume a journal configured for a different cohort or threshold. For live experimentation, run on authorized existing infrastructure; no Google calls from recorder. Current northbound recording is separate and should not be interrupted.

## Gates still open

- Collect actual arrival labels, paired forecasts from authorized comparison interface, and at least 30 independent trips. No cohort has passed.
- Fix baseline collection (see #28), verify historical/actual data and independent arrival evidence (#36), exact mapping (#38), and production live_arrivals contract (#19/#35).
- Local pure-Python regression and recorder tests passed: 35 + 11. No deployment or Google benchmark performed; retain candidate as a draft PR pending review and fresh measurement.
