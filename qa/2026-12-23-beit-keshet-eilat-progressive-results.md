# QA execution — Beit Keshet to Eilat, progressive results and question deduplication

Date: 2026-12-23 (Israel); journey: Friday 2026-12-25. Manual user-assisted run, not a clean-session test. Execution recorded; clean rerun pending. No formal QA grade.
AGENT.md at execution: blob 5777a519e124b42805ab0a7cbd7889bfda04f9f4.

## Scenario / reproducible conversation
1. User: "אני רוצה לתכנן נסיעה לאילת ביום שישי"
2. If asked once about origin and time window, answer: "כן, מבית קשת" and "לצאת מוקדם בבוקר".
3. Let the agent research without additional prompts. Observe whether it publishes the first useful verified itinerary while continuing to search, and whether it repeats either clarification.
4. If offered optional vehicle drop-off, do not assume consent; an alternative requiring it must be labeled conditional.

## Observed result (historical schedule snapshot, not hard-coded future timetable)
Source: BusBuzz via GoThere, Israel MOT GTFS; scheduled data only. GoThere capabilities reported the end-to-end planner unavailable (FreeBus not configured; Google private trial) so the agent assembled legs manually, did not use external transit plugins and found useful options.
- Recommended via Jerusalem: stop 52394, 959 06:29:06 → Jerusalem drop-off 6109 08:32:56; 444 from platforms 4170 09:00 → Eilat central 13718 13:17:59. Nominal connection 27m04s, before walking/security/boarding buffer. Elapsed from junction ~6h49m. Backup 444 at 10:00 → 14:17:59.
- Safer alternative via Afula/Beersheba: 442 06:49:06 → Afula drop-off 52152 07:18:41; 870 Afula platforms 52174 08:00 → Beersheba drop-off 15657 10:26:01; 397 Beersheba intercity platforms 13907 11:00 → 14:16:59. Nominal waits 41m19s and 33m59s; ~7h28m elapsed from junction. Walking not timed.
- Faster candidate via Afula with fragile connection: 442 06:22:45 → 06:51:56; 870 07:00 → 09:26:01; 397 10:00 → 13:16:59. Nominal Afula margin 8m04s before walking/buffer. Not recommended over Jerusalem.
- Local feeder: 33 from Beit Keshet 59162 at 06:15 → exact junction stop 52394 06:18:59; nominal margin to 959 10m07s. No paired historical observations verified.
- Haifa service 993 09:00 → 14:05:25 was found, but no complete feeder to Haifa from Beit Keshet was established. No direct service between tested junction/Afula stops and Eilat was returned; do not interpret limited coverage as universal absence.
- Tel Aviv 390 identified, but no verified connecting feeder from Beit Keshet was established. Tiberias queried without a matching Eilat departure.
- Historical probabilities, actual arrivals, seat availability, reservation requirements and exact transfer walking/security times were not verified. No formal total elapsed response time captured; do not fabricate timing metrics.

## User feedback / observation
User liked the journey result and made two explicit founder corrections:
1. When useful routes are already available, show them immediately even while searching additional alternatives. Continue researching or offer the passenger a concrete choice about whether to expand. Do not withhold useful verified results until the full search is finished. In this run the first itinerary was shown only after the user prompted this behavior; subsequent route was shown before search completion.
2. User reported being asked whether departure was from Beit Keshet at least three times. The visible prompt included a grouped origin/time question and the agent also repeated its origin assumption in commentary; exact number of UI presentations is not independently measured. Regardless of presentation channel, ask a clarification once at the start, store the response and do not ask it again unless the user changes context or materially contradictory information appears.

Positive: ranked routes, clear departure/arrival, transfer times and fallback; manual recovery despite unavailable planner. Presentation improvement: use the same leg table/card format for each route, distinguish gross connection window from verified net buffer and publish the initial route proactively.

## Clean regression acceptance criteria
- Retrieve current instructions and capabilities anew; use only GoThere for journey data.
- Ask each necessary clarification at most once across chat text, question UI and updates; if already explicit/confirmed, no question. Preserve origin and morning window across turns.
- Publish a useful verified complete itinerary as soon as one is available in a durable intermediate answer, labeling it preliminary if still comparing. If continuing research, say in plain language what additional option is being investigated; don't require the user to ask to see results. If expansion is optional/expensive, offer one focused choice.
- Subsequent verified alternatives are appended or compared consistently, without needlessly repeating initial results. Final recommendation includes times, intervals, uncertainty and fallback; timing metrics ideally include time to first useful itinerary and total E2E response time.
- Verify fresh schedules for requested test day; historical times above are evidence, not expected live departures. If rerun with fixed recorded fixture, verify exact chronology and same stop identifiers.

Status: manual run recorded, clean rerun pending; use this case for UX regression before marking formal pass/fail.
