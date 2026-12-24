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

## 2026-12-24 00:13 Israel — production capture check
- Running deployment a89214054ce60a9ed96920edd96aa7cbe53f9cb9. Before/after live_vehicle_positions(14026, compare): central writes 1 -> 5, pending 0, capture errors 0, central verified. Recent counts: Stride 2 events/2 payloads, Stride Lite 1/1, OpenBus raw 2/1. This verifies reported provider capture, not independent SQL readback or full ETA/actual persistence.
- OpenBus 1 vehicle age 78.6s latency 8923ms; Stride same vehicle age 138.6s latency 11411ms; Lite zero fresh latency 2779ms. Same journey 2026-12-23-585690892, 60s separation and 1751.2m displacement. Shared upstream; not accuracy evidence. Vehicle already well south of target; no paired arrival measurement. No passed pairs or holdout changes.
- Official registration form explicitly requires static IP and submission to ptsupport@mot.gov.il: https://www.gov.il/BlobFolder/generalpage/real_time_information_siri/he/real_time_information_receipt_form.pdf ; FAQ requires matching registered source IP and RequestorRef: https://www.gov.il/BlobFolder/generalpage/real_time_information_siri/he/siri-faq_1.pdf . No credentials or connection verified.
- Next: expose/verify live_arrivals client access; inspect ETA and actual persistence separately. Google station UI unavailable in this run; no benchmark or algorithm change. Stay on 959/52394.

## 2026-12-24 07:11 Israel — morning probe
- Deployment 75289a0c038b3d701bd8db7efade60782ae70675; live_arrivals advertised but absent from client inventory. 14026 compare: all three providers no_fresh_data, zero vehicles; OpenBus 12872ms, Stride 6135ms, Lite 3626ms. No ETA or actual evidence. No algorithm change or regression. Continue 959/52394; prioritize scheduled server-side capture before evening trips. Do not count empty probes as accuracy samples.

## 2026-12-24 — implementation checkpoint
- Collector commit 3c48c2ea8f4a0f547d5e346f402323639e94d818: opt-in ETA_PILOT_ENABLED=1, 19–23 Israel time, 120s sleep, private PostgreSQL samples. Activation and runtime not verified. No actual arrival detector yet.
- Shadow candidate ee94d12780f185b9c44dbf70306c724467e6b87b: bounded delay drift using two distinct upstream actual calls; slope capped ±0.25, shrinkage 0.5, adjustment capped ±120s. These are experimental defaults, not fitted. Baseline remains unchanged. No tests or holdout yet. Next: test synthetic edge cases, verify deployment and collector activation, collect matched arrivals; do not promote candidate before gate. No passed pairs.
