# Record & Replay — primary integration evaluation architecture
User architectural decision: execute the real agent against authorized real providers, capture every request and response at the provider adapter boundary, then execute the same agent against replay stubs. Handwritten fixtures remain unit tests only.

## Recording
Capture provider, operation, canonical request arguments, sequence, virtual timestamp, latency, response or typed error, schema version, and provider freshness. Also capture synthetic user messages and location events, clock and agent configuration/version. Preserve repeated calls and ordering. Strip credentials and personal data before persistence; do not publish provider payloads unless terms permit. Store restricted recordings outside public GitHub. Never record private user journeys by default.

## Replay
Inject a provider interface into the real agent. Use the same interface for live, record and replay adapters. Replay must have no live fallback; unmatched requests fail explicitly. Match canonical arguments and occurrence index; support independent ordering where safe. Reset cassette state and virtual clock for each run. Report unused interactions separately (changed agent may legitimately call fewer tools). New requests require an authorized new recording, not invented responses. Deny external provider network access in test environment. Model inference is separate from provider replay; log model version and repeat stochastic runs.

## Dynamic tests
Replay timestamped user location and messages with a virtual clock. Derive fault variants (timeout, stale data, delay, missed connection) explicitly from recordings and label them synthetic. Keep immutable original recordings, separate held-out recordings, and independently verified outcome labels. Replay does not prove historical ground truth or current provider availability; run live integration checks separately.

## Implementation sequence
1. Define provider adapter protocol and cassette format.
2. Implement record/replay wrappers and privacy validation.
3. Unit-test repeated calls, mismatch, errors, ordering, redaction and clock.
4. Integrate authorized Databus first without changing production deployment.
5. Record a synthetic journey using real provider calls, subject to terms.
6. Replay with actual agent, assert zero provider network calls, evaluate independently.
7. Add dynamic scenarios and CI; expand to other providers only after authorization.

Status: architecture specified, not implemented or validated yet. Existing reference.py is a unit-test policy, not the agent under test.
