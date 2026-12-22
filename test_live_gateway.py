import unittest
from datetime import datetime, timedelta, timezone
from live_gateway import LiveGateway, normalize, Raw
import json
import brotli

NOW=datetime(2026,12,22,18,35,30,tzinfo=timezone.utc)
def row(seconds=10, vehicle="10", lat=32.1):
    return {"siri_route__line_ref":13398,"siri_route__operator_ref":3,
            "siri_ride__vehicle_ref":vehicle,"siri_ride__journey_ref":"2026-12-22-42",
            "siri_ride__scheduled_start_time":"2026-12-22T17:00:00+00:00",
            "recorded_at_time":(NOW-timedelta(seconds=seconds)).isoformat(),"lat":lat,"lon":35.1}
class Adapter:
    def __init__(self,rows=None,fail=False):
        self.data=rows or []; self.fail=fail; self.calls=0
    def rows(self,line,now):
        self.calls+=1
        if self.fail: raise TimeoutError()
        return self.data,False

class TestRouting(unittest.TestCase):
    def gateway(self,**sources):
        return LiveGateway(sources,clock=lambda:NOW)
    def test_fallback_on_error(self):
        a,b,c=Adapter(fail=True),Adapter([row()]),Adapter([row()])
        result=self.gateway(stride=a,stride_lite=b,other=c).query("13398","fallback")
        self.assertEqual(result["selected_source"],"stride_lite")
        self.assertEqual(c.calls,0)
        self.assertEqual(result["providers"][0]["status"],"error")
    def test_future_stale_malformed_rejected(self):
        res=self.gateway(stride=Adapter([row(-100),row(181),{},row()])).query("13398")
        self.assertEqual(len(res["positions"]),1)
        self.assertEqual(res["providers"][0]["rejected"],{"future":1,"stale":1,"malformed":1})
    def test_not_live_when_no_valid(self):
        res=self.gateway(stride=Adapter([row(300)])).query("13398")
        self.assertEqual(res["status"],"no_fresh_data")
        self.assertFalse(res["eta_available"])
    def test_parallel_merge_and_conflict(self):
        a=Adapter([row(),row(30)])
        b=Adapter([row(lat=32.12),row(vehicle="11")])
        res=self.gateway(stride=a,stride_lite=b).query("13398","merge")
        self.assertEqual(len(res["positions"]),2)
        self.assertEqual(len(res["comparisons"]),1)
        p=next(p for p in res["positions"] if p["vehicle_ref"]=="10")
        self.assertEqual(len(p["sources"]),2)
        self.assertTrue(p["same_time_conflict"])
        self.assertEqual(res["independent_upstream_count"],1)
    def test_same_vehicle_different_trip_not_merged(self):
        a=row(); b=row(); b["siri_ride__journey_ref"]="other"
        res=self.gateway(stride=Adapter([a]),stride_lite=Adapter([b])).query("13398","merge")
        self.assertEqual(len(res["positions"]),2)
        self.assertEqual(len(res["comparisons"]),0)
    def test_cache_revalidates_age(self):
        times=[NOW]
        g=LiveGateway({"stride":Adapter([row()])},clock=lambda:times[0])
        self.assertEqual(g.query("13398")["status"],"fresh")
        times[0]+=timedelta(minutes=5)
        self.assertEqual(g.query("13398")["status"],"no_fresh_data")
    def test_validation(self):
        g=self.gateway(stride=Adapter([row()]))
        for line in ("", "123&limit=-1", "קו 542"):
            with self.assertRaises(ValueError): g.query(line)
        with self.assertRaises(ValueError): g.query("13398","bad")
    def test_raw_normalization(self):
        raw={"RecordedAtTime":NOW.isoformat(),"MonitoredVehicleJourney":{
            "LineRef":"13398","OperatorRef":"3","VehicleRef":"10",
            "FramedVehicleJourneyRef":{"DataFrameRef":"2026-12-22","DatedVehicleJourneyRef":"42"},
            "OriginAimedDepartureTime":"2026-12-22T19:00:00+02:00",
            "VehicleLocation":{"Latitude":"32.1","Longitude":"35.1"}}}
        normalized,reason=normalize(raw,"openbus_raw",NOW,"13398")
        self.assertIsNone(reason)
        self.assertEqual(normalized["journey_ref"],"2026-12-22-42")
        self.assertEqual(normalized["scheduled_start"],"2026-12-22T17:00:00+00:00")
    def test_raw_snapshot_decode(self):
        from live_gateway import utcnow
        now=utcnow()
        sid=now.strftime("%Y/%m/%d/%H/%M")
        visit={"MonitoredVehicleJourney":{"LineRef":"13398"}}
        payload={"Siri":{"ServiceDelivery":{"ResponseTimestamp":now.isoformat(),
                    "StopMonitoringDelivery":[{"MonitoredStopVisit":[visit]}]}}}
        calls=[]
        def get(url):
            calls.append(url)
            return json.dumps({"last_snapshot_id":sid}).encode() if url.endswith("daemon_status.json") else brotli.compress(json.dumps(payload).encode())
        r=Raw(get)
        self.assertEqual(r.rows("13398",now),([visit],False))
        self.assertEqual(r.rows("13398",now),([visit],False))
        self.assertEqual(len(calls),2)
if __name__=="__main__": unittest.main()
