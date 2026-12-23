"""Bounded schedule-only candidate search, inspired by FreeBus's RAPTOR.

Independent Python implementation; no external dependencies. Each round adds
one ride. The snapshot must contain whole, service-day-specific GTFS rides.
"""
import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

MAX_ROWS = 50_000
MAX_BYTES = 12_000_000
HORIZON = 12 * 3600
TRANSFER = 300


def instant(value):
    dt = datetime.fromisoformat(value)
    if dt.utcoffset() is None:
        raise ValueError("Timezone required")
    return dt.timestamp()


def stamp(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat()


def load_snapshot(path):
    with Path(path).open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Snapshot too large")
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("rows"), list):
        raise ValueError("Invalid snapshot")
    if not data.get("source") or len(data["rows"]) > MAX_ROWS:
        raise ValueError("Invalid snapshot provenance or size")
    return data


def search(rows, origin, destination, anchor, *, reverse=False,
           max_transfers=4, results=3, modes=None):
    """Return best candidate per boarding count in a bounded 12h window.

    Stop IDs are GTFS IDs (not public stop codes). No walking/implicit station
    joins. Only regular pickup/dropoff. Rides with inconsistent stop times
    are rejected, rather than interpolated. Never claim complete coverage.
    """
    if len(rows) > MAX_ROWS or not 0 <= max_transfers <= 6 or not 1 <= results <= 10:
        raise ValueError("Invalid search bounds")
    start = instant(anchor)
    sign = -1 if reverse else 1
    start *= sign
    end = start + HORIZON
    source, target = (destination, origin) if reverse else (origin, destination)
    groups = defaultdict(list)
    for row in rows:
        groups[str(row["gtfs_ride_id"])].append(row)
    trips, invalid = [], 0
    for ride, raw in groups.items():
        try:
            raw = sorted(raw, key=lambda r: int(r["stop_sequence"]))
            if len(raw) < 2 or len({int(r["stop_sequence"]) for r in raw}) != len(raw):
                raise ValueError("Incomplete/duplicate ride")
            route_type = int(raw[0]["gtfs_route__route_type"])
            line = str(raw[0].get("gtfs_route__route_short_name") or "")
            if line.strip().lower() in ("", "nan", "none"):
                line = raw[0].get("gtfs_route__route_long_name") or f"ride:{ride}"
            if modes is not None and route_type not in modes:
                continue
            stops = []
            previous = float("-inf")
            for r in raw:
                arr, dep = instant(r["arrival_time"]), instant(r["departure_time"])
                if not previous <= arr <= dep:
                    raise ValueError("Non-monotone ride")
                previous = dep
                stops.append((str(r["gtfs_stop_id"]), arr, dep,
                              str(r.get("pickup_type", 0)) == "0",
                              str(r.get("drop_off_type", 0)) == "0",
                              r.get("gtfs_stop__name"), r.get("gtfs_stop__code")))
            if reverse:
                stops = [(s, -d, -a, drop, pick, n, c)
                         for s, a, d, pick, drop, n, c in reversed(stops)]
            if stops[-1][1] >= start and stops[0][2] <= end:
                trips.append((ride, line, route_type, stops))
        except (KeyError, TypeError, ValueError, OverflowError):
            invalid += 1
    # Labels belong to an exact boarding round; paths are immutable tuples
    # so later improvements cannot corrupt the predecessor chain.
    previous = {source: (start, ())}
    options = []
    for round_no in range(max_transfers + 1):
        current = {}
        for ride, line, route_type, stops in trips:
            boarded = None
            for s, arr, dep, pick, drop, name, code in stops:
                if boarded is not None and drop and arr <= end:
                    b, bdep, bn, bc, path = boarded
                    if s != b and (s not in current or arr < current[s][0]):
                        first, last = ((s, name, code), (b, bn, bc)) if reverse else ((b, bn, bc), (s, name, code))
                        departure, arrival = (-arr, -bdep) if reverse else (bdep, arr)
                        leg = {"type": "transit", "ride_id": ride, "line": line,
                               "route_type": route_type,
                               "from_stop_id": first[0], "to_stop_id": last[0],
                               "from": first[1], "to": last[1],
                               "from_stop_code": first[2], "to_stop_code": last[2],
                               "departureAt": stamp(departure), "arrivalAt": stamp(arrival),
                               "duration_seconds": round(arrival-departure)}
                        current[s] = (arr, (leg,) + path if reverse else path + (leg,))
                label = previous.get(s)
                if boarded is None and pick and label is not None and dep <= end:
                    ready, path = label
                    if ready + (TRANSFER if round_no else 0) <= dep and not any(l["ride_id"] == ride for l in path):
                        boarded = (s, dep, name, code, path)
        if target in current:
            _, path = current[target]
            dep, arr = instant(path[0]["departureAt"]), instant(path[-1]["arrivalAt"])
            legs = [dict(l) for l in path]
            for prev, nxt in zip(legs, legs[1:]):
                nxt["transfer_wait_seconds"] = round(instant(nxt["departureAt"]) - instant(prev["arrivalAt"]))
            options.append({"legs": legs, "transfers": len(legs)-1, "walkMeters": 0,
                            "first_boarding_at": stamp(dep), "last_alighting_at": stamp(arr),
                            "duration_seconds": round(arr-dep)})
        if not current:
            break
        previous = current
    options.sort(key=lambda x: (-instant(x["first_boarding_at"]) if reverse else instant(x["last_alighting_at"]), x["transfers"]))
    return {"itineraries": options[:results], "invalid_rides": invalid,
            "rides_scanned": len(trips), "snapshot_rows": len(rows)}


def configuration():
    return {"configured": bool(os.getenv("FREEBUS_LITE_SNAPSHOT")),
            "readiness": "configuration_only_not_a_live_probe",
            "scope": "bounded_snapshot_stop_id_to_stop_id"}


def plan(origin, destination, depart_after, arrive_by, max_transfers, results, modes):
    base = {"provider": "freebus_lite", "evidence_kind": "scheduled",
            "live_basis_verified": False, "coverage": "partial_snapshot",
            "itineraries": [], "transfer_buffer_seconds": TRANSFER,
            "search_horizon_seconds": HORIZON, "walking_supported": False}
    path = os.getenv("FREEBUS_LITE_SNAPSHOT")
    if not path:
        return {**base, "status": "not_configured"}
    if not origin.startswith("stop:") or not destination.startswith("stop:"):
        return {**base, "status": "requires_gtfs_stop_ids"}
    if origin == destination:
        return {**base, "status": "same_stop"}
    if not depart_after and not arrive_by:
        return {**base, "status": "requires_time_anchor"}
    try:
        data = load_snapshot(path)
        found = search(data["rows"], origin[5:], destination[5:], depart_after or arrive_by,
                       reverse=bool(arrive_by), max_transfers=max_transfers,
                       results=results, modes=modes)
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return {**base, "status": "snapshot_unavailable_or_invalid"}
    return {**base, **found, "snapshot_source": data["source"],
            "status": "ok" if found["itineraries"] else "no_candidate_in_snapshot"}
