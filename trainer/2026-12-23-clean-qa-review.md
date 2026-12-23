# Trainer review — Clean QA backlog, 2026-12-23
Status: seven repository reports read; one latest scheduled attempt also inspected. Review is not a formal independent QA pass/fail. Instruction revision 0.11 commit 1d320f84624f0e1bd2b5c98e267038eed4fe810a, blob 0b5424a13086beeb98e86c2269857f00717174e9.

| Report (qa/) | Instruction version/blob where recorded | Evidence and disposition |
|---|---|---|
| 2026-12-22-2244.md | not specified | FreeBus unconfigured; component only, no E2E. CTO #30/#32; no new behavior rule needed. |
| 2026-12-22-2340-direction.md | ba4eb505 | Correct stop, no alternate search offer despite next departure only next evening: addressed 0.6. |
| 2026-12-22-2345-direction-retest.md | 5777a519 / 0.6 | Warning and alternative offer improved manually. Preserve; not independent clean evidence. Capabilities extraction error not proven server failure; #25. |
| 2026-12-22-2349-direction-scheduled.md | 5777a519 / 0.6 | Warning/offer preserved; tool wall 0:23; full E2E unmeasured, isolation not verified. |
| 2026-12-23-0050-distance.md | 5777a519 / 0.6 | Fixture numbers surfaced without live vehicle identity; real tool timeout. Ask identifiers first; no fixture injection. 0.9/0.11 and separate production distance case. CTO #25/#19. |
| 2026-12-23-0250-direction-multiturn.md | 9964177d / 0.8 | Natural follow-up to exact address and three candidate routes; clear limitations. Exact endpoint unresolved; downstream legs and life cycle not checked. Transit wall 1:07, individual E2E and time to first route unmeasured. 0.11: endpoint recovery, explicit per-option verification, bounded shared downstream checks and progressive result. CTO #23/#26 for endpoint support. |
| 2026-12-23-beit-keshet-eilat-progressive-results.md | 5777a519 | Manual founder feedback: repeated origin questions and delayed first answer, manual routing worked. Already addressed in 0.7; repeat #21, not a new rule. |
 
Latest scheduled Clean QA 07:50 Israel: no verified GitHub/GoThere access, no case executed, no saved report. Treat as blocked, not coverage. Other run records without accessible report detail are not marked reviewed. No independent Google Maps baseline or actual arrival ground truth available in these seven reports.

## Before/after checks (instruction review, not runtime)
- Existing 0.7/0.8/0.10 specify early verified results and exact endpoints, but do not explicitly define what to do when a partial provider candidate is useful and its exact address and downstream legs remain unverified. New 0.11 names the recovery action, verification granularity, and shared leg checks without contradicting the official-schedule-first and exclusive GoThere rules.
- For the multistep 840 scenario, after an exact lookup fails, report the actual endpoint and offer one disambiguating option. Reuse common legs, verify downstream legs and retain partial labels until complete. Do not infer exact house or live times from provider estimates.
- For a vague bus-distance prompt with no identified trip, ask the missing identifiers instead of surfacing hidden fixture values.
- No formal production retest performed by trainer. No code, provider configuration or product preferences modified.

## Next Clean QA
Regression G: direction → yes → exact address from the current randomized bank. Use fresh AGENT.md 0.11 or later and fresh GoThere data; record exact endpoint resolution or fallback, verified vs candidate legs, gross vs net wait, first useful candidate vs first complete verified route, time to each where measurable and total M:SS. Check downstream schedule/live relevance, and independent Google Maps validation only after agent execution under existing QA instructions. If unable to run, leave pending and document blocker. Observe, don't grade. Retain existing queues for other regressions.

Future trainer runs should read this ledger and append a dated review for new reports; re-open findings after regression evidence. 
