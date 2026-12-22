"""Google Routes adapter. Transient responses; never expose credentials."""
import json
import math
import os
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from route_gateway import NoRedirect, validate_time

URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
# Transit step details include station names, line, operator and absolute
# boarding/alighting times; attribution is also returned by the wrapper.
MASK = "routes.duration,routes.distanceMeters,routes.legs.steps"
MODES = ("TRANSIT", "DRIVE", "WALK")
TRANSIT_MODES = {"BUS", "SUBWAY", "TRAIN", "LIGHT_RAIL", "RAIL"}
TRANSIT_PREFERENCES = {"LESS_WALKING", "FEWER_TRANSFERS"}


class GoogleRouteError(RuntimeError):
    def __init__(self, status, http_status=None):
        super().__init__(status)
        self.status = status
        self.http_status = http_status


def _utc_time(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Use ISO-8601 datetime with timezone")
    return datetime.fromisoformat(validate_time(value)).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def build_request(origin_lat, origin_lon, destination_lat, destination_lon,
                  mode="TRANSIT", departure_time=None, arrival_time=None,
                  alternatives=True, preferred_transit_modes=None,
                  transit_routing_preference=None):
    if mode not in MODES:
        raise ValueError("Unsupported travel mode")
    if not isinstance(alternatives, bool):
        raise ValueError("alternatives must be boolean")

    def waypoint(lat, lon):
        if (any(isinstance(v, bool) or not isinstance(v, (int, float))
                or not math.isfinite(v) for v in (lat, lon))
                or not (29 <= lat <= 33.5 and 34 <= lon <= 36)):
            raise ValueError("Coordinates outside supported region")
        return {"location": {"latLng": {"latitude": lat, "longitude": lon}}}

    if departure_time is not None and arrival_time is not None:
        raise ValueError("Choose departure or arrival time, not both")
    if arrival_time is not None and mode != "TRANSIT":
        raise ValueError("Arrival time requires TRANSIT")
    if departure_time is not None and mode == "WALK":
        raise ValueError("WALK does not accept departure time")
    if preferred_transit_modes is not None or transit_routing_preference is not None:
        if mode != "TRANSIT":
            raise ValueError("Transit preferences require TRANSIT")
    body = {
        "origin": waypoint(origin_lat, origin_lon),
        "destination": waypoint(destination_lat, destination_lon),
        "travelMode": mode,
        "languageCode": "he",
        "units": "METRIC",
        "computeAlternativeRoutes": alternatives,
    }
    departure, arrival = _utc_time(departure_time), _utc_time(arrival_time)
    if departure:
        body["departureTime"] = departure
    if arrival:
        body["arrivalTime"] = arrival
    if mode == "DRIVE":
        # Directional, traffic-aware ETA for the requested departure time.
        body["routingPreference"] = "TRAFFIC_AWARE"
    elif mode == "TRANSIT":
        preferences = {}
        if preferred_transit_modes is not None:
            if (not isinstance(preferred_transit_modes, (list, tuple))
                    or not preferred_transit_modes
                    or any(not isinstance(m, str) or m not in TRANSIT_MODES
                           for m in preferred_transit_modes)):
                raise ValueError("Invalid preferred transit modes")
            preferences["allowedTravelModes"] = list(dict.fromkeys(preferred_transit_modes))
        if transit_routing_preference is not None:
            if transit_routing_preference not in TRANSIT_PREFERENCES:
                raise ValueError("Invalid transit routing preference")
            preferences["routingPreference"] = transit_routing_preference
        if preferences:
            body["transitPreferences"] = preferences
    return body


def execute(body):
    key = os.getenv("GOOGLE_MAPS_API_KEY")
    if not key:
        raise GoogleRouteError("not_configured")
    req = Request(URL, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json",
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": MASK,
    }, method="POST")
    started = time.monotonic()
    try:
        # No redirects: never forward the API-key header to a different URL.
        with build_opener(NoRedirect).open(req, timeout=20) as response:
            raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise GoogleRouteError("invalid_provider_response")
            result = json.loads(raw)
        if not isinstance(result, dict) or not isinstance(result.get("routes", []), list):
            raise GoogleRouteError("invalid_provider_response")
        routes = result.get("routes", [])
    except HTTPError as exc:
        if exc.code == 429:
            status = "provider_quota_limited"
        elif exc.code in (400, 404, 422):
            status = "provider_rejected"
        else:
            status = "unavailable"
        raise GoogleRouteError(status, exc.code) from None
    except (URLError, TimeoutError, OSError):
        raise GoogleRouteError("unavailable") from None
    except (ValueError, TypeError):
        raise GoogleRouteError("invalid_provider_response") from None
    return {
        "provider": "google_routes",
        "attribution": "Google Maps",
        "status": "ok" if routes else "no_routes",
        "evidence_kind": "provider_estimate",
        "live_basis_verified": False,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "latency_ms": round((time.monotonic() - started) * 1000),
        "routes": routes,
    }


def compute_routes(origin_lat, origin_lon, destination_lat, destination_lon,
                   mode="TRANSIT", departure_time=None, arrival_time=None,
                   alternatives=True, preferred_transit_modes=None,
                   transit_routing_preference=None):
    return execute(build_request(origin_lat, origin_lon, destination_lat,
                                 destination_lon, mode, departure_time,
                                 arrival_time, alternatives,
                                 preferred_transit_modes,
                                 transit_routing_preference))
