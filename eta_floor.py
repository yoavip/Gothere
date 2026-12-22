"""Yalla heuristic ETA floor; all durations in seconds."""
import math

def weighted_eta(gps_eta_seconds, driving_seconds, remaining_stops, dwell_seconds=30):
    for name, value in (("gps_eta_seconds", gps_eta_seconds), ("driving_seconds", driving_seconds), ("dwell_seconds", dwell_seconds)):
        if value is None and name == "driving_seconds":
            continue
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < 0:
            raise ValueError(name)
    if type(remaining_stops) is not int or remaining_stops < 0:
        raise ValueError("remaining_stops")
    floor = None if driving_seconds is None else driving_seconds + remaining_stops * dwell_seconds
    return {"gps_eta_seconds": gps_eta_seconds, "driving_seconds": driving_seconds,
            "remaining_stops": remaining_stops, "dwell_seconds": dwell_seconds,
            "heuristic_floor_seconds": floor,
            "eta_seconds": gps_eta_seconds if floor is None else max(gps_eta_seconds, floor),
            "floor_applied": floor is not None and floor > gps_eta_seconds}
