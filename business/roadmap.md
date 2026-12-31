# Pilot roadmap — updated 2026-12-28 21:04 Israel

Founder target (proposed, not commitment): 10 consenting real users by 2027-01-03, then 100; both ChatGPT and Claude, Android/iOS, Free accounts; first successful journey <=120s. No recruitment or spend without approval.

## Latest evidence
- Repository: public yoavip/Gothere, default branch main; authenticated connector confirms admin/push access.
- Founder vision: PR #48 remains OPEN, unmerged. Read docs/product-vision.md on branch docs/community-verified-vision-2026-12-24. Gozar independent bidirectional REST data service; Yalla first client; MCP optional. Vision is not implementation.
- Plugin Creator listing read live 2026-12-28: Gothere MCP is USER scope, PRIVATE, version 1.0.1. No permissions or publication changed.
- Current official OpenAI Sites Help page says Sites available Plus/Pro/Business/Enterprise and explicitly not Free/Go. External viewer access does not grant connected-app access. Thus Sites is not a verified ChatGPT Free distribution route.
- Official Plugin Directory submission exists: ZIP + automated checks + review + approval + explicit publish; stable public HTTPS MCP and individual/business identity verification required. Actual package eligibility, approval, Free plan access and Android/iOS use remain unverified.
- Claude official docs: remote custom MCP available Free, one custom connector limit; mobile installation beta, web/Desktop primary setup. Historical founder Android partial connection only; no current independent 4-cell proof.
- PR #63 remains draft, not merged; describes partial #62 feedback/auth foundation and explicitly not ready for merge. #62 remains open.
- #69 created for P0 Free/Sites/plugin distribution evidence; #70 created for Gozar commercial readiness, licence matrix and unit-cost measurement.
- Live Gozar server probe: commit 221de47bdcc8d498d11ad5335fa922f23edc51b7, MCP contract v2, 16 tools. Providers: databus, busbuzz, google_routes; live positions list openbus_raw/stride_lite/stride. Route planner is Google Routes only; FreeBus not configured; automatic Google selection enabled; monthly quota configured 1,000. Provider capture central store reports verified, but current process counters are central_writes=0, spooled=0, capture_errors=0. Recent central counts include OpenBus/Stride events, but this does not prove current process writes. No new verified pilot user or first-journey evidence in this run. CI evidence: no combined-status entries returned for short SHA d02fb448; this is not a CI pass/fail result. Historical main verification 116 passed / production smoke 24 failed (run 51756423874) remains last recorded baseline until a new full run is verified.

## Critical path / forecast
1. #8/#69: CTO determine public Plugin Directory eligibility and package readiness; QA verify fresh Free Android/iOS installs and first journey; Trainer prove canonical instructions.
2. #11/#70: durable permitted provider capture and cost metering; preserve licensing/privacy gates.
3. #62/#63: authenticated opt-in feedback/telemetry, deletion, retention, integration and production verification.
4. QA independent end-to-end acceptance across four cells, <=120s install-to-first-success; COO readiness; founder recruitment approval.
Forecast: 2027-01-03 ten-user goal HIGH RISK / not currently credible. No fresh Free install, no E2E evidence, PR #63 draft, and no confirmed agent estimates in this run. Do not infer a revised delivery date from issue creation.

## Work requests
- #69 CTO + QA + Trainer: evidence and owner/ETA for public plugin path and four-cell Free matrix. No public publish or spend without founder approval.
- #70 CTO + QA: source-specific commercial rights, API readiness, data quality and per-1,000-query cost evidence.
- #62/#63: preserve consent, auth, retention/deletion and telemetry gate.
Owners are roles only; GitHub issues currently have no assignees. Requested ETAs are not yet received.

## 30-day pilot gates
10 real consenting users; first successful journey <=120s; 8/10 first trip, 6/10 repeat week 2, 5/10 active week 4, 3/10 credible non-binding paid-intent at explicit price. No payment. No precise location/raw prompts by default. Expand to 100 only after quality, privacy, security and unit-cost review.
