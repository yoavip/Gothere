import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import provider_capture as c

URL='https://open-bus-stride-api.hasadna.org.il/gtfs_ride_stops/list?gtfs_stop__code=52394&token=12345&lat=32.7'

class Capture(unittest.TestCase):
    def test_allowlist_and_privacy(self):
        provider,path,filters,raw=c.classify(URL)
        self.assertEqual((provider,path,filters,raw),('stride','/gtfs_ride_stops/list',{'gtfs_stop__code':'52394'},True))
        self.assertIsNone(c.classify('https://example.com/gtfs_ride_stops/list'))
        self.assertIsNone(c.classify('https://user:pass@open-bus-stride-api.hasadna.org.il/gtfs_ride_stops/list'))
        self.assertFalse(c.classify('https://open-bus-siri-requester.hasadna.org.il/2026/12/23/19/00.br')[3])
    def test_success_empty_error_and_no_raw_restricted(self):
        with patch.object(c,'persist') as p:
            self.assertEqual(c.observe(URL,lambda:(b'[]',200)),(b'[]',200))
            e,body=p.call_args.args
            self.assertEqual((e['status'],e['http_status'],body),('ok',200,b'[]'))
            def fail():raise HTTPError(URL,503,'error',{},None)
            with self.assertRaises(HTTPError):c.observe(URL,fail)
            e,body=p.call_args.args
            self.assertEqual((e['status'],e['http_status'],body),('error',503,None))
            c.observe('https://open-bus-siri-requester.hasadna.org.il/2026/12/23/19/00.br',lambda:(b'compressed',200))
            e,body=p.call_args.args
            self.assertEqual((e['retention_kind'],body),('metadata_only',None))
    def test_retry_keeps_event_identity(self):
        with tempfile.TemporaryDirectory() as d,patch.object(c,'spool_path',return_value=Path(d)/'db.sqlite'):
            with patch.object(c,'write_central',side_effect=RuntimeError('down')):
                c.observe(URL,lambda:(b'[]',200))
            with sqlite3.connect(c.spool_path()) as db:
                eid,raw,body=db.execute('SELECT * FROM pending').fetchone()
            self.assertEqual(body,b'[]')
            with patch.object(c,'write_central') as write:
                c.flush()
                self.assertEqual(write.call_args.args[0]['event_id'],eid)
            with sqlite3.connect(c.spool_path()) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM pending').fetchone()[0],0)
    def test_identical_payload_distinct_observations(self):
        with patch.object(c,'persist') as p:
            c.observe(URL,lambda:(b'[]',200));c.observe(URL,lambda:(b'[]',200))
            self.assertNotEqual(p.call_args_list[0].args[0]['event_id'],p.call_args_list[1].args[0]['event_id'])
    def test_no_capture_unknown(self):
        with patch.object(c,'persist') as p:
            self.assertEqual(c.observe('https://maps.googleapis.com/api',lambda:(b'private',200)),(b'private',200))
            p.assert_not_called()

if __name__=='__main__':unittest.main()
