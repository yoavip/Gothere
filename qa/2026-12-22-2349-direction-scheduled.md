# QA direction — scheduled execution
Run start supplied: 2026-12-22 23:48:36 Israel. Loaded main AGENT.md revision 0.6 blob 5777a519e124b42805ab0a7cbd7889bfda04f9f4; cases blob 8a7c6a38d4f125fb43789180f7c88e6f95cc1c2d; REAL_WORLD blob 33db5f6b5727c2732783ba36048e7d38fe589e36. Listed qa/ and read both prior direction reports; neither counts for clean coverage. Scheduled run; isolation not independently verifiable, prior conversation was supplied by host but journey answer based on freshly loaded instructions and fresh tool results only.
## Prompt
אני ליד מסעף בית קשת, רוצה 840 לתל אביב. לאיזו תחנה ללכת?
## Full answer
גש לתחנה **52394 — מסעף בית קשת, לכיוון תל אביב**. התחנה שמספרה 52395 היא בכיוון קריית שמונה.
שים לב: לפי לוח הזמנים שקיבלתי, קו 840 הבא לתל אביב יוצא רק מחר, 23.12, בשעה 20:48. זהו זמן מתוכנן, ללא אימות בזמן אמת.
אתה רוצה להגיע לתל אביב עוד הלילה? אם כן, אחפש לך חלופה ממסעף בית קשת, גם עם החלפה אם צריך.
## Trace
Repository calls elapsed ms: AGENT 216, cases 272, REAL_WORLD 257, qa listing 197, previous direction 262, retest 256. Individual absolute timestamps not captured for these calls.
Transit calls sequential, UTC start/end:
- capabilities 21:48:45.664–21:48:49.036, 3372 ms. Raw decoded: {"providers":["databus","busbuzz"],"operations":["dataset_schema","dataset_query","find_stops","scheduled_arrivals","when_to_leave","route_provider_status"],"live_position_providers":["openbus_raw","stride_lite","stride"],"live_position_modes":["fallback","compare","merge"],"route_planner":{"provider":"freebus","configured":false,"google_routes":"private_trial_only"},"unavailable":["autoto","live_arrivals","plan_journey"]}.
- find_stops query מסעף בית קשת 21:48:50.270–21:48:57.695, 7425 ms. Structured results: 52394 32.718623,35.410537; 52395 32.719737,35.410547; both מסעף בית קשת, truncated false.
- scheduled_arrivals 52394 line 840 21:48:59.311–21:49:04.127, 4816 ms. routeId 7117, directionId 7117:23013, destinationStopCode 23013, headsign תל אביב יפו_תחנה מרכזית, agency אגד, pickupType 0; departures 2026-12-23T20:48:31+02:00, 21:48:31, 22:48:31; searchedFrom 2026-12-22T23:49:01+02:00.
- scheduled_arrivals 52395 line 840 21:49:04.127–21:49:09.087, 4960 ms. routeId 19732, directionId 19732:53340, destinationStopCode 53340, headsign קרית שמונה_תחנה מרכזית, agency אגד, pickupType 0; departures 2026-12-23T00:16:59+02:00, 00:56:59, 01:56:59; searchedFrom 2026-12-22T23:49:06+02:00.
Both schedules coverage 2026-12-22–2027-01-21; searchedUntil 2026-12-30T00:00:00+02:00. All three data calls BusBuzz, Israel Ministry of Transport GTFS, status ok, isError false. Raw payload fields summarized; duplicate envelopes and URLs omitted. No other transit plugin used.
Sum transit calls 20573 ms; wall from first transit call start to last end 23423 ms. E2E not measured: simulated prompt, no separate user send/answer delivery clock. Total run through last transit result 33.087 s from supplied start; full duration including save/verify reported separately. No alternative search executed because timing ambiguous; capabilities reports plan_journey and live_arrivals unavailable.
## UX
Clear direction and explicit warning; offer to search alternative addresses the likely goal without assuming timing. Noticeable waiting for a simple question. No grade or root-cause analysis.
## Status
Scheduled scenario executed; clean isolation not independently verified. Save and readback required before counting as executed.
