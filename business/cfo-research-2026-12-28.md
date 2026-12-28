# CFO research — 2026-12-28 21:04 Israel
Status: research and hypotheses, not founder-approved commercial decisions. No spend, recruitment, external outreach, or deployment authorized.

## Executive decision
Israel first. Treat Yalla as the B2C proof/feedback client and Gozar as the potentially monetizable independent B2B data product. Do not sell raw public data as a moat. Sell measured quality, normalization, lineage, freshness, historical reliability, operational support and a contractual service level only after evidence supports it.

## Distribution findings (official sources checked 2026-12-28)
- ChatGPT Sites: current OpenAI Help Center says availability is Plus, Pro, Business and Enterprise; explicitly says Sites is not available on Free or Go. Public viewing and connected-app access are distinct; an external viewer does not inherit the creator's connected app permissions. Therefore Sites is not a viable Free-first authoring/distribution path on present evidence. [OpenAI Sites](https://help.openai.com/en/articles/20001339-creating-and-using-chatgpt-sites)
- ChatGPT Plugin Directory: public publication is possible after ZIP submission, automated checks, review, approval, and explicit publish. A stable public HTTPS MCP URL is required; individual/business identity verification is required. Published listing can be found by direct listing URL or search. Whether the exact current package qualifies and is usable by Free on Android/iOS remains untested. [Submission](https://developers.openai.com/plugins/deploy/submission) [Review/distribution](https://developers.openai.com/plugins/deploy/app-review)
- Current owned GoThere plugin listing retrieved from Plugin Creator: USER scope, PRIVATE, version 1.0.1. This is direct account evidence, not a public listing. No publication or permissions were changed.
- Claude: remote custom MCP connectors available on Free; Free limited to one. Mobile connector installation is beta; web/Desktop are primary setup. Anthropic cloud reaches the public MCP endpoint, so server must be publicly reachable. Android/iOS usability still requires fresh-device tests. [Claude custom connectors](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) [Mobile/connectors](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities)
- Native app alternative (not authorized now): Apple requires IAP for digital features/subscriptions except specific storefront entitlements; auto-renewing subscriptions must provide ongoing value and at least 7-day periods. Google Play generally requires Play Billing for digital goods/services. Push must be opt-in and not required for core function. [Apple guidelines](https://developer.apple.com/app-store/review/guidelines/) [Google Play payments](https://support.google.com/googleplay/android-developer/answer/10281818?hl=en)
- Recommendation: preserve ChatGPT Free as primary founder requirement, but do not count Sites as a Free path. Pursue Plugin Directory eligibility as a gated investigation, not a promise. Keep Claude Free as secondary technical fallback. No PWA/native app work without founder decision.

## Four-cell matrix
| Cell | Official capability evidence | Current project evidence | Status |
|---|---|---|---|
| ChatGPT Free Android | Sites unavailable Free; public Plugin Directory path exists after review | owned plugin is private; no fresh external Free install | Blocked for Sites / directory unverified |
| ChatGPT Free iOS | same | no fresh external install evidence | Not verified |
| Claude Free Android | Free custom MCP; mobile beta | founder previously reported partial browser setup; tier/device trace not independently reverified | Partial historical evidence |
| Claude Free iOS | Free custom MCP; mobile beta | no fresh device trace | Not verified |

No actual Free account was available in this run for end-to-end UI test. A successful server smoke or a marketplace metadata commit is not an installed user or a first journey.

## Product and monetization
### Yalla B2C
Free: core route planning, basic real-time lookup, uncertainty labels, alternative suggestions, and safety-critical disruption information. Candidate paid value (only after proven): trip monitoring, proactive disruption/replanning, transfer-risk alerts, saved recurring commute and household coordination. Avoid charging for access to public timetable facts.
Suggested price tests (hypotheses, not market evidence): ₪14.90, ₪19.90, ₪24.90 monthly; compare monthly vs annual only after 4-week retention. Usage packs are a fallback if monitoring cost is highly variable. Do not collect payment or display an upgrade flow in ChatGPT; OpenAI Plugin Guidelines must be checked for commerce restrictions before any plugin upsell.
Charge only after the user experiences repeated successful journeys and sees measurable avoided missed connections/time loss. Pilot first, then a transparent willingness-to-pay test (randomized price cards or non-binding waitlist, no payment) and 10–20 structured interviews. Gate: >=3/10 express a credible choice at a stated price, >=6/10 repeat in week 2, >=5/10 still active week 4, and cost per successful trip measured. Small sample is directional only.

### Gozar B2B
Priority segments:
1. Journey-planning and mobility apps needing normalized real-time + historical reliability.
2. Developers/AI agents needing a stable transport API and source/uncertainty provenance.
3. Operators/authorities needing service reliability, missed-trip and punctuality analytics.
4. Employers/campuses/tourism platforms needing dependable commute intelligence.
B2B packaging hypothesis: sandbox/free low quota; Developer ₪290/month; Commercial API ₪1,490/month with quota; analytics/SLA pilots ₪5,000+/month only after procurement discovery and proven data quality. These are price probes, not market prices or offers. Prefer usage-based overage with hard caps, plus enterprise annual licence/SLA. Never promise SLA until monitoring, coverage and contractual data rights exist.
Two-way incentive: discounted quota or richer historical reliability for clients who contribute lawful, quality-scored observations; contributors never receive access to passenger identity/location. Do not sell raw passenger traces.

## International market screen (not rollout approval)
Ranked by accessible data and licensing evidence, not by proven buyer demand:
1. Netherlands — NDOV says nationwide operator data is CC0 and commercial projects are supported; real-time includes BISON/SIRI and best-effort feeds, while higher reliability requires agreement/SLA. Strong first research candidate, but source infrastructure and feed completeness must be measured. [NDOV](https://www2.ndovloket.nl/) [Realtime](https://www2.ndovloket.nl/realtime)
2. England/UK — BODS covers local bus timetable, vehicle location and fares and is freely available for commercial/non-commercial use; SIRI-VM positions are required at 10–30 second supply cadence. Scope is bus-focused and Scotland/Wales/rail require separate assessment. [GOV.UK](https://www.gov.uk/guidance/find-and-use-bus-open-data) [SIRI-VM](https://www.gov.uk/government/publications/technical-guidance-publishing-location-data-using-the-bus-open-data-service-siri-vm/technical-guidance-siri-vm)
3. Switzerland — national GTFS and GTFS-RT feeds, API key for service data; open-data terms allow processing/analysis/publication, but rate limits and possible paid contract at higher service usage; source-by-source terms still matter. [GTFS](https://opentransportdata.swiss/en/cookbook/timetable-cookbook/gtfs/) [GTFS-RT](https://opentransportdata.swiss/en/cookbook/realtime-prediction-cookbook/gtfs-rt/) [Terms](https://opentransportdata.swiss/en/terms-of-use/)
4. Singapore — LTA API permits commercial and non-commercial use under Singapore Open Data Licence; published ceiling 10m calls/day, subject to change/suspension. Good bounded API experiment, but product breadth and buyer demand need validation. [LTA API terms](https://datamall.lta.gov.sg/content/datamall/en/api-terms-of-service.html)
5. Germany (exploratory) — GTFS.de publishes aggregated GTFS-RT under CC BY-SA 4.0, updated every 10 seconds, with explicit no completeness/availability/correctness guarantee. Share-alike and source/operator coverage need legal review. [GTFS.de](https://gtfs.de/en/realtime/)
Pilot for any market: no deployment. Offline ingest a small city/region feed, validate licence and data lineage, score 30 days of feed freshness/coverage and paired arrivals; only then conduct buyer discovery with founder permission. No international outreach or spend authorized.

## Unit economics model (scenario, not observed)
Variables to measure per 1,000 successful API queries: upstream calls and billable elements, bytes, CPU, DB writes/storage, retries, AI input/output tokens, p50/p95 latency, support time, and licence fees. Free data is not free to normalize, monitor, retain or serve.
Hosting reference: Render lists $7/month for 0.5 CPU/512 MB service and $25/month for 1 CPU/2 GB; workspace Pro $25/month plus compute. This is a public price reference only, not a selected vendor or full production budget. [Render pricing](https://render.com/pricing)
AI spend must be measured from selected model and token profile; do not infer cost from a generic model price. No external AI spend authorized.

Illustrative Yalla subscription model:
- Price ₪19.90 incl VAT 18%; net ex-VAT = ₪16.86.
- Paid-user direct cost assumption ₪3/month; free-user cost assumption ₪0.50/month; fixed monthly cost assumption ₪3,000; no salary, marketing, support labour, tax beyond VAT, or acquisition cost.
- Scenario A store/payment fee 15% of gross price (assumption, not a verified fee for this product): 3% conversion contribution/active user ≈ -₪0.16 (no break-even); 5% ≈ ₪0.07 (break-even ~43,500 active); 10% ≈ ₪0.64 (~4,700); 15% ≈ ₪1.28 (~2,350).
- Scenario B 3% fee assumption: 3% conversion ≈ -₪0.03 (no break-even); 5% ≈ ₪0.19 (~16,000); 10% ≈ ₪0.88 (~3,420); 15% ≈ ₪1.56 (~1,920).
These are sensitivities only; verify fee by country/storefront/payment route and actual costs. The previous 2026-12-28 17:00 model's break-even numbers were incorrect because weighted contribution and fee base were not applied consistently; this document corrects the arithmetic, not the underlying assumptions.

## Metrics and pilot gates
- 10 consenting real people, 30 days from first real use; no test accounts counted.
- Install to first valid journey <=120 seconds, measure each of four cells independently.
- 8/10 first successful trip; 6/10 repeat by week 2; 5/10 active at week 4; 3/10 credible non-binding paid-intent at an explicit price.
- Track consent version, pseudonymous ID, channel/OS/plan, install duration, journey outcome, provider fan-out/cost/latency, prompt/app version, weekly retention and deletion. No raw prompts or precise location by default. Obtain explicit separate consent for any location/report contribution.
- Expand to 100 only after QA/security/retention review and unit costs.

## Architecture requirements to CTO/QA
- Gozar REST is canonical and MCP is an adapter; versioned endpoints, per-client keys/scopes/quotas, provenance, freshness, confidence, data licence metadata, idempotent observation ingestion, deletion/retention, audit and usage metering.
- Keep route planning separate from trip monitoring and historical analytics; cache shared upstream observations so cost does not scale linearly with passenger polling.
- Instrument cost per successful journey and per 1,000 API calls; hard quotas and fail-closed paid-provider budgets.
- QA scorecard must report eligible/matched sample counts, MAE/P90, calibration, freshness, coverage, p95 latency, missing/ambiguous data and source lineage. No SLA or accuracy marketing claim before matched independent ground truth.

## Decisions / open items
- Founder decision recorded 2026-12-24: two products, Gozar independent data service, Yalla first client, MCP optional. PR #48 remains open and unmerged; vision is not implementation.
- No international deployment, public plugin release, recruitment, collection of personal data or paid provisioning approved.
- Current blocker: ChatGPT Sites unavailable to Free; public plugin directory eligibility and actual Free mobile install remain untested. Claude Free remote MCP is documented, but mobile setup is beta and the four-cell matrix remains incomplete.
