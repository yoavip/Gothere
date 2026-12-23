"""GoThere route facade. Google is quota-guarded and not cached.

Google automatic selection is enabled by default when configured; the
operator may explicitly disable it. Never claim Google transit times are live GPS.
"""
import math
import os
import threading
from datetime import datetime

import google_routes as google
import route_gateway as freebus
import freebus_lite

GTFS_PREFERENCE = {0: "LIGHT_RAIL", 1: "SUBWAY", 2: "TRAIN", 3: "BUS"}
VEHICLE_TYPES = {
    0: {"TRAM", "LIGHT_RAIL"},
    1: {"SUBWAY", "METRO_RAIL"},
    2: {"RAIL", "HEAVY_RAIL", "COMMUTER_TRAIN", "HIGH_SPEED_TRAIN",
        "LONG_DISTANCE_TRAIN", "TRAIN"},
    3: {"BUS", "INTERCITY_BUS", "TROLLEYBUS"},
}
PROVIDERS = ("auto", "freebus", "google_routes", "freebus_lite")
GOOGLE_LOCK = threading.Lock()


def google_configuration():
    key, quota_storage = bool(os.getenv("GOOGLE_MAPS_API_KEY")), bool(os.getenv("DATABASE_URL"))
    return {
        "configured": key and quota_storage,
        "quota_storage_configured": quota_storage,
        "automatic_selection_enabled": os.getenv("GOOGLE_ROUTE_FALLBACK_ENABLED", "true").strip().lower() in ("true", "1"),
        "monthly_quota_limit": 1000,
        "readiness": "configuration_only_not_a_live_probe",
    }


def routing_capabilities():
    freebus_configured = bool(os.getenv("FREEBUS_BASE_URL"))
    cfg = google_configuration()
    google_configured = cfg["configured"]
    providers = [p for p, enabled in (("freebus", freebus_configured),
                                      ("google_routes", google_configured),
                                      ("freebus_lite", freebus_lite.configuration()["configured"])) if enabled]
    auto = "freebus" if freebus_configured else (
        "google_routes" if google_configured and cfg["automatic_selection_enabled"] else None)
    return {
        "provider": auto,
        "configured": bool(providers),
        "providers": providers,
        "freebus_configured": freebus_configured,
        "freebus_lite": freebus_lite.configuration(),
        "google_routes": "configured" if google_configured else "not_configured",
        "google_configuration": cfg,
        "automatic_provider": auto,
        "google_modes": list(google.MODES),
        "time_anchors": ["depart_after", "arrive_by"],
        "google_requires_coordinates": True,
    }


def _google_error(status, quota=None, http_status=None):
    result = {"provider": "google_routes", "attribution": "Google Maps",
              "status": status, "evidence_kind": "provider_estimate",
              "live_basis_verified": False, "routes": []}
    if quota is not None:
        result["quota"] = quota
    if http_status is not None:
        result["http_status"] = http_status
    return result


def reserve_quota(dsn):
    # The existing DB uses an atomic, cross-process monthly reservation.
    from google_quota import reserve
    return reserve(dsn)


def google_plan(origin_lat, origin_lon, destination_lat, destination_lon,
                mode="TRANSIT", departure_time=None, arrival_time=None,
                alternatives=True, preferred_transit_modes=None,
                transit_routing_preference=None):
    # Validate before charging even a failed request against our quota.
    body = google.build_request(
        origin_lat, origin_lon, destination_lat, destination_lon,
        mode, departure_time, arrival_time, alternatives,
        preferred_transit_modes, transit_routing_preference)
    if not google_configuration()["configured"]:
        return _google_error("not_configured")
    # Serialize one process as before; database reservation also guards multiple
    # server processes. Bound simultaneous calls instead of unbounded retries.
    with GOOGLE_LOCK:
        try:
            quota = reserve_quota(os.environ["DATABASE_URL"])
        except Exception as exc:
            # Never expose the DSN, key, provider error body or database details.
            status = "quota_exhausted" if str(exc) == "Google monthly quota exhausted" else "quota_unavailable"
            return _google_error(status)
        try:
            return {**google.execute(body), "quota": quota}
        except google.GoogleRouteError as exc:
            return _google_error(exc.status, quota, exc.http_status)


def _mode_codes(modes):
    if modes is None:
        return None
    if not isinstance(modes, str) or not modes:
        raise ValueError("Use comma-separated GTFS route types")
    try:
        values = {int(m) for m in modes.split(",")}
    except ValueError:
        raise ValueError("Use comma-separated GTFS route types") from None
    return values


def _numeric(value):
    return (isinstance(value, (float, int)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0)


def _instant(value):
    try:
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return instant if instant.utcoffset() is not None else None
    except (TypeError, AttributeError, ValueError):
        return None


def normalize_route(route, allowed_modes, max_walk_meters, max_transfers):
    """Return compatible candidate, or None for missing/violated bounds.

    Do not derive a door-to-door timestamp from just the first/last bus.
    Do not infer net slack, or actual/live times, from provider estimates.
    """
    if not isinstance(route, dict) or not isinstance(route.get("legs"), list):
        return None
    legs = []
    walk, transit_count = 0, 0
    prior_arrival = None
    first_boarding = last_alighting = None
    for leg in route["legs"]:
        if not isinstance(leg, dict) or not isinstance(leg.get("steps"), list):
            return None
        for step in leg["steps"]:
            if not isinstance(step, dict):
                return None
            travel = step.get("travelMode")
            item = {"type": travel.lower() if isinstance(travel, str) else "unknown",
                    "distanceMeters": step.get("distanceMeters"),
                    "duration": step.get("staticDuration")}
            if travel == "WALK":
                if not _numeric(step.get("distanceMeters")):
                    return None
                walk += step["distanceMeters"]
                item["walkEstimated"] = True
            elif travel == "TRANSIT":
                details = step.get("transitDetails")
                if not isinstance(details, dict):
                    return None
                line, stops = details.get("transitLine"), details.get("stopDetails")
                if not isinstance(line, dict) or not isinstance(stops, dict):
                    return None
                vehicle = line.get("vehicle") or {}
                if not isinstance(vehicle, dict):
                    return None
                vehicle_type = vehicle.get("type")
                if allowed_modes is not None and (not isinstance(vehicle_type, str) or not any(
                        vehicle_type in VEHICLE_TYPES[m] for m in allowed_modes)):
                    return None
                departure, arrival = stops.get("departureTime"), stops.get("arrivalTime")
                dep, arr = _instant(departure), _instant(arrival)
                if dep is None or arr is None or arr < dep or (
                        prior_arrival is not None and dep < prior_arrival):
                    return None
                board, alight = stops.get("departureStop"), stops.get("arrivalStop")
                if (not isinstance(board, dict) or not isinstance(alight, dict)
                        or not board.get("name") or not alight.get("name")):
                    return None
                if not line.get("nameShort") and not line.get("name"):
                    return None
                item.update({"line": line.get("nameShort") or line.get("name"),
                             "vehicleType": vehicle_type,
                             "departureAt": departure, "arrivalAt": arrival,
                             "from": board.get("name"), "to": alight.get("name"),
                             "headsign": details.get("headsign")})
                first_boarding = first_boarding or departure
                last_alighting = arrival
                prior_arrival = arr
                transit_count += 1
            else:
                # An unexpected or missing step type cannot satisfy hard bounds.
                return None
            legs.append(item)
    transfers = transit_count - 1
    if not transit_count or walk > max_walk_meters or transfers > max_transfers:
        return None
    return {"duration": route.get("duration"), "distanceMeters": route.get("distanceMeters"),
            "walkMeters": walk, "transfers": transfers, "legs": legs,
            "first_boarding_at": first_boarding, "last_alighting_at": last_alighting,
            "walk_is_estimated": bool(walk)}


def _google_itineraries(origin, destination, depart_after, arrive_by,
                        max_walk_meters, max_transfers, results, modes):
    if origin.startswith("stop:") or destination.startswith("stop:"):
        return {"provider": "google_routes", "status": "requires_coordinates",
                "itineraries": []}
    codes = _mode_codes(modes)
    if codes is not None and not codes <= GTFS_PREFERENCE.keys():
        return {"provider": "google_routes", "status": "unsupported_modes",
                "itineraries": []}
    coords = (*map(float, origin.split(",")), *map(float, destination.split(",")))
    preferred = [GTFS_PREFERENCE[m] for m in sorted(codes)] if codes else None
    response = google_plan(*coords, departure_time=depart_after,
                           arrival_time=arrive_by, alternatives=results > 1,
                           preferred_transit_modes=preferred,
                           transit_routing_preference="FEWER_TRANSFERS" if max_transfers <= 1 else None)
    raw_routes = response.get("routes", [])
    candidates = [normalize_route(route, codes, max_walk_meters, max_transfers)
                  for route in raw_routes]
    itineraries = [item for item in candidates if item is not None][:results]
    outcome = response["status"]
    if outcome == "ok" and not itineraries:
        outcome = "no_matching_itinerary"
    return {**{k: v for k, v in response.items() if k != "routes"},
            "status": outcome, "itineraries": itineraries,
            "walk_is_estimated": any(i["walk_is_estimated"] for i in itineraries),
            "filtered_or_unverified": sum(item is None for item in candidates),
            "provider_route_count": len(raw_routes)}


def plan(origin, destination, depart_after=None, arrive_by=None,
         max_walk_meters=1000, max_transfers=4, results=3, modes=None,
         provider="auto"):
    if provider not in PROVIDERS:
        raise ValueError("Use auto, freebus, google_routes, or freebus_lite")
    origin, destination = freebus.validate_place(origin), freebus.validate_place(destination)
    depart_after, arrive_by = freebus.validate_time(depart_after), freebus.validate_time(arrive_by)
    if depart_after and arrive_by:
        raise ValueError("Choose departure or arrival time, not both")
    if not (1 <= max_walk_meters <= 2500 and 0 <= max_transfers <= 6 and 1 <= results <= 10):
        raise ValueError("Invalid walk, transfer or result bound")
    _mode_codes(modes)
    args = (origin, destination, depart_after, arrive_by,
            max_walk_meters, max_transfers, results, modes)
    if provider == "freebus_lite":
        return freebus_lite.plan(origin, destination, depart_after, arrive_by,
                                 max_transfers, results, _mode_codes(modes))
    if provider == "google_routes":
        return _google_itineraries(*args)
    if provider == "freebus":
        return freebus.plan(*args)
    cfg = google_configuration()
    fallback = cfg["configured"] and cfg["automatic_selection_enabled"]
    if os.getenv("FREEBUS_BASE_URL"):
        result = freebus.plan(*args)
        if not fallback or result.get("status") not in (
                "unavailable", "invalid_configuration", "not_configured", "no_matching_itinerary"):
            return result
        alternate = _google_itineraries(*args)
        return {**alternate, "fallback_from": {"provider": "freebus", "status": result.get("status")}}
    if fallback:
        return _google_itineraries(*args)
    return {"provider": None, "status": "explicit_provider_required" if cfg["configured"] else "not_configured",
            "available_providers": ["google_routes"] if cfg["configured"] else [],
            "itineraries": []}

