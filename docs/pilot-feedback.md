# Pilot feedback (#62) — staging and acceptance

Status: draft implementation only. Do not enroll a real traveler before production auth, consent, privacy, retention, mobile onboarding and journey/feedback smoke have been verified.

## Operator configuration

Set `PILOT_ENABLED=1` only after the review and controlled synthetic smoke are ready. Set `PILOT_INVITE_TOKEN` and `PILOT_ADMIN_TOKEN` as **different**, randomly generated secrets (at least 32 characters, e.g. `secrets.token_urlsafe(32)`). Store them in Render's secret configuration, never in Git, chat, URLs, or tool arguments. Central `DATABASE_URL` with TLS is mandatory; there is no filesystem fallback. The admin secret is never provided to a passenger. Turning off PILOT_ENABLED blocks enrollment, feedback and pilot operation; existing sessions can still be revoked and administrators can export using their credentials. Keep the DB and admin config present for automatic hourly cleanup.

## REST contract (POST JSON, HTTPS, Authorization: Bearer <credential>)

- `/api/v1/pilot/start`, invite credential, body `{"consent": true}`: returns pseudonymous session_id and session_token. Before calling, explain purpose, fields stored, 30-day session expiry, optional comments and deletion. Do not transmit names, personal details, precise location, military travel or conversation transcripts in feedback.
- `/api/v1/pilot/operation`, session credential, body `{"session_id":"<id>","operation":"scheduled_arrivals","arguments":{"stopCode":"<public stop>","line":"<public line>"}}`: calls normal vetted GoThere operation, returns an event_id and result. Allowed operations: plan_journey, scheduled_arrivals, live_arrivals. A completed provider error also has an event ID. The result is not stored in pilot telemetry.
- `/api/v1/pilot/feedback`, session credential, body `{"session_id":"<id>","event_id":"<event id>","rating":4,"category":"accuracy","outcome":"arrived"}`. Category: accuracy/routing/usability/other. Outcome: arrived/missed/abandoned/unknown. Optional comment requires explicit approval (`approved:true`); do not send sensitive details. An event ID is optional for general feedback, but must be from this authenticated session if supplied.
- `/api/v1/pilot/export`, admin credential, body `{}`: latest up to 1,000 feedbacks with attached allowlisted operation metadata; no session tokens. Do not treat this bounded export as an exhaustive history.
- `/api/v1/pilot/revoke`, session credential, body `{"session_id":"<id>"}`: deletes session and dependent feedback/events. A new session requires consent again.

A mobile-friendly manual feedback form is served at GET /pilot (same origin). It accepts the invite, confirms consent, and submits/revokes with credentials in memory only. General feedback does not require an event ID; to correlate a journey, supply the event_id returned by an authenticated operation. The user must keep session credentials safely if they want to return after closing the page.

Never send credentials via URL or paste them into chat. Only use a trusted HTTP client that can set Authorization securely. For MCP, tools `pilot_operation` and `submit_feedback` also require the session bearer in the underlying HTTP connection; secrets are not model tool arguments. The current public connector does not establish such a bearer automatically; mobile/free-account onboarding remains an explicit acceptance gate. Anonymous existing tools remain unchanged.

## Verification

- CI runs isolated unit/API tests and a disposable PostgreSQL 16 service; test code disables TLS **only** for that exact local database. Production connections require TLS.
- Pilot tests check separate sessions, auth-before-provider, explicit comment approval, event ownership, redaction, quota, provider failure, committed storage through a fresh database connection, revocation and expiry. Actual process restart is an additional production smoke.
- Telemetry stores server-generated event ID, session UUID, operation name, elapsed time, release SHA, allowlisted provider/status/evidence type, evidence counts, and provider latency/status summaries. For pilot operations the existing raw provider capture is suppressed (including parallel live lookup workers). Generic operational metadata remains independent of pilot IDs, and public transit caches remain bounded in memory.
- Full chat, location, route/stop IDs and raw provider results are not automatically persisted by pilot telemetry. Explicitly opted-in comments are text; users must omit private details. No external transcript export.
- Remaining release gates: exact-head CI including all regressions; reconcile main vs production SHA; verify deployment isolation and acquire release mutex; configure separate secrets; run authenticated synthetic production cycle (scheduled and live), restart durability, revoke and verify deletion; Android/iPhone and eligible free-account authentication tests; record successful journeys. No real passenger enrollment until then. Record actual latency, status and version in Issue #62.


The operator can run `python scripts/pilot_smoke.py` under the verified release lock after enabling pilot on production. It prompts privately for distinct credentials; runs only two fixed public-stop queries, checks consent, correlation and release SHA, pauses for an independently verified restart, rechecks export, and revokes the synthetic session in `finally`. It fails on missing evidence and never prints raw provider or admin payloads. Do not run against an unverified deployment or include real passenger data; independently confirm live GPS evidence, actual restart, MCP smoke and device onboarding before acceptance.

Production baseline, 2026-12-28 (SHA b6839537c228c6ea3a367ab134337d27eed3aaa7): stop 52394 / line 301 returned no matching service (scheduled 0:05, live 0:07); querying stop without line returned 991, 541 and 442 in 0:05. Line 991 live returned 3 scheduled departures and fresh GPS from openbus_raw and stride in 0:19, but no matched observed arrivals or independently verified ETA. The synthetic smoke now uses 991 and requires actual fresh GPS evidence; no-service provider results are not recorded as successes. These are public transit test fixtures, not passenger journeys.
