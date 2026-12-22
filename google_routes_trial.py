"""Private, manual Google Routes demo test; never called by production MCP."""
import argparse
import json
import os
import time
from urllib.request import Request, build_opener
from urllib.error import HTTPError
from route_gateway import NoRedirect, validate_place, validate_time

URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
MASK = "routes.duration,routes.distanceMeters,routes.legs.steps.travelMode,routes.legs.steps.transitDetails"

def trial(origin, destination, departure=None, arrival=None):
    # No key in command-line arguments, URLs, result, logs or repository.
    key = os.getenv("GOOGLE_MAPS_DEMO_KEY")
    if not key:
        raise ValueError("GOOGLE_MAPS_DEMO_KEY is not configured")
    def point(value):
        s=validate_place(value)
        if s.startswith("stop:"):
            raise ValueError("Google trial uses coordinates")
        lat,lon=map(float,s.split(","))
        return {"location":{"latLng":{"latitude":lat,"longitude":lon}}}
    if departure and arrival:
        raise ValueError("Choose departure or arrival time")
    payload={"origin":point(origin),"destination":point(destination),
             "travelMode":"TRANSIT","computeAlternativeRoutes":True,"languageCode":"he"}
    if departure: payload["departureTime"]=validate_time(departure)
    if arrival: payload["arrivalTime"]=validate_time(arrival)
    req=Request(URL, data=json.dumps(payload).encode(), method="POST", headers={
        "Content-Type":"application/json","X-Goog-Api-Key":key,"X-Goog-FieldMask":MASK})
    started=time.monotonic()
    with build_opener(NoRedirect).open(req, timeout=25) as response:
        raw=response.read(2_000_001)
        if len(raw)>2_000_000: raise ValueError("Response too large")
        routes=json.loads(raw).get("routes",[])
    # No Google route content persisted; display only transient metrics for an internal smoke test.
    return {"provider":"google_routes_demo","status":"ok" if routes else "no_routes",
            "route_count":len(routes),"latency_ms":round((time.monotonic()-started)*1000)}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("origin");p.add_argument("destination")
    g=p.add_mutually_exclusive_group()
    g.add_argument("--departure");g.add_argument("--arrival")
    a=p.parse_args()
    try:
        print(json.dumps(trial(a.origin,a.destination,a.departure,a.arrival)))
    except HTTPError as e:
        print(json.dumps({"provider":"google_routes_demo","status":"error","http_status":e.code}))
        raise SystemExit(1) from None
    except (ValueError,OSError) as e:
        print(json.dumps({"provider":"google_routes_demo","status":"missing_key" if not os.getenv("GOOGLE_MAPS_DEMO_KEY") else "error"}))
        raise SystemExit(1) from None
