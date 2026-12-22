"""Google Routes adapter. Never expose credentials in responses."""
import os
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from datetime import datetime

def compute_routes(origin_lat, origin_lon, destination_lat, destination_lon, mode="TRANSIT", departure_time=None):
    key = os.getenv("GOOGLE_MAPS_API_KEY")
    if not key:
        raise RuntimeError("Google Routes not configured")
    if mode not in ("TRANSIT","DRIVE","WALK"):
        raise ValueError("Unsupported travel mode")
    def waypoint(lat, lon):
        if not (29 <= lat <= 33.5 and 34 <= lon <= 36):
            raise ValueError("Coordinates outside supported region")
        return {"location":{"latLng":{"latitude":lat,"longitude":lon}}}
    body = {"origin":waypoint(origin_lat,origin_lon),
            "destination":waypoint(destination_lat,destination_lon),
            "travelMode":mode,"languageCode":"he","units":"METRIC"}
    if departure_time:
        if mode == "WALK" or datetime.fromisoformat(departure_time.replace("Z","+00:00")).utcoffset() is None:
            raise ValueError("Departure time requires supported mode and timezone")
        body["departureTime"] = departure_time
    mask = "routes.duration,routes.distanceMeters,routes.legs.steps"
    req = Request("https://routes.googleapis.com/directions/v2:computeRoutes",
                  data=json.dumps(body).encode(), headers={"Content-Type":"application/json",
                  "X-Goog-Api-Key":key,"X-Goog-FieldMask":mask}, method="POST")
    try:
        with urlopen(req,timeout=20) as response:
            raw = response.read(2000001)
            if len(raw)>2000000:
                raise RuntimeError("Google response too large")
            result=json.loads(raw)
    except HTTPError as exc:
        raise RuntimeError(f"Google Routes HTTP {exc.code}") from None
    except URLError:
        raise RuntimeError("Google Routes unavailable") from None
    return {"provider":"google_routes","evidence_kind":"provider_estimate","routes":result.get("routes",[])}
