"""FreeBus adapter. Deploy the engine separately from the GoThere gateway."""
import json
import math
import os
import re
import time
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def validate_place(place):
    if not isinstance(place, str) or len(place) > 80:
        raise ValueError("Provide lat,lon or stop:<GTFS stop ID>")
    if re.fullmatch(r"stop:[a-zA-Z0-9_.:-]{1,60}", place):
        return place
    try:
        lat, lon = map(float, place.split(","))
    except (ValueError, TypeError):
        raise ValueError("Provide lat,lon or stop:<GTFS stop ID>") from None
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Invalid coordinates")
    return f"{lat},{lon}"

def validate_time(value):
    if value is None:
        return None
    if len(value) > 40:
        raise ValueError("Use ISO-8601 datetime with timezone")
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError("Use ISO-8601 datetime with timezone") from None
    if dt.utcoffset() is None:
        raise ValueError("Timezone offset required")
    return dt.isoformat()

def configured_base():
    base = os.getenv("FREEBUS_BASE_URL", "").rstrip("/")
    if not base:
        return None
    u = urlsplit(base)
    if (u.scheme != "https" and not (u.scheme == "http" and u.hostname in {"127.0.0.1", "localhost"})) or not u.hostname or u.username or u.password or u.query or u.fragment or u.path:
        raise ValueError("FREEBUS_BASE_URL must be an HTTPS origin (HTTP loopback allowed for local tests)")
    return base

def read_json(url, timeout):
    headers = {"Accept":"application/json", "User-Agent":"GoThere/1.0"}
    token = os.getenv("FREEBUS_ACCESS_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    with build_opener(NoRedirect).open(Request(url, headers=headers), timeout=timeout) as response:
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("Provider response too large")
        return json.loads(raw)

def status():
    try:
        base = configured_base()
    except ValueError:
        return {"provider":"freebus","status":"invalid_configuration"}
    if not base:
        return {"provider":"freebus","status":"not_configured"}
    started = time.monotonic()
    try:
        data = read_json(base+"/meta", 8)
        index = data.get("index") or {}
        rt = data.get("realtime") or {}
        return {"provider":"freebus","status":"ready" if index.get("state")=="ready" else "not_ready",
                "latency_ms":round((time.monotonic()-started)*1000),
                "feed_version":data.get("version"),"feed_fetched_at":data.get("fetchedAt"),
                "footpaths":index.get("footpaths"),"realtime":{k:rt.get(k) for k in ("health","source","ageSeconds")}}
    except (OSError, ValueError, TypeError, AttributeError):
        return {"provider":"freebus","status":"unavailable","latency_ms":round((time.monotonic()-started)*1000)}

def plan(origin, destination, depart_after=None, arrive_by=None, max_walk_meters=1000, max_transfers=4, results=3, modes=None):
    origin, destination = validate_place(origin), validate_place(destination)
    depart_after, arrive_by = validate_time(depart_after), validate_time(arrive_by)
    if depart_after and arrive_by:
        raise ValueError("Choose departure or arrival time, not both")
    if not (1 <= max_walk_meters <= 2500 and 0 <= max_transfers <= 6 and 1 <= results <= 10):
        raise ValueError("Invalid walk, transfer or result bound")
    if modes is not None and not re.fullmatch(r"\d{1,4}(,\d{1,4}){0,10}", modes):
        raise ValueError("Use comma-separated GTFS route types")
    try:
        base = configured_base()
    except ValueError:
        return {"provider":"freebus","status":"invalid_configuration"}
    if not base:
        return {"provider":"freebus","status":"not_configured","itineraries":[]}
    params = {"from":origin,"to":destination,"maxWalkMeters":max_walk_meters,
              "maxTransfers":max_transfers,"results":results,"lang":"he"}
    if depart_after: params["departAfter"] = depart_after
    if arrive_by: params["arriveBy"] = arrive_by
    if modes: params["modes"] = modes
    started = time.monotonic()
    try:
        data = read_json(base+"/plan?"+urlencode(params), 25)
        if not isinstance(data, dict) or not isinstance(data.get("itineraries"), list):
            raise ValueError("Invalid response")
        usable = []
        rejected = 0
        for item in data["itineraries"]:
            if (not isinstance(item,dict) or not isinstance(item.get("legs"),list)
                or not isinstance(item.get("walkMeters"),(int,float)) or not isinstance(item.get("transfers"),int)):
                raise ValueError("Invalid itinerary")
            if item["walkMeters"] > max_walk_meters or item["transfers"] > max_transfers:
                rejected += 1
                continue
            usable.append(item)
        return {"provider":"freebus","status":"ok" if usable else "no_matching_itinerary",
                "attribution":"FreeBus (MIT); Israel Ministry of Transport (GTFS); © OpenStreetMap contributors",
                "evidence_kind":"scheduled_with_provider_realtime_annotations_when_available",
                "latency_ms":round((time.monotonic()-started)*1000),
                "walk_is_estimated":any(leg.get("walkEstimated",False) for item in usable for leg in item["legs"]),
                "filtered_over_bounds":rejected,"itineraries":usable}
    except HTTPError as exc:
        return {"provider":"freebus","status":"provider_rejected" if exc.code in (400,404,422) else "unavailable","http_status":exc.code,"itineraries":[]}
    except (OSError, ValueError, TypeError, AttributeError):
        return {"provider":"freebus","status":"unavailable","itineraries":[]}
