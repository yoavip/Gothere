# Live vehicle gateway — release and verification

The production entrypoint is `server.py` (Render). New read-only tool:
`live_vehicle_positions(line_ref="13398", mode="merge")`. Use the Ministry route
reference rather than public number. Modes: fallback (first fresh source), compare
(parallel, best fresh candidate), merge (exact journey/operator/vehicle/start
identity, newest report, retain individual evidence). Every report carries source,
response time, cache hit, freshness, rejected counts, coverage/truncation and
comparison distance/time. The three OpenBus paths share a MOT SIRI upstream.
Availability redundancy is not independent ground truth or a guarantee of nationwide
coverage. The 180-second cutoff is a pilot threshold, not an SLA. Track stop ETA
separately; AllActiveTripsFilter provides GPS, not arrival predictions.

Deployment gate: `python -m unittest test_live_gateway -v`; existing CI and
`python smoke_production.py` (tool discovery); then
`python smoke_live_production.py <active-MOT-line-ref>` against the deployed endpoint
for two fresh paths and matched vehicle evidence. No Autoto API calls in this tool.
A line with no buses is inconclusive. Repeat across operators, routes and hours.
Accuracy needs independently observed position or arrivals; discrepancy between
reports captured at different times is not error. Log evidence and samples before
claiming accuracy. A rollback removes only the new tool and dependency.

Measured pre-deployment 2026-12-22 around 20:39 Israel, line ref 13398:
OpenBus Raw 9.119s, GPS age 57.3s, 1 unique vehicle; Stride Lite 2.046s, 163.3s,
1 unique vehicle; Stride REST 9.741s, no fresh rows. Same trip/vehicle matched;
106s timestamp difference, 937.6m displacement (not a GPS error). Parallel total
9.745s. Sample size one per source, no accuracy claim. Earlier raw snapshot
contained 5,899 records and was 169,995 compressed bytes. Another unbounded
Stride result had future timestamps (2038), motivating an upper timestamp bound.

Sources: https://github.com/hasadna/open-bus-siri-requester/blob/main/SIRI.md and
https://github.com/hasadna/open-bus-siri-requester/blob/main/open_bus_siri_requester/storage.py ;
https://open-bus-map-search.hasadna.org.il/stride-lite-status ;
https://open-bus-stride-api.hasadna.org.il/docs .
No credentials or personal requests stored. Ephemeral bounded in-memory cache;
persistent historical capture and direct MOT authorization are separate tasks #11/#13.

Second measurement through locally served actual MCP tool around 20:40:
Raw 3.934s, GPS 45.5s old; Lite 2.804s, GPS 122.5s old; Stride REST 2.678s
with no rows. Total tool call 3.960s; single matched vehicle; 77s/526.1m between
newest reports. Additionally the earlier Raw and later Lite reports at the exact
timestamp 18:38:10 UTC for the same journey had identical lat/lon (one matched
same-time observation, 0m disagreement; not independent accuracy).
