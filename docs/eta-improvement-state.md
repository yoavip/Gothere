# ETA improvement — persistent checkpoint

Owner: single ETA improvement task. Updated 2026-12-23 (Israel time).

## Active experiment
- Station 52394, Bet Keshet Intersection, toward the south; start with route 959 toward Jerusalem (MOT line_ref 14026). Route 542 (13399) and 840 (7117) are comparison candidates, not passed cases.
- Google Maps station departures observed around 21:39: 959 22:01, 542 22:05, 840 22:16. At the second observation around 21:44 (conversation-relative approximate time), those changed to 21:59, 22:06, 22:17 and all three times appeared green; route 33 22:33 black and unchanged. First observation color was not inspected. Google help documents green/orange/red as live updates and black as non-live: https://support.google.com/maps/answer/6142130 .
- Autoto stop arrivals fetched 21:39:05: 959 live 21:57 (vehicle 23428102), 542 live 22:02 (vehicle 23423002). An additional 959 record 21:56 was marked unavailable; exclude it from live comparisons.
- GoThere production deployment commit reported 2b82cc42df95940b6d61a4f8a64f0a6029d00c6c. At approximately 21:42 GoThere BusBuzz schedule reported 840 21:48:31, 959 21:54:06, 542 22:03:58. These are schedules, not predictions. OpenBus GPS confirmed vehicles 23428102 and 23423002; source data ages about 73–77 seconds. Stride also reported them with older timestamps and shared upstream lineage. Position tool explicitly had eta_available=false. Capabilities advertised live_arrivals, but it was not exposed in this client tool inventory; verify end-to-end API/MCP availability first.
- No verified actual arrival or matched holdout yet; no comparative accuracy claim. Raw observations above are a checkpoint, not a substitute for DB ingestion. DB persistence has not been verified.

## Next cycle
1. Inspect implementation and deployed interface for live_arrivals, verify usable ETA with timestamp, provenance, trip identity and station. Add regression if missing.
2. Verify raw measurement persistence in project DB; store paired predictions, actual/observed arrival evidence, timestamps, latency and version. Use provider timestamps and distinguish actual from GPS proxy. Collect matched samples at 5, 10, 20, 30 minutes; do not conflate schedule, forecast, and observation.
3. Official direct SIRI-SM API offers forecasts and live vehicle locations; signed application to ptsupport@mot.gov.il yields user code. Verify current IP/network requirements and allowed use. Source: https://www.gov.il/he/pages/real_time_information_siri . This is desirable but not a prerequisite for work that can proceed with existing sources.
4. Benchmark against Google on paired observations with independent arrival evidence. Holdout target initially >=30 distinct trips; MAE improvement >=10% and >=30s, P90/coverage/latency not materially worse; report uncertainty. Keep prior station/route pairs in regression after each change. Do not move to next pair until the advantage is evidenced. Currently passed pairs: none.
