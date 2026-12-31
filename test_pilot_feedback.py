import unittest
from unittest.mock import patch
import pilot_feedback as p

class FeedbackTests(unittest.TestCase):
    def test_valid(self):
        p.validate(5,"accuracy","arrived",None,False)
    def test_invalid_rating(self):
        for rating in (0,6,True,"5"):
            with self.assertRaises(ValueError):
                p.validate(rating,"accuracy","arrived",None,False)
    def test_comment_consent(self):
        with self.assertRaises(ValueError):
            p.validate(3,"other","unknown","test",False)
    def test_auth(self):
        with patch.dict("os.environ",{"PILOT_INVITE_TOKEN":"x"*32}):
            p.authorize("x"*32,"PILOT_INVITE_TOKEN")
            with self.assertRaises(PermissionError):
                p.authorize("wrong","PILOT_INVITE_TOKEN")
    def test_missing_config(self):
        with patch.dict("os.environ",{"PILOT_INVITE_TOKEN":""}):
            with self.assertRaises(PermissionError):
                p.authorize("","PILOT_INVITE_TOKEN")


class CorrelationTests(unittest.TestCase):
    def test_metadata_is_allowlisted(self):
        data = {"status":"ok", "provider":"google_routes", "origin":"private",
                "itineraries":[{"location":"private"}], "evidence_kind":"provider_estimate",
                "fallback_from":{"provider":"freebus","status":"timeout","private":"secret"},
                "token":"secret"}
        info=p.metadata("plan_journey",data)
        self.assertEqual(info["itineraries_count"],1)
        self.assertEqual(info["fallback_from_status"],"timeout")
        self.assertNotIn("private",str(info))
        self.assertNotIn("secret",str(info))
    def test_failed_metadata(self):
        self.assertEqual(p.metadata("plan_journey", {"status":"secret"}, True)["status"],"error")
    def test_invalid_session_id(self):
        from unittest.mock import Mock
        cur=Mock()
        with self.assertRaises(PermissionError):
            p.verify(cur,"bad","x"*43)
        cur.execute.assert_not_called()

class RealProviderStatusTests(unittest.TestCase):
    def test_nested_no_service_not_success(self):
        self.assertEqual(p.metadata("scheduled_arrivals", {"result":{"structuredContent":{"status":"no_service","departures":[]}}})["status"],"no_service")
        self.assertEqual(p.metadata("live_arrivals", {"scheduled":[],"gps":[]})["status"],"no_service")

    def test_incomplete_provider_payload_is_not_success(self):
        for data in (None, {}, {"provider":"BusBuzz","result":{}}, {"result":{"structuredContent":None}}, {"result":{"structuredContent":{"status":"ok"}}}):
            with self.subTest(data=data):
                self.assertEqual(p.metadata("scheduled_arrivals", data)["status"],"unknown")

    def test_explicit_provider_failure_is_not_masked(self):
        self.assertEqual(p.metadata("scheduled_arrivals", {"status":"timeout","result":{"structuredContent":{"status":"ok","departures":[]}}})["status"],"timeout")
        self.assertEqual(p.metadata("live_arrivals", {"status":"provider_error","scheduled":[],"gps":[]})["status"],"provider_error")

    def test_missing_journey_or_live_data_is_not_success(self):
        self.assertEqual(p.metadata("plan_journey", None)["status"],"unknown")
        self.assertEqual(p.metadata("live_arrivals", {})["status"],"unknown")
        self.assertEqual(p.metadata("live_arrivals", {"scheduled":[{}],"gps":[]})["status"],"ok")
        self.assertEqual(p.metadata("scheduled_arrivals", {"result":{"structuredContent":{"status":"ok","departures":[{}]}}})["status"],"ok")

if __name__ == "__main__":
    unittest.main()
