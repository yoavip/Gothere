# Google Routes in GoThere — bounded routing pilot

The existing server-side `google_plan_journey` already uses a private
`GOOGLE_MAPS_API_KEY` and the shared PostgreSQL reservation counter
(`DATABASE_URL`, 1000 attempted upstream requests/month). This change does
not add credentials, increase that cap, or use the manual demo key from
`google_routes_trial.py`.

## MCP operations

- `capabilities`: reports the configured routing providers and whether Google
  can be selected explicitly or automatically. Configuration is **not** a
  live health probe and does not spend a request.
- `route_provider_status`: retains the FreeBus report and includes Google
  configuration and quota policy, without using Google quota.
- `google_plan_journey(origin_lat, origin_lon, destination_lat, destination_lon,
  mode="TRANSIT", departure_time=None, arrival_time=None, alternatives=True,
  preferred_transit_modes=None, transit_routing_preference=None)`:
  existing raw routes response remains compatible; now supports alternatives,
  an arrival deadline for transit, preferred transit types, fewer transfers
  or less walking. For DRIVE, requests traffic-aware estimates at the
  requested departure time. WALK does not accept a time anchor.
- `plan_journey(origin, destination, depart_after=None, arrive_by=None,
  max_walk_meters=1000, max_transfers=4, results=3, modes=None,
  provider="auto")`: select `provider="google_routes"` with `lat,lon`
  coordinates. Returns a normalized `itineraries` list, filters hard
  walk/transfer/GTFS-mode constraints, preserves named stops and absolute
  provider transit times, rejects missing/contradictory fields, and labels
  Google times as estimates and walking as estimated. Stop IDs alone require
  resolving coordinates first using GoThere. Google hard GTFS filters
  support 0 (tram), 1 (metro), 2 (rail), 3 (bus).
  Direct Google transit preferences are *soft*; the unified tool filters
  the returned candidates, and zero matches is not proof no route exists.
- Google may return fewer alternatives than requested. The first boarding
  and last alighting timestamps are not necessarily door-to-door departure
  or arrival timestamps. Walk duration is provider-estimated, and net
  connection margin requires separate verification. Never label an estimate
  as independent live GPS, actual arrival, or verified historical data.

Example (synthetic interface demonstration; coordinates are public location
references, not private addresses; update date for actual usage):

```json
{"origin":"32.4,35.1","destination":"31.5,34.8",
 "arrive_by":"2026-12-25T14:00:00+02:00","results":3,
 "modes":"2,3","provider":"google_routes"}
```

## Controlled deployment

1. Preserve the existing secret environment variables and DB quota.
2. Deploy this PR only after CI/review. The explicit selection is enabled
   if both key and quota storage are configured. Existing FreeBus behavior
   remains the default if configured.
3. Automatic Google selection is enabled by default (founder approval
   2026-12-23), within the existing paid/API quota policy. FreeBus remains
   preferred when configured; otherwise Google is selected when configured.
   Set `GOOGLE_ROUTE_FALLBACK_ENABLED=false` to disable automatic Google
   selection; explicit Google selection is still available. No fallback for
   explicit FreeBus. On fallback we report the original provider/status.
4. Smoke-test `capabilities`, direct Google TRANSIT with departure/arrival
   anchors, unified explicit Google transit, DRIVE ETA, no-result status,
   and bounds on walking/transfers/modes. Use a small budget; do not use the
   live API in unit tests. Check the reserved quota before/after. Only claim
   new features are deployed after testing the actual MCP endpoint.
5. To roll back automatic Google selection set the flag to `false`. No schema change.

Credentials stay server-side, quota is reserved prior to each upstream
request, invalid requests are rejected before quota reservation, database
failure and exhausted quota fail closed, and requests never follow
redirects or retry upstream automatically. Provider result contents and
request parameters are not persisted; operation telemetry and quota count
are metadata only. Display Google Maps attribution with Google responses;
do not reuse Google route geometry on a non-Google map. Confirm applicable
Google terms, display policies and billing before wider pilot/commercial use.

Sources:
- https://developers.google.com/maps/documentation/routes/transit-route
- https://developers.google.com/maps/documentation/routes/reference/rest/v2/TopLevel/computeRoutes
- https://developers.google.com/maps/documentation/routes/policies
