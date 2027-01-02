import os
import unittest
from unittest.mock import patch
from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient
from yalla_live_api import install, LivePilot, DATA_TTL, DEVICE_TTL

class LiveTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"YALLA_LIVE_ADMIN_TOKEN":"a"*43})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.t = 0
        app = FastMCP("test", stateless_http=True, json_response=True)
        install(app, LivePilot(lambda:self.t))
        self.client = TestClient(app.streamable_http_app())
        self.addCleanup(self.client.close)
        self.admin = "a"*43
    def call(self, path, token=None, data=None):
        headers = {"Authorization":"Bearer "+token} if token else {}
        url = "/api/v1/live/"+path
        if data is None:
            return self.client.get(url, headers=headers)
        return self.client.post(url, headers=headers, json=data)
    def register(self):
        r = self.call("devices/register", self.admin, {"consent":True})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()
    def test_round_trip(self):
        d = self.register()
        key, did = d["device_token"], d["device_id"]
        events = [
            {"event_id":"e1","type":"location","location":{"latitude":32.7,"longitude":35.4,"accuracy_m":9}},
            {"event_id":"e2","type":"boarded","line_number":"30","bus_number":"123456"},
            {"event_id":"e3","type":"alighted"},
        ]
        for event in events:
            self.assertEqual(self.call("events",key,event).status_code,200)
            self.assertTrue(self.call("events",key,event).json()["duplicate"])
        r = self.call("events/read",self.admin,{"device_id":did})
        self.assertEqual([e["type"] for e in r.json()["events"]],["location","boarded","alighted"])
        msg={"device_id":did,"notification_id":"n1","text":"החלפה אפשרית"}
        self.assertEqual(self.call("notifications/send",self.admin,msg).status_code,200)
        self.assertTrue(self.call("notifications/send",self.admin,msg).json()["duplicate"])
        for i in range(2):
            self.assertEqual(self.call("notifications",key).json()["notifications"][0]["text"],msg["text"])
        self.assertEqual(self.call("notifications/ack",key,{"notification_id":"n1"}).status_code,200)
        self.assertEqual(self.call("notifications",key).json(),{"notifications":[]})
        self.assertTrue(self.call("notifications/send",self.admin,msg).json()["duplicate"])
        self.assertEqual(self.call("notifications",key).json(),{"notifications":[]})
    def test_auth_isolation_and_revocation(self):
        a,b = self.register(),self.register()
        key = a["device_token"]
        self.assertEqual(self.call("notifications").status_code,401)
        self.assertEqual(self.call("events/read",key,{"device_id":b["device_id"]}).status_code,401)
        self.assertEqual(self.call("notifications/send",key,{"device_id":b["device_id"],"notification_id":"n","text":"x"}).status_code,401)
        self.call("notifications/send",self.admin,{"device_id":a["device_id"],"notification_id":"n","text":"x"})
        self.assertEqual(self.call("notifications",b["device_token"]).json(),{"notifications":[]})
        self.assertEqual(self.call("devices/revoke",key,{}).status_code,200)
        self.assertEqual(self.call("notifications",key).status_code,401)
        self.assertEqual(self.call("events/read",self.admin,{"device_id":a["device_id"]}).status_code,404)
    def test_validation(self):
        self.assertEqual(self.call("devices/register",self.admin,{"consent":False}).status_code,400)
        key=self.register()["device_token"]
        for event in [{"event_id":"q","type":"location"},{"event_id":"q","type":"location","location":{"latitude":91,"longitude":0}},{"event_id":"q","type":"boarded","timestamp":"2027-01-02T12:00:00"},{"event_id":"q","type":"boarded","secret":"no"},{"event_id":"q","type":["boarded"]}]:
            self.assertEqual(self.call("events",key,event).status_code,400)
        self.assertEqual(self.call("events",key,{"type":"boarded","event_id":"x"*5000}).status_code,413)
        self.assertEqual(self.call("events",key,{"event_id":"a","type":"boarded"}).status_code,200)
        self.assertEqual(self.call("events",key,{"event_id":"a","type":"alighted"}).status_code,409)
    def test_expiry_and_disabled(self):
        d=self.register();key=d["device_token"]
        self.call("events",key,{"event_id":"a","type":"boarded"})
        self.call("notifications/send",self.admin,{"device_id":d["device_id"],"notification_id":"n","text":"x"})
        self.t=DATA_TTL
        self.assertEqual(self.call("events/read",self.admin,{"device_id":d["device_id"]}).json(),{"events":[]})
        self.assertEqual(self.call("notifications",key).json(),{"notifications":[]})
        self.t=DEVICE_TTL
        self.assertEqual(self.call("notifications",key).status_code,401)
        with patch.dict(os.environ,{"YALLA_LIVE_ADMIN_TOKEN":""}):
            self.assertFalse(self.call("status").json()["configured"])
            self.assertEqual(self.call("notifications",key).status_code,503)

if __name__=="__main__":
    unittest.main()

class StreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_immediate_delivery_reconnect_and_revoke(self):
        import asyncio
        pilot=LivePilot()
        reg=pilot.register({"consent":True})
        did, device=pilot.device(reg["device_token"])
        device["streaming"]=True
        stream=pilot.stream(did,device)
        self.assertIn(b"connected",await anext(stream))
        waiting=asyncio.create_task(anext(stream))
        await asyncio.sleep(0)
        pilot.publish(device,{"device_id":did,"notification_id":"test","text":"hello"})
        payload=await asyncio.wait_for(waiting,1)
        self.assertIn(b"event: notification",payload)
        self.assertIn(b"hello",payload)
        await stream.aclose()
        self.assertFalse(device["streaming"])
        stream=pilot.stream(did,device)
        await anext(stream)
        self.assertIn(b"id: test",await asyncio.wait_for(anext(stream),1))
        pilot.process("notifications/ack",reg["device_token"],{"notification_id":"test"})
        waiting=asyncio.create_task(anext(stream))
        await asyncio.sleep(0)
        pilot.process("devices/revoke",reg["device_token"],{})
        with self.assertRaises(StopAsyncIteration):
            await asyncio.wait_for(waiting,1)
