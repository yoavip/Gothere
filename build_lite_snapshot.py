"""Build a bounded FreeBus Lite snapshot from a local official GTFS ZIP.

Select GTFS route IDs (not public line numbers). Extract complete active rides
for a service date; include the previous/next day in separate builds when
needed. No external dependencies or network calls.
"""
import argparse
import csv
import io
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo
from freebus_lite import MAX_ROWS, MAX_BYTES

WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()


def table(z, name, required=True):
    if name not in z.namelist() and not required:
        return
    with z.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""))


def build(zip_path, service_date, route_ids):
    day = date.fromisoformat(service_date)
    date_code = day.strftime("%Y%m%d")
    tz = ZoneInfo("Asia/Jerusalem")
    midnight = datetime.combine(day, datetime.min.time(), tzinfo=tz)

    def clock(value):
        h, m, s = map(int, value.split(":"))
        if h < 0 or not 0 <= m < 60 or not 0 <= s < 60:
            raise ValueError("Invalid GTFS time")
        return (midnight + timedelta(hours=h, minutes=m, seconds=s)).isoformat()

    with ZipFile(zip_path) as z:
        active = {r["service_id"] for r in table(z, "calendar.txt", False)
                  if r["start_date"] <= date_code <= r["end_date"] and r[WEEKDAYS[day.weekday()]] == "1"}
        for r in table(z, "calendar_dates.txt", False):
            if r["date"] == date_code:
                if r["exception_type"] == "1":
                    active.add(r["service_id"])
                elif r["exception_type"] == "2":
                    active.discard(r["service_id"])
        routes = {r["route_id"]:r for r in table(z,"routes.txt") if r["route_id"] in route_ids}
        if set(routes) != set(route_ids):
            raise ValueError("Unknown GTFS route IDs")
        trips = {r["trip_id"]:r["route_id"] for r in table(z,"trips.txt")
                 if r["service_id"] in active and r["route_id"] in routes}
        # Frequency-based trips need expansion; do not silently treat their
        # template stop times as a scheduled actual departure.
        for r in table(z,"frequencies.txt",False):
            trips.pop(r["trip_id"],None)
        rows = []
        invalid = set()
        for r in table(z,"stop_times.txt"):
            trip = r["trip_id"]
            if trip not in trips:
                continue
            route = routes[trips[trip]]
            try:
                arr, dep = clock(r["arrival_time"]), clock(r["departure_time"])
            except (ValueError, KeyError):
                invalid.add(trip)
                continue
            rows.append(dict(gtfs_ride_id=service_date+":"+trip,gtfs_stop_id=r["stop_id"],
                             gtfs_route__route_short_name=route["route_short_name"],
                             gtfs_route__route_type=route["route_type"],
                             stop_sequence=r["stop_sequence"],arrival_time=arr,departure_time=dep,
                             pickup_type=r.get("pickup_type") or "0",drop_off_type=r.get("drop_off_type") or "0"))
            if len(rows)>MAX_ROWS:
                raise ValueError("Snapshot exceeds row limit; select fewer routes")
        rows = [r for r in rows if r["gtfs_ride_id"].split(":",1)[1] not in invalid]
        wanted = {r["gtfs_stop_id"] for r in rows}
        stops = {r["stop_id"]:r for r in table(z,"stops.txt") if r["stop_id"] in wanted}
        for r in rows:
            s = stops.get(r["gtfs_stop_id"],{})
            r.update(gtfs_stop__code=s.get("stop_code"),gtfs_stop__name=s.get("stop_name"))
    return {"source":"official_gtfs_local_zip", "feed_filename":Path(zip_path).name,
            "service_date":service_date,"route_ids":sorted(route_ids),"rows":rows,
            "excluded_missing_times":len(invalid)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("zip")
    p.add_argument("date")
    p.add_argument("output")
    p.add_argument("route_ids",nargs="+")
    args=p.parse_args()
    data=build(args.zip,args.date,set(args.route_ids))
    raw=json.dumps(data,ensure_ascii=False,separators=(",",":")).encode()
    if len(raw)>MAX_BYTES:
        raise ValueError("Snapshot exceeds byte limit; select fewer routes")
    Path(args.output).write_bytes(raw)
    print(f"Wrote {len(data['rows'])} rows")


if __name__=="__main__":
    main()
