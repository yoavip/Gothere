import json
import os
import tempfile
import unittest
from unittest.mock import patch
import freebus_lite
import journey_router


def ride(id, line, points, mode=3):
    return [dict(gtfs_ride_id=id, gtfs_stop_id=s, gtfs_stop__code=str(100+int(s)),
                 gtfs_stop__name=s, stop_sequence=i, gtfs_route__route_type=mode,
                 gtfs_route__route_short_name=line, arrival_time=f"2026-12-25T{t}:00+02:00",
                 departure_time=f"2026-12-25T{t}:00+02:00", pickup_type=0, drop_off_type=0)
            for i, (s,t) in enumerate(points)]


ROWS = (ride(1,"A",[("1","06:00"),("2","06:40")])
        + ride(2,"B",[("2","06:50"),("3","07:20")],2)
        + ride(3,"C",[("1","06:15"),("3","08:00")])
        + ride(4,"D",[("2","06:42"),("3","07:00")]))


class LiteTest(unittest.TestCase):
    def search(self, rows=ROWS, **kw):
        return freebus_lite.search(rows, "1", "3", kw.pop("anchor","2026-12-25T05:50:00+02:00"), **kw)
    def test_forward_transfer_and_direct(self):
        result = self.search()
        self.assertEqual([r["transfers"] for r in result["itineraries"]], [1,0])
        self.assertEqual([l["line"] for l in result["itineraries"][0]["legs"]], ["A","B"])
        self.assertEqual(result["itineraries"][0]["legs"][1]["transfer_wait_seconds"],600)
    def test_reverse(self):
        result = self.search(anchor="2026-12-25T07:40:00+02:00",reverse=True)
        self.assertEqual([l["line"] for l in result["itineraries"][0]["legs"]], ["A","B"])
    def test_no_transfer(self):
        self.assertEqual(self.search(max_transfers=0)["itineraries"][0]["transfers"],0)
    def test_bus_only(self):
        self.assertEqual(self.search(modes={3})["itineraries"][0]["legs"][0]["line"],"C")
    def test_pickup_forbidden(self):
        rows=[dict(r) for r in ROWS]
        rows[0]["pickup_type"]=1
        self.assertEqual(self.search(rows)["itineraries"][0]["legs"][0]["line"],"C")
    def test_dropoff_forbidden(self):
        rows=[dict(r) for r in ROWS]
        rows[3]["drop_off_type"]=1
        self.assertEqual(self.search(rows)["itineraries"][0]["legs"][0]["line"],"C")
    def test_bad_ride_time(self):
        rows=ride(5,"X",[("1","06:00"),("3","05:59")])
        result=self.search(rows)
        self.assertEqual(result["invalid_rides"],1)
        self.assertEqual(result["itineraries"],[])
    def test_no_implicit_connection(self):
        rows=ride(1,"A",[("1","06:00"),("2","06:40")])+ride(2,"B",[("4","06:50"),("3","07:20")])
        self.assertEqual(self.search(rows)["itineraries"],[])
    def test_partial_empty_and_opt_in(self):
        with tempfile.NamedTemporaryFile(mode="w") as f:
            json.dump({"source":"synthetic","rows":[]},f); f.flush()
            with patch.dict(os.environ,{"FREEBUS_LITE_SNAPSHOT":f.name}):
                result=journey_router.plan("stop:1","stop:3",depart_after="2026-12-25T05:50:00+02:00",provider="freebus_lite")
                self.assertEqual(result["status"],"no_candidate_in_snapshot")
                self.assertEqual(result["coverage"],"partial_snapshot")
                self.assertNotEqual(journey_router.routing_capabilities()["automatic_provider"],"freebus_lite")
    def test_router_success(self):
        with tempfile.NamedTemporaryFile(mode="w") as f:
            json.dump({"source":"synthetic","rows":ROWS},f); f.flush()
            with patch.dict(os.environ,{"FREEBUS_LITE_SNAPSHOT":f.name}):
                result=journey_router.plan("stop:1","stop:3",depart_after="2026-12-25T05:50:00+02:00",provider="freebus_lite")
                self.assertEqual(result["status"],"ok")
                self.assertEqual(result["snapshot_source"],"synthetic")
                self.assertFalse(result["live_basis_verified"])


class SnapshotBuilderTest(unittest.TestCase):
    def test_calendar_exception_and_after_midnight(self):
        from zipfile import ZipFile
        from build_lite_snapshot import build
        with tempfile.NamedTemporaryFile(suffix=".zip") as f:
            with ZipFile(f.name,"w") as z:
                z.writestr("calendar.txt","service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\ns,0,0,0,0,1,0,0,20261201,20261231\n")
                z.writestr("calendar_dates.txt","service_id,date,exception_type\nx,20261225,1\n")
                z.writestr("routes.txt","route_id,route_short_name,route_type\nr,A,3\n")
                z.writestr("trips.txt","route_id,service_id,trip_id\nr,s,t\nr,x,u\nr,b,v\n")
                z.writestr("stops.txt","stop_id,stop_code,stop_name\n1,101,Alpha\n3,103,Gamma\n")
                z.writestr("stop_times.txt","trip_id,arrival_time,departure_time,stop_id,stop_sequence\nt,24:10:00,24:10:00,1,1\nt,25:00:00,25:00:00,3,2\nu,06:00:00,06:00:00,1,1\nu,07:00:00,07:00:00,3,2\nv,06:00:00,06:00:00,1,1\nv,07:00:00,07:00:00,3,2\n")
            result=build(f.name,"2026-12-25",{"r"})
        self.assertEqual(len(result["rows"]),4)
        self.assertEqual(result["rows"][0]["arrival_time"],"2026-12-26T00:10:00+02:00")
        self.assertEqual(result["rows"][0]["gtfs_stop__code"],"101")

if __name__ == "__main__":
    unittest.main()
