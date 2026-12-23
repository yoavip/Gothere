# FreeBus Lite — experimental candidate generator

Goal: return a few plausible scheduled itineraries quickly; GoThere can then
split them into segments, check schedule, explore alternatives and evaluate
historical/live transfer risk independently. This is not a new full-scale
national planner. Inspired by the round-based RAPTOR search in
[FreeBus](https://github.com/freebus-co-il/freebus/tree/c4c9e2213ffb355cbd748e16093333c62e094347)
(MIT, copyright 2026 Sagi Shalom). Independent Python implementation.

## Run locally

1. Download an official Israeli GTFS archive through the existing feed/data
   infrastructure (ensure its service calendar covers the requested date).
2. Build a small corridor snapshot by selecting **GTFS route IDs** (not line
   numbers). The script streams stop_times, selects active calendar services,
   handles calendar exceptions and 24+ hour times, and skips frequency
   templates and rides with missing times.

       python build_lite_snapshot.py israel-public-transport.zip 2026-12-25 /tmp/lite.json ROUTE_ID_1 ROUTE_ID_2
       export FREEBUS_LITE_SNAPSHOT=/tmp/lite.json

   Alternatively materialize complete Databus gtfs_ride_stops rides into a JSON
   object containing source and rows. Do not use paginated/truncated rides as
   complete input. Databus IDs may be date-specific and distinct from raw GTFS
   IDs; do not combine namespaces. Public stop codes are returned as metadata.
3. Call the existing plan_journey with provider=freebus_lite, origin=stop:<GTFS
   ID>, destination=stop:<GTFS ID>, and exactly one timezone-aware time anchor.
   The auto provider order is unchanged. No Google quota is spent by Lite.

## Limits (intentional)

- At most 50,000 rows / 12 MB file, 12-hour time window, up to six
  transfers. One best candidate per boarding count, not a list of all paths.
- Exact same-stop transfers only, with a five-minute buffer. No geocoding,
  walking assumptions, nearby stops, car pickup, footpath routing, fares,
  historical risk or realtime information. These remain agent tasks.
- Raw GTFS loader handles one service date; to cover service-day crossover
  or wider dates, build and combine the relevant days with retained IDs.
  DST transition dates need separate validation.
- Coverage is always partial; no_candidate_in_snapshot is not proof of no
  service. A configured file is not proof of provider health.
- Full-feed acquisition/refresh and corridor selection are next steps.
  Start by building a useful northern-to-Eilat corridor from existing
  departures and routes. Benchmark real direct, multi-transfer, overnight,
  train/bus and Friday journeys against the official schedule.
- The provider is explicit and disabled until FREEBUS_LITE_SNAPSHOT is set.
  Deployment and automatic selection require verified coverage/latency.

## Tests

    python -m unittest test_freebus_lite test_journey_router test_route_gateway

Synthetic unit tests cover forward/reverse, transfer safety, mode limits,
permissions, malformed schedules, partial coverage, opt-in routing, calendar
exceptions, after-midnight times.
