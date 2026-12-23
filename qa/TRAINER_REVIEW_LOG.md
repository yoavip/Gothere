# Trainer QA review ledger
2026-12-23 12:53 Israel. Reviewed all seven reports returned by main qa directory. No new report relative to prior trainer summary. Current instructions 0.11 reported; historical tested versions below. No clean production validation established. Timing columns first actionable UI / total UI: unavailable for all seven; tool timings are not UI timing.

| Report | Tested instructions | Evidence / UX | Priority / owner / status |
|---|---|---|---|
| 2026-12-22-2244.md | not recorded | Component planner not configured, 0:03 tool; no journey or independent comparison | P0 CTO existing #13/#16; blocked |
| 2026-12-22-2340-direction.md | blob ba4eb505 | Correct stop and scheduled label; next departure tomorrow, no goal recovery; tool sum 0:41 | P1 trainer rule already added; clean retest pending |
| 2026-12-22-2345-direction-retest.md | 0.6 blob 5777a519 | Warning and alternative offer; ambiguous timing appropriately clarified; batch 0:12 | Preserve; manual evidence only |
| 2026-12-22-2349-direction-scheduled.md | 0.6 | Same recovery; tool wall 0:23; no alternative search needed yet | Preserve; isolation unverified |
| 2026-12-23-0050-distance.md | 0.6 | Distinguishes distances, asks line/stop; synthetic fixture and timeout, not live coverage | P1 QA use live catalog and adaptive discovery per REAL_WORLD; pending |
| 2026-12-23-0250-direction-multiturn.md | 0.8 | Natural exact destination question; 3 candidates, first boarding verified, downstream and net transfer not verified, exact address unresolved; tool wall 1:07 | P1 CTO #26/#25; QA J rerun; no false complete-route claim |
| 2026-12-23-beit-keshet-eilat-progressive-results.md | 0.6 blob 5777a519 | Manual decomposition yielded alternatives and backup, repeated questions and delayed presentation; nominal margins not net | P1 QA #21/K clean rerun; behavior rule already present |

## Next QA handoff
Prioritize J multi-turn and K under freshly loaded current AGENT.md; record version/blob, first actionable answer and total UI elapsed m:ss or unavailable, repeated questions, every downstream verification and net transfer buffer. Preserve partial status when endpoint unresolved. Do not count manual/simulated runs as clean coverage. Existing #21 and #26 cover relevant gaps; avoid duplicate issues. No prompt change justified by these already-addressed reports alone; no production rollout claim. Ledger is append-only by review cycle; future reports must be read before marking reviewed.

## 2026-12-23 20:53 Israel
Direct qa directory listing: same seven reports, zero new files relative to ledger; no claim about reports elsewhere. AGENT.md 0.12 verified blob 8d1a2a18f12c5bbf840738184c5a0e41cefb5a33. Acceptance protocol v0.2 / scenario N committed and read back, blob 51973107eb062f4a3b5f59aa58ee7a7f805b4d21. New issue evidence #37/#38: observed GPS then history gap, identity ambiguity and duration arithmetic; technical ownership remains CTO, behavioral regression N covers no false cancellation, no identity guessing and stale location. J/K/N clean execution and UI timings remain pending. No production verification.
