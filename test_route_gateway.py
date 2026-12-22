import os
import unittest
from unittest.mock import patch
import route_gateway as r
import google_routes_trial as g

class RouteGatewayTests(unittest.TestCase):
    def test_disabled(self):
        with patch.dict(os.environ,{},clear=True),patch.object(r,"read_json") as get:
            self.assertEqual(r.status()["status"],"not_configured")
            self.assertEqual(r.plan("32,35","31,34")["status"],"not_configured")
            get.assert_not_called()
    def test_validation(self):
        for invalid in ("https://bad.example","NaN,34","0,181","stop:../secret"):
            with self.assertRaises(ValueError): r.validate_place(invalid)
        with self.assertRaises(ValueError): r.plan("32,35","31,34","2026-12-23T08:00:00")
        with self.assertRaises(ValueError): r.plan("32,35","31,34","2026-12-23T08:00:00+02:00","2026-12-23T09:00:00+02:00")
    def test_meta(self):
        with patch.dict(os.environ,{"FREEBUS_BASE_URL":"https://example.com"},clear=True),patch.object(r,"read_json",return_value={"index":{"state":"ready","footpaths":"straight-line"},"realtime":{"health":"ok","ageSeconds":34},"version":"v1"}):
            self.assertEqual(r.status()["status"],"ready")
            self.assertEqual(r.status()["realtime"]["ageSeconds"],34)
    def test_bound_and_estimation(self):
        data={"itineraries":[{"walkMeters":1500,"transfers":0,"legs":[]},{"walkMeters":500,"transfers":1,"legs":[{"type":"walk","walkEstimated":True}]}]}
        with patch.dict(os.environ,{"FREEBUS_BASE_URL":"https://example.com"},clear=True),patch.object(r,"read_json",return_value=data) as get:
            x=r.plan("32,35","31,34",arrive_by="2026-12-23T08:00:00+02:00")
            self.assertEqual(x["status"],"ok")
            self.assertEqual(x["filtered_over_bounds"],1)
            self.assertTrue(x["walk_is_estimated"])
            self.assertIn("arriveBy=",get.call_args[0][0])
    def test_provider_error(self):
        with patch.dict(os.environ,{"FREEBUS_BASE_URL":"https://example.com"},clear=True),patch.object(r,"read_json",side_effect=TimeoutError()):
            self.assertEqual(r.plan("32,35","31,34")["status"],"unavailable")
    def test_demo_key_required(self):
        with patch.dict(os.environ,{},clear=True),patch.object(g,"build_opener") as opener:
            with self.assertRaises(ValueError):g.trial("32,35","31,34")
            opener.assert_not_called()

if __name__=="__main__": unittest.main()
