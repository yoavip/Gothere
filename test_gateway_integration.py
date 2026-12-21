"""Offline integration tests for gateway, Databus and replay."""
import unittest
from gateway import Gateway, TransitService
from databus_adapter import Databus
from evals.cassette import Recorder, Replay, ReplayMismatch

class Integration(unittest.TestCase):
    def test_roundtrip(self):
        calls = []
        def http(path, args):
            calls.append((path,args))
            if path == "/openapi.json":
                return {"paths":{"/gtfs_stops/list":{"get":{"parameters":[{"name":"code"}],"responses":{"200":{"content":{"application/json":{"schema":{"type":"array"}}}}}}}},"components":{"schemas":{}}}
            return [{"code":"52394"}]
        routes = {"find_stops":("databus","query")}
        recorder = Recorder(Gateway({"databus":Databus(http)}),lambda:0,lambda x:x)
        args = {"endpoint":"gtfs_stops","filters":{"code":"52394"}}
        result = TransitService(recorder,routes).query("find_stops",args)
        replay = Replay(recorder.entries,lambda x:x)
        self.assertEqual(TransitService(replay,routes).query("find_stops",args),result)
        self.assertEqual(len(calls),2)
        self.assertEqual(replay.remaining,0)
        with self.assertRaises(ReplayMismatch):
            replay("databus","query",args)
